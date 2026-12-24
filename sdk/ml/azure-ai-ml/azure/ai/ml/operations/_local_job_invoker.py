# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
# cspell:ignore SHGFP OICI geteuid

import base64
import ctypes
import io
import json
import logging
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import urllib.parse
import uuid
import zipfile
from ctypes import wintypes
from pathlib import Path
from threading import Thread
from typing import Any, Dict, Optional, Tuple

from azure.ai.ml._azure_environments import (
    _get_aml_execution_service_domains,
    _get_url_host_text,
    _is_trusted_aml_execution_service_url,
)
from azure.ai.ml._restclient.arm_ml_service.models import JobBase as JobBaseData
from azure.ai.ml._utils._executable_utils import get_windows_command_interpreter
from azure.ai.ml._utils._http_utils import HttpPipeline
from azure.ai.ml._utils.utils import DockerProxy
from azure.ai.ml.constants._common import (
    AZUREML_RUN_SETUP_DIR,
    AZUREML_RUNS_DIR,
    EXECUTION_SERVICE_URL_KEY,
    INVOCATION_BASH_FILE,
    INVOCATION_BAT_FILE,
    LOCAL_JOB_FAILURE_MSG,
    DefaultOpenEncoding,
)
from azure.ai.ml.exceptions import (
    ErrorCategory,
    ErrorTarget,
    JobException,
    MlException,
    ValidationErrorType,
    ValidationException,
)
from azure.core.credentials import TokenCredential
from azure.core.exceptions import AzureError

docker = DockerProxy()
module_logger = logging.getLogger(__name__)


def _create_windows_local_run_directory() -> Path:
    if sys.platform != "win32":
        raise OSError("Windows local job staging requires Windows")

    class SecurityAttributes(ctypes.Structure):
        _fields_ = [
            ("length", wintypes.DWORD),
            ("descriptor", ctypes.c_void_p),
            ("inherit_handle", wintypes.BOOL),
        ]

    shell32 = ctypes.WinDLL("shell32")
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    # Use the system's default profile location, not TEMP or a redirected folder.
    get_folder_path = shell32.SHGetFolderPathW
    get_folder_path.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR]
    profile_dir = ctypes.create_unicode_buffer(260)
    if get_folder_path(None, 0x001C, None, 1, profile_dir) != 0:  # CSIDL_LOCAL_APPDATA, SHGFP_TYPE_DEFAULT
        raise OSError("Could not locate the default Local AppData directory")
    root = Path(profile_dir.value)
    if not root.is_absolute() or root.resolve(strict=True) != root:
        raise PermissionError("Local AppData must be a profile directory without redirection")

    get_volume_information = kernel32.GetVolumeInformationW
    flags_pointer = ctypes.POINTER(wintypes.DWORD)
    get_volume_information.argtypes = [
        wintypes.LPCWSTR,
        wintypes.LPWSTR,
        wintypes.DWORD,
        flags_pointer,
        flags_pointer,
        flags_pointer,
        wintypes.LPWSTR,
        wintypes.DWORD,
    ]
    flags = wintypes.DWORD()
    if not get_volume_information(root.anchor, None, 0, None, None, ctypes.byref(flags), None, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    if not flags.value & 0x00000008:  # FILE_PERSISTENT_ACLS
        raise PermissionError("The Local AppData volume does not support persistent access controls")

    convert_descriptor = advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW
    convert_descriptor.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
    free_descriptor = kernel32.LocalFree
    free_descriptor.argtypes = [ctypes.c_void_p]
    free_descriptor.restype = ctypes.c_void_p
    create_directory = kernel32.CreateDirectoryW
    create_directory.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(SecurityAttributes)]

    # Protect the ACL from parent inheritance and propagate owner/SYSTEM access to extracted files.
    descriptor = ctypes.c_void_p()
    if not convert_descriptor("D:P(A;OICI;FA;;;OW)(A;OICI;FA;;;SY)", 1, ctypes.byref(descriptor), None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        path = root / f"{AZUREML_RUNS_DIR}_{uuid.uuid4().hex}"
        attributes = SecurityAttributes(ctypes.sizeof(SecurityAttributes), descriptor, False)
        if not create_directory(str(path), ctypes.byref(attributes)):
            raise ctypes.WinError(ctypes.get_last_error())
        return path
    finally:
        free_descriptor(descriptor)


def _create_posix_local_run_directory(candidates: Tuple[Path, ...]) -> Path:
    if sys.platform == "win32":
        raise OSError("POSIX local job staging is not supported on Windows")

    effective_uid = os.geteuid()
    for candidate in candidates:
        try:
            root = candidate.resolve(strict=True)
            # Validate from the root down so each entry is checked under an already trusted parent.
            for directory in (*reversed(root.parents), root):
                status = directory.lstat()
                mode = status.st_mode
                if not stat.S_ISDIR(mode) or status.st_uid not in (0, effective_uid):
                    break
                if mode & (stat.S_IWGRP | stat.S_IWOTH) and mode & stat.S_ISVTX == 0:
                    break
            else:
                return Path(tempfile.mkdtemp(prefix=f"{AZUREML_RUNS_DIR}_", dir=str(root)))
        except (OSError, RuntimeError):
            continue
    raise PermissionError("No temporary directory path is protected from other users and writable")


def unzip_to_temporary_file(zip_content: Any) -> Path:
    if os.name == "nt":
        temp_dir = _create_windows_local_run_directory()
    else:
        temp_dir = _create_posix_local_run_directory((Path(tempfile.gettempdir()), Path("/tmp")))
    try:
        with zipfile.ZipFile(io.BytesIO(zip_content)) as zip_ref:
            for member in zip_ref.namelist():
                member_path = (temp_dir / member).resolve()
                if not member_path.is_relative_to(temp_dir):
                    raise ValueError(
                        f"Zip archive contains a path traversal entry and cannot be extracted safely: {member}"
                    )
            zip_ref.extractall(temp_dir)
        return temp_dir
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise


def _get_creationflags_and_startupinfo_for_background_process(
    os_override: Optional[str] = None,
) -> Dict:
    args: Dict = {
        "startupinfo": None,
        "creationflags": None,
        "stdin": None,
        "stdout": None,
        "stderr": None,
        "shell": False,
    }
    os_name = os_override if os_override is not None else os.name
    if os_name == "nt":
        # Windows process creation flag to not reuse the parent console.

        # Without this, the background service is associated with the
        # starting process's console, and will block that console from
        # exiting until the background service self-terminates. Elsewhere,
        # fork just does the right thing.

        CREATE_NEW_CONSOLE = 0x00000010
        args["creationflags"] = CREATE_NEW_CONSOLE

        # Bug Item number: 2895261
        startupinfo = subprocess.STARTUPINFO()  # type: ignore
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW  # type: ignore
        startupinfo.wShowWindow = subprocess.SW_HIDE  # type: ignore
        args["startupinfo"] = startupinfo

    else:
        # On MacOS, the child inherits the parent's stdio descriptors by
        # default this can block the parent's stdout/stderr from closing even
        # after the parent has exited.

        args["stdin"] = subprocess.DEVNULL
        args["stdout"] = subprocess.DEVNULL
        args["stderr"] = subprocess.STDOUT

    # filter entries with value None
    return {k: v for (k, v) in args.items() if v}


def patch_invocation_script_serialization(invocation_path: Path) -> None:
    content = invocation_path.read_text()
    searchRes = re.search(r"([\s\S]*)(--snapshots \'.*\')([\s\S]*)", content)
    if searchRes:
        patched_json = searchRes.group(2).replace('"', '\\"')
        patched_json = patched_json.replace("'", '"')
        invocation_path.write_text(searchRes.group(1) + patched_json + searchRes.group(3))


def invoke_command(project_temp_dir: Path) -> None:
    if os.name == "nt":
        invocation_script = project_temp_dir / AZUREML_RUN_SETUP_DIR / INVOCATION_BAT_FILE
        # There is a bug in Execution service on the serialized json for snapshots.
        # This is a client-side patch until the service fixes it, at which point it should
        # be a no-op
        patch_invocation_script_serialization(invocation_script)
        invoked_command = [get_windows_command_interpreter(), "/c", "{0}".format(invocation_script)]
    else:
        invocation_script = project_temp_dir / AZUREML_RUN_SETUP_DIR / INVOCATION_BASH_FILE
        subprocess.check_output(["chmod", "+x", invocation_script])
        invoked_command = ["/bin/bash", "-c", 'exec "$0"', str(invocation_script)]

    env = os.environ.copy()
    env.pop("AZUREML_TARGET_TYPE", None)
    subprocess.Popen(  # pylint: disable=consider-using-with
        invoked_command,
        cwd=project_temp_dir,
        env=env,
        **_get_creationflags_and_startupinfo_for_background_process(),
    )


def _validate_execution_service_url(url: str, cloud_name: Optional[str]) -> None:
    """Check that the Execution Service URL of a local run is trusted before a token is sent to it.

    The URL comes from the job that the service returned, so it must be an HTTPS URL on one of the Azure Machine
    Learning domains of the client's cloud.

    :param url: The Execution Service URL
    :type url: str
    :param cloud_name: The cloud of the client
    :type cloud_name: Optional[str]
    :raises ~azure.ai.ml.exceptions.ValidationException: Raised if the URL is not trusted.
    """
    if _is_trusted_aml_execution_service_url(url, cloud_name):
        return
    domains = ", ".join(f"'{domain}'" for domain in _get_aml_execution_service_domains(cloud_name))
    raise ValidationException(
        message=(
            f"The Execution Service URL for the local run is not trusted{_get_url_host_text(url)}. Azure Machine "
            f"Learning only sends tokens to HTTPS URLs under {domains} for this cloud."
        ),
        no_personal_data_message="The Execution Service URL for the local run is not trusted for this cloud.",
        target=ErrorTarget.LOCAL_JOB,
        error_category=ErrorCategory.USER_ERROR,
        error_type=ValidationErrorType.INVALID_VALUE,
    )


def get_execution_service_response(
    job_definition: JobBaseData, token: str, requests_pipeline: HttpPipeline, cloud_name: Optional[str] = None
) -> Tuple[bytes, Optional[str]]:
    """Get zip file containing local run information from Execution Service.

    MFE will send down a mock job contract, with service 'local'.
    This will have the URL for contacting Execution Service, with a URL-encoded JSON object following the '&fake='
    string (aka EXECUTION_SERVICE_URL_KEY constant below). The encoded JSON should be the body to pass from the
    client to ES. The ES response will be a zip file containing all the scripts required to invoke a local run.

    :param job_definition: Job definition data
    :type job_definition: JobBaseData
    :param token: The bearer token to use when retrieving information from Execution Service
    :type token: str
    :param requests_pipeline: The HttpPipeline to use when sending network requests
    :type requests_pipeline: HttpPipeline
    :param cloud_name: The cloud of the client. Defaults to the current cloud.
    :type cloud_name: Optional[str]
    :return: Execution service response and snapshot ID
    :rtype: Tuple[bytes, Optional[str]]
    :raises ~azure.ai.ml.exceptions.ValidationException: Raised if the Execution Service URL is not trusted.
    """
    try:
        local = job_definition.properties.services.get("Local", None)

        url, encoded_body = local.endpoint.split(EXECUTION_SERVICE_URL_KEY)
        _validate_execution_service_url(url, cloud_name)
        body_dict = json.loads(urllib.parse.unquote_plus(encoded_body))
        if not isinstance(body_dict, dict):
            raise ValueError("The local job Execution Service payload must be a JSON object.")
        snapshot_id = body_dict.get("SnapshotId")
        if snapshot_id is not None and not isinstance(snapshot_id, str):
            raise ValueError("The local job Execution Service SnapshotId must be a string.")

        response = requests_pipeline.post(
            url, json=body_dict, headers={"Authorization": "Bearer " + token}, permit_redirects=False
        )
        response.raise_for_status()
        if not 200 <= response.status_code < 300:
            raise ValueError("The local job Execution Service did not return a successful response.")
        return response.content, snapshot_id
    except MlException:
        raise
    except AzureError as err:
        raise SystemExit(err) from err
    except Exception as e:
        msg = "Failed to read in local executable job"
        raise JobException(
            message=f"{msg}: {e}" if isinstance(e, ValueError) else msg,
            target=ErrorTarget.LOCAL_JOB,
            no_personal_data_message=msg,
            error_category=ErrorCategory.SYSTEM_ERROR,
        ) from e


def is_local_run(job_definition: JobBaseData) -> bool:
    if not job_definition.properties.services:
        return False
    local = job_definition.properties.services.get("Local", None)
    return local is not None and EXECUTION_SERVICE_URL_KEY in local.endpoint


def _safe_tar_extractall(tar: tarfile.TarFile, dest_dir: str) -> None:
    """Extract tar archive members safely, preventing path traversal (TarSlip).

    On Python 3.12+, uses the built-in 'data' filter. On older versions,
    manually validates each member to ensure no path traversal, symlinks,
    hard links, or other special entries that could write outside the
    destination directory or create unsafe filesystem nodes.

    :param tar: An opened tarfile.TarFile object.
    :type tar: tarfile.TarFile
    :param dest_dir: The destination directory for extraction.
    :type dest_dir: str
    :raises ValueError: If a tar member would escape the destination directory
        or contains a symlink, hard link, or unsupported special entry type.
    """
    resolved_dest = os.path.realpath(dest_dir)

    # Python 3.12+ has built-in data_filter for safe extraction
    if hasattr(tarfile, "data_filter"):
        try:
            tar.extractall(resolved_dest, filter="data")
        except tarfile.TarError as exc:
            raise ValueError(f"Failed to safely extract tar archive: {exc}") from exc
    else:
        for member in tar.getmembers():
            # Reject symbolic and hard links
            if member.issym() or member.islnk():
                raise ValueError(
                    f"Tar archive contains a symbolic or hard link and cannot be extracted safely: {member.name}"
                )
            # Reject any non-regular, non-directory entries (e.g., devices, FIFOs)
            if not (member.isfile() or member.isdir()):
                raise ValueError(
                    f"Tar archive contains an unsupported special entry type and cannot be extracted safely: "
                    f"{member.name}"
                )
            member_path = os.path.realpath(os.path.join(resolved_dest, member.name))
            if member_path != resolved_dest and not member_path.startswith(resolved_dest + os.sep):
                raise ValueError(
                    f"Tar archive contains a path traversal entry and cannot be extracted safely: {member.name}"
                )
        # All members validated; safe to extract
        tar.extractall(resolved_dest)


class CommonRuntimeHelper:
    COMMON_RUNTIME_BOOTSTRAPPER_INFO = "common_runtime_bootstrapper_info.json"
    COMMON_RUNTIME_JOB_SPEC = "common_runtime_job_spec.json"
    VM_BOOTSTRAPPER_FILE_NAME = "vm-bootstrapper"
    LOCAL_JOB_ENV_VARS = {
        "RUST_LOG": "1",
        "AZ_BATCHAI_CLUSTER_NAME": "fake_cluster_name",
        "AZ_BATCH_NODE_ID": "fake_id",
        "AZ_BATCH_NODE_ROOT_DIR": ".",
        "AZ_BATCH_CERTIFICATES_DIR": ".",
        "AZ_BATCH_NODE_SHARED_DIR": ".",
        "AZ_LS_CERT_THUMBPRINT": "fake_thumbprint",
    }
    DOCKER_IMAGE_WARNING_MSG = (
        "Failed to pull required Docker image. "
        "Please try removing all unused containers to free up space and then re-submit your job."
    )
    DOCKER_CLIENT_FAILURE_MSG = (
        "Failed to create Docker client. Is Docker running/installed?\n "
        "For local submissions, we need to build a Docker container to run your job in.\n Detailed message: {}"
    )
    DOCKER_DAEMON_FAILURE_MSG = (
        "Unable to communicate with Docker daemon. Is Docker running/installed?\n "
        "For local submissions, we need to build a Docker container to run your job in.\n Detailed message: {}"
    )
    DOCKER_LOGIN_FAILURE_MSG = "Login to Docker registry '{}' failed. See error message: {}"
    BOOTSTRAP_BINARY_FAILURE_MSG = (
        "Azure Common Runtime execution failed. See detailed message below for troubleshooting "
        "information or re-submit with flag --use-local-runtime to try running on your local runtime: {}"
    )

    def __init__(self, job_name: str):
        self.common_runtime_temp_folder = os.path.join(Path.home(), ".azureml-common-runtime", job_name)
        if os.path.exists(self.common_runtime_temp_folder):
            shutil.rmtree(self.common_runtime_temp_folder)
        Path(self.common_runtime_temp_folder).mkdir(parents=True)
        self.vm_bootstrapper_full_path = os.path.join(
            self.common_runtime_temp_folder,
            CommonRuntimeHelper.VM_BOOTSTRAPPER_FILE_NAME,
        )
        self.stdout = open(  # pylint: disable=consider-using-with
            os.path.join(self.common_runtime_temp_folder, "stdout"),
            "w+",
            encoding=DefaultOpenEncoding.WRITE,
        )
        self.stderr = open(  # pylint: disable=consider-using-with
            os.path.join(self.common_runtime_temp_folder, "stderr"),
            "w+",
            encoding=DefaultOpenEncoding.WRITE,
        )

    # Bug Item number: 2885723
    def get_docker_client(self, registry: Dict) -> "docker.DockerClient":  # type: ignore
        """Retrieves the Docker client for performing docker operations.

        :param registry: Registry information
        :type registry: Dict[str, str]
        :return: Docker client
        :rtype: docker.DockerClient
        """
        try:
            client = docker.from_env(version="auto")
        except docker.errors.DockerException as e:
            msg = self.DOCKER_CLIENT_FAILURE_MSG.format(e)
            raise MlException(message=msg, no_personal_data_message=msg) from e

        try:
            client.version()
        except Exception as e:
            msg = self.DOCKER_DAEMON_FAILURE_MSG.format(e)
            raise MlException(message=msg, no_personal_data_message=msg) from e

        if registry:
            try:
                client.login(
                    username=registry.get("username"),
                    password=registry.get("password"),
                    registry=registry.get("url"),
                )
            except Exception as e:
                raise RuntimeError(self.DOCKER_LOGIN_FAILURE_MSG.format(registry.get("url"), e)) from e
        else:
            raise RuntimeError("Registry information is missing from bootstrapper configuration.")

        return client

    # Bug Item number: 2885719
    def copy_bootstrapper_from_container(self, container: "docker.models.containers.Container") -> None:  # type: ignore
        """Copy file/folder from container to local machine.

        :param container: Docker container
        :type container: docker.models.containers.Container
        """
        path_in_container = CommonRuntimeHelper.VM_BOOTSTRAPPER_FILE_NAME
        path_in_host = self.vm_bootstrapper_full_path

        try:
            data_stream, _ = container.get_archive(path_in_container)
            tar_file = path_in_host + ".tar"
            with open(tar_file, "wb") as f:
                for chunk in data_stream:
                    f.write(chunk)
            with tarfile.open(tar_file, mode="r") as tar:
                _safe_tar_extractall(tar, os.path.dirname(path_in_host))
            os.remove(tar_file)
        except docker.errors.APIError as e:
            msg = f"Copying {path_in_container} from container has failed. Detailed message: {e}"
            raise MlException(message=msg, no_personal_data_message=msg) from e

    def get_common_runtime_info_from_response(self, response: Any) -> Tuple[Dict[str, str], str]:
        """Extract common-runtime info from Execution Service response.

        :param response: Content of zip file from Execution Service containing all the
            scripts required to invoke a local run.
        :type response: Dict[str, str]
        :return: Bootstrapper info and job specification
        :rtype: Tuple[Dict[str, str], str]
        """

        with zipfile.ZipFile(io.BytesIO(response)) as zip_ref:
            bootstrapper_path = f"{AZUREML_RUN_SETUP_DIR}/{self.COMMON_RUNTIME_BOOTSTRAPPER_INFO}"
            job_spec_path = f"{AZUREML_RUN_SETUP_DIR}/{self.COMMON_RUNTIME_JOB_SPEC}"
            if not all(file_path in zip_ref.namelist() for file_path in [bootstrapper_path, job_spec_path]):
                raise RuntimeError(f"{bootstrapper_path}, {job_spec_path} are not in the execution service response.")

            with zip_ref.open(bootstrapper_path, "r") as bootstrapper_file:
                bootstrapper_json = json.loads(base64.b64decode(bootstrapper_file.read()))
            with zip_ref.open(job_spec_path, "r") as job_spec_file:
                job_spec = job_spec_file.read().decode("utf-8")

        return bootstrapper_json, job_spec

    def get_bootstrapper_binary(self, bootstrapper_info: Dict) -> None:
        """Copy bootstrapper binary from the bootstrapper image to local machine.

        :param bootstrapper_info:
        :type bootstrapper_info: Dict[str, str]
        """
        Path(self.common_runtime_temp_folder).mkdir(parents=True, exist_ok=True)

        # Pull and build the docker image
        registry: Any = bootstrapper_info.get("registry")
        docker_client = self.get_docker_client(registry)
        repo_prefix = bootstrapper_info.get("repo_prefix")
        repository = registry.get("url")
        tag = bootstrapper_info.get("tag")

        if repo_prefix:
            bootstrapper_image = f"{repository}/{repo_prefix}/boot/vm-bootstrapper/binimage/linux:{tag}"
        else:
            bootstrapper_image = f"{repository}/boot/vm-bootstrapper/binimage/linux:{tag}"

        try:
            boot_img = docker_client.images.pull(bootstrapper_image)
        except Exception as e:
            module_logger.warning(self.DOCKER_IMAGE_WARNING_MSG)
            raise e

        boot_container = docker_client.containers.create(image=boot_img, command=[""])
        self.copy_bootstrapper_from_container(boot_container)

        boot_container.stop()
        boot_container.remove()

    def execute_bootstrapper(self, bootstrapper_binary: str, job_spec: str) -> subprocess.Popen:
        """Runs vm-bootstrapper with the job specification passed to it. This will build the Docker container, create
        all necessary files and directories, and run the job locally. Command args are defined by Common Runtime team
        here: https://msdata.visualstudio.com/Vienna/_git/vienna?path=/src/azureml- job-runtime/common-
        runtime/bootstrapper/vm-bootstrapper/src/main.rs&ver
        sion=GBmaster&line=764&lineEnd=845&lineStartColumn=1&lineEndColumn=6&li neStyle=plain&_a=contents.

        :param bootstrapper_binary: Binary file path for VM bootstrapper
            (".azureml-common-runtime/<job_name>/vm-bootstrapper")
        :type bootstrapper_binary: str
        :param job_spec: JSON content of job specification
        :type job_spec: str
        :return process: Subprocess running the bootstrapper
        :rtype process: subprocess.Popen
        """
        cmd = [
            bootstrapper_binary,
            "--job-spec",
            job_spec,
            "--skip-auto-update",  # Skip the auto update
            # "Disable the standard Identity Responder and use a dummy command instead."
            "--disable-identity-responder",
            "--skip-cleanup",  # "Keep containers and volumes for debug."
        ]

        env = self.LOCAL_JOB_ENV_VARS

        process = subprocess.Popen(  # pylint: disable=consider-using-with
            cmd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=self.common_runtime_temp_folder,
            encoding="utf-8",
        )
        _log_subprocess(process.stdout, self.stdout)
        _log_subprocess(process.stderr, self.stderr)

        if self.check_bootstrapper_process_status(process):
            return process
        process.terminate()
        process.kill()
        raise RuntimeError(LOCAL_JOB_FAILURE_MSG.format(self.stderr.read()))

    def check_bootstrapper_process_status(self, bootstrapper_process: subprocess.Popen) -> Optional[int]:
        """Check if bootstrapper process status is non-zero.

        :param bootstrapper_process: bootstrapper process
        :type bootstrapper_process: subprocess.Popen
        :return: return_code
        :rtype: int
        """
        return_code = bootstrapper_process.poll()
        if return_code:
            self.stderr.seek(0)
            raise RuntimeError(self.BOOTSTRAP_BINARY_FAILURE_MSG.format(self.stderr.read()))
        return return_code


def start_run_if_local(
    job_definition: JobBaseData,
    credential: TokenCredential,
    ws_base_url: str,
    requests_pipeline: HttpPipeline,
    cloud_name: Optional[str] = None,
) -> Optional[str]:
    """Request execution bundle from ES and run job. If Linux or WSL environment, unzip and invoke job using job spec
    and bootstrapper. Otherwise, invoke command locally.

    :param job_definition: Job definition data
    :type job_definition: JobBaseData
    :param credential: Credential to use for authentication
    :type credential: TokenCredential
    :param ws_base_url: Base url to workspace
    :type ws_base_url: str
    :param requests_pipeline: The HttpPipeline to use when sending network requests
    :type requests_pipeline: HttpPipeline
    :param cloud_name: The cloud of the client. Defaults to the current cloud.
    :type cloud_name: Optional[str]
    :return: snapshot ID
    :rtype: Optional[str]
    :raises ~azure.ai.ml.exceptions.ValidationException: Raised if the Execution Service URL is not trusted.
    """
    services = job_definition.properties.services or {}
    endpoint = getattr(services.get("Local", None), "endpoint", None)
    if isinstance(endpoint, str):
        # Check the Execution Service URL before requesting a token for it.
        _validate_execution_service_url(endpoint.split(EXECUTION_SERVICE_URL_KEY)[0], cloud_name)
    token = credential.get_token(ws_base_url + "/.default").token
    zip_content, snapshot_id = get_execution_service_response(job_definition, token, requests_pipeline, cloud_name)

    temp_dir: Optional[Path] = None
    try:
        temp_dir = unzip_to_temporary_file(zip_content)
        invoke_command(temp_dir)
    except Exception as e:
        if temp_dir is not None:
            shutil.rmtree(temp_dir, ignore_errors=True)
        msg = LOCAL_JOB_FAILURE_MSG.format(e)
        raise MlException(message=msg, no_personal_data_message=msg) from e

    return snapshot_id


def _log_subprocess(output_io: Any, file: Any, show_in_console: bool = False) -> None:
    def log_subprocess() -> None:
        for line in iter(output_io.readline, ""):
            if show_in_console:
                print(line, end="")
            file.write(line)

    thread = Thread(target=log_subprocess)
    thread.daemon = True
    thread.start()
