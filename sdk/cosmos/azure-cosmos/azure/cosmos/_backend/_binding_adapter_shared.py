# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Code shared by the sync and async adapters, BindingAdapter and AsyncBindingAdapter.

This covers client setup, connecting to the service, converting errors, and
cleanup. Each client keeps its own settings. Creating a client checks its
settings but does not connect to the service.
"""
from __future__ import annotations

import contextvars
import logging
import os
import sys
import threading
import time
from contextlib import contextmanager
from concurrent.futures import Future
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Iterator, Optional, Tuple, Type, Union

from azure.core.exceptions import ServiceRequestError, ServiceResponseError
from azure.core.utils import CaseInsensitiveDict

from ._binding_conversions import acquire_driver_handle_args, response_exception_from_binding
from .contracts import PreparedClientConfig, PreparedPageRequest, PreparedRequest
from .errors import BindingProtocolError, PagePreflightError, UnsupportedQueryError, UNSUPPORTED_AGGREGATE_QUERY_MESSAGE
from .operations import get_page_binding_function_name
from ..exceptions import CosmosClientTimeoutError, CosmosHttpResponseError
from .._constants import _Constants
from ..runtime import CosmosRuntime

if TYPE_CHECKING:
    from .._rust import _DriverHandle

_LOGGER = logging.getLogger(__name__)

_BindingErrorMatcher = Union[Type[BaseException], Tuple[Type[BaseException], ...]]
_NO_BINDING_ERRORS: Tuple[Type[BaseException], ...] = ()

_QUERY_PLAN_INTEROP_DIRECTORY_ENV = "AZURE_COSMOS_QUERYPLANINTEROP_DIR"
_QUERY_PLAN_INTEROP_CONFIG_LOCK = threading.Lock()


def configure_packaged_query_plan_interop(rust_module: Optional[Any]) -> None:
    """Use the packaged query-planning library when no directory is configured.

    Leave AZURE_COSMOS_QUERYPLANINTEROP_DIR unchanged if set. If the package has no library
    directory, let the Rust extension locate the library.

    :param rust_module: The azure.cosmos._rust module, or None when it is not installed.
    :type rust_module: typing.Any
    """
    if rust_module is None:
        return
    module_file = getattr(rust_module, "__file__", None)
    if not module_file or _QUERY_PLAN_INTEROP_DIRECTORY_ENV in os.environ:
        return

    try:
        package_directory = Path(module_file).resolve().parent / ".libs"
        if package_directory.is_dir():
            with _QUERY_PLAN_INTEROP_CONFIG_LOCK:
                os.environ.setdefault(_QUERY_PLAN_INTEROP_DIRECTORY_ENV, str(package_directory))
    except OSError:
        _LOGGER.warning(
            "The SDK could not configure local query planning. Queries may need to request a plan from the service.",
            exc_info=True,
        )


def _binding_error_type(rust_module: Optional[Any], name: str) -> _BindingErrorMatcher:
    """Return the named Rust exception class, or an empty tuple if the extension is absent.

    An installed extension must export a valid exception class.

    :param rust_module: The azure.cosmos._rust module, or None when it is not installed.
    :type rust_module: typing.Any
    :param name: Required exception export name.
    :type name: str
    :return: Exception class, or an empty tuple when azure.cosmos._rust is not installed.
    :rtype: type[BaseException] or tuple[type[BaseException], ...]
    """
    if rust_module is None:
        return _NO_BINDING_ERRORS
    exc = getattr(rust_module, name, None)
    if isinstance(exc, type) and issubclass(exc, BaseException):
        return exc
    raise RuntimeError(
        "The compiled azure.cosmos._rust extension does not export {0}; "
        "rebuild it from the current source.".format(name)
    )


def transport_exception_from_binding(exc: BaseException) -> Union[ServiceRequestError, ServiceResponseError]:
    """Use ServiceRequestError only for a confirmed failure before sending.

    :param BaseException exc: Transport exception raised by the binding.
    :return: ServiceRequestError if the request was not sent, otherwise ServiceResponseError.
    :rtype: ~azure.core.exceptions.ServiceRequestError or ~azure.core.exceptions.ServiceResponseError
    """
    if getattr(exc, "_cosmos_request_not_sent", False) is True:
        return ServiceRequestError(message=str(exc))
    return ServiceResponseError(message=str(exc))


def driver_transport_error_type(rust_module: Optional[Any]) -> _BindingErrorMatcher:
    """Return the Rust transport exception class, if available.

    A transport error has no HTTP response; the request may still have reached the service.

    :param rust_module: The azure.cosmos._rust module, or None when it is not installed.
    :type rust_module: typing.Any
    :return: Transport exception class, or an empty tuple when azure.cosmos._rust is not installed.
    :rtype: type[BaseException] or tuple[type[BaseException], ...]
    """
    return _binding_error_type(rust_module, "_DriverTransportError")


def driver_unsupported_query_error_type(rust_module: Optional[Any]) -> _BindingErrorMatcher:
    """Return the Rust exception class for unsupported queries, if available.

    :param rust_module: The azure.cosmos._rust module, or None when it is not installed.
    :type rust_module: typing.Any
    :return: Unsupported-query exception class, or an empty tuple when azure.cosmos._rust is not installed.
    :rtype: type[BaseException] or tuple[type[BaseException], ...]
    """
    return _binding_error_type(rust_module, "_UnsupportedQueryFeatureError")


def is_credential_error(error: BaseException) -> bool:
    """Return whether the exception was marked as coming from the credential.

    :param error: Exception raised by a call to azure.cosmos._rust.
    :type error: BaseException
    :return: Whether this is the credential's own exception.
    :rtype: bool
    """
    attributes = BaseException.__dict__["__dict__"].__get__(error)
    return attributes.get("_cosmos_credential_error") is True


def operation_timeout_error(error: TimeoutError) -> CosmosClientTimeoutError:
    """Build a client timeout error, preserving a reported HTTP 429 and substatus as its cause.

    :param error: Timeout that may carry the last throttle status.
    :type error: TimeoutError
    :return: Client timeout whose cause preserves verified throttle status when available.
    :rtype: ~azure.cosmos.exceptions.CosmosClientTimeoutError
    """
    attributes = BaseException.__dict__["__dict__"].__get__(error)
    if "_cosmos_timeout_throttle_status" not in attributes:
        return CosmosClientTimeoutError(error=error)
    status = attributes["_cosmos_timeout_throttle_status"]
    if not isinstance(status, tuple) or len(status) != 2:
        raise BindingProtocolError("The timeout included invalid throttling information.")
    # Only exact int values are accepted; bool and other int subclasses are rejected.
    if (
        type(status[0]) is not int  # pylint: disable=unidiomatic-typecheck
        or status[0] != 429
        or type(status[1]) is not int  # pylint: disable=unidiomatic-typecheck
        or not 0 <= status[1] < 2**32
    ):
        raise BindingProtocolError("The timeout included invalid throttling information.")
    cause = CosmosHttpResponseError(
        status_code=status[0],
        sub_status=status[1] or None,
        message=(
            "The last completed request before the operation timeout returned HTTP 429; "
            "response details are unavailable."
        ),
    )
    return CosmosClientTimeoutError(error=cause)


@contextmanager
def page_binding_call_errors(
    deadline: Optional[float],
    unsupported_query_error: _BindingErrorMatcher,
    transport_error: _BindingErrorMatcher,
) -> Iterator[None]:
    """Translate page-fetch errors without changing cancellation or credential timeouts.

    Only a timeout with an operation deadline becomes a client timeout. Translate unsupported
    queries and transport failures to their public exceptions, preserving the original cause. A
    failure does not establish whether the service received the request.

    :param deadline: Absolute monotonic deadline, or None for no timeout conversion.
    :type deadline: float or None
    :param unsupported_query_error: Exception class or tuple of classes for unsupported queries.
    :type unsupported_query_error: type[BaseException] or tuple[type[BaseException], ...]
    :param transport_error: Exception class or tuple of classes for transport failures.
    :type transport_error: type[BaseException] or tuple[type[BaseException], ...]
    :return: Context manager translating page-fetch errors.
    :rtype: contextlib.AbstractContextManager[None]
    """
    try:
        yield
    except TimeoutError as exc:
        if deadline is None or is_credential_error(exc):
            raise
        raise operation_timeout_error(exc) from exc
    except unsupported_query_error as exc:
        message = str(exc)
        prefix, marker, feature = message.partition("unsupported query feature: ")
        if marker and (feature == "aggregates" or feature.startswith("aggregates ")):
            message = f"{prefix}{UNSUPPORTED_AGGREGATE_QUERY_MESSAGE}\nDetails: {feature}"
        raise UnsupportedQueryError(message) from exc
    except transport_error as exc:
        raise transport_exception_from_binding(exc) from exc


def validate_page_request(
    prepared: PreparedPageRequest,
    binding: Optional[Any],
    lookup_binding_function: Callable[[Optional[str]], Optional[Any]],
    adapter_name: str,
) -> None:
    """Check page support for the requested operation and cursor mode without fetching data.

    Raise PagePreflightError for an absent extension or unsupported mode, and RuntimeError if a
    required function is missing or not callable.

    :param prepared: Page request whose operation and cursor mode require validation.
    :type prepared: ~azure.cosmos._backend.contracts.PreparedPageRequest
    :param binding: The azure.cosmos._rust module, or None when it is not installed.
    :type binding: typing.Any
    :param lookup_binding_function: Lookup accepting a function name or None.
    :type lookup_binding_function: typing.Callable
    :param adapter_name: Adapter name included in error messages.
    :type adapter_name: str
    """
    if binding is None:
        raise PagePreflightError(
            "A component needed to fetch pages is unavailable. "
            "Reinstall the azure-cosmos package for your platform and Python version."
        )
    uses_cursor = prepared.cursor is not None
    binding_function_name = get_page_binding_function_name(prepared.op, uses_cursor=uses_cursor)
    if binding_function_name is None:
        raise PagePreflightError(
            f"{adapter_name}.execute_pages does not yet support op={prepared.op!r}."
        )
    binding_function = lookup_binding_function(binding_function_name)
    if not callable(binding_function):
        raise RuntimeError(
            "The installed azure-cosmos package cannot fetch pages for this operation. "
            "Reinstall the package and try again."
        )


_TRACED_PAGE_OPERATIONS = frozenset(("list_databases", "query_databases", "list_containers", "query_containers"))
_TRACED_CURSOR_PAGE_OPERATIONS = frozenset(("read_items", "read_all_items", "query_items", "query_items_change_feed"))


def page_operation_is_traced(prepared: PreparedPageRequest) -> bool:
    """Return whether the page fetch records its own operation diagnostics.

    Database and container feeds do; item feeds do only when they use a cursor.

    :param prepared: Page request to check.
    :type prepared: ~azure.cosmos._backend.contracts.PreparedPageRequest
    :return: True if the page fetch records operation diagnostics.
    :rtype: bool
    """
    if prepared.op in _TRACED_PAGE_OPERATIONS:
        return True
    return prepared.op in _TRACED_CURSOR_PAGE_OPERATIONS and prepared.cursor is not None


def release_driver_handle_quietly(driver_handle: _DriverHandle, binding: Any) -> None:
    """Release this client's driver handle, logging failures without exposing the handle.

    :param driver_handle: Driver handle to release.
    :type driver_handle: ~azure.cosmos._rust._DriverHandle
    :param binding: The azure.cosmos._rust module, which exports ``release_driver_handle``.
    :type binding: typing.Any
    """
    release = getattr(binding, "release_driver_handle", None)
    if release is None:
        return
    try:
        release(driver_handle)
    except Exception:  # pylint: disable=broad-except
        # The exception text can contain the handle, so it is not logged.
        _LOGGER.debug("Failed releasing the driver handle")


def close_credential_bridge_quietly(credential: Optional[Any]) -> None:
    """Release this client's bridge reference without closing the caller's credential.

    :param credential: Stored credential or bridge whose SDK-owned use should be released.
    :type credential: typing.Any
    """
    closer = getattr(credential, "_close_cosmos_async_bridge", None)
    if callable(closer):
        try:
            closer()
        except Exception:  # pylint: disable=broad-except
            _LOGGER.debug("Failed closing async-credential bridge", exc_info=True)


def finalize_adapter_resources(credential: Optional[Any], driver_handle: Optional[_DriverHandle], binding: Any) -> None:
    """Release an abandoned adapter's bridge and driver handle.

    Prefer explicit close. Finalizer cleanup may block if the interpreter is shutting down or a
    worker cannot start.

    :param credential: Detached credential or bridge, or None.
    :type credential: typing.Any
    :param driver_handle: Detached owning driver handle, or None.
    :type driver_handle: ~azure.cosmos._rust._DriverHandle or None
    :param binding: The azure.cosmos._rust module.
    :type binding: typing.Any
    """
    if credential is None and driver_handle is None:
        return

    def teardown() -> None:
        try:
            close_credential_bridge_quietly(credential)
        finally:
            if driver_handle is not None:
                release_driver_handle_quietly(driver_handle, binding)

    if sys.is_finalizing():
        teardown()
        return

    try:
        threading.Thread(target=teardown, name="cosmos-rust-finalizer", daemon=True).start()
    except RuntimeError:
        if not sys.is_finalizing():
            _LOGGER.warning("Could not start finalizer worker; cleaning up on the finalizing thread")
        teardown()


class BindingAdapterShared:
    """Provide common setup and cleanup for BindingAdapter and AsyncBindingAdapter.

    Both classes inherit these methods so a setup or cleanup correction can
    be made in one place. Each constructor calls _init_shared::

        BindingAdapter construction
            -> _init_shared stores fields on that BindingAdapter object

        AsyncBindingAdapter construction
            -> _init_shared stores fields on that AsyncBindingAdapter object

    There is no additional BindingAdapterShared object holding the settings.
    The classes share this implementation, not one set of client fields.

    The sync and async classes each decide how a caller waits for the client
    to connect and for operations to finish.
    """

    # Concrete constructors initialize these fields through _init_shared.
    _endpoint: str
    _master_key: Optional[str]
    _token_credential: Optional[Any]
    _client_config: Optional[PreparedClientConfig]
    _runtime: Optional[CosmosRuntime]
    _init_future: Optional[Future[_DriverHandle]]
    _driver_handle: Optional[_DriverHandle]
    _driver_handle_lock: Any
    _closing: bool

    def _init_shared(
        self,
        endpoint: str,
        master_key: Optional[str],
        client_config: Optional[PreparedClientConfig],
        token_credential: Optional[Any],
        runtime: Optional[CosmosRuntime] = None,
    ) -> None:
        """Save this client's inputs so later operations can use them.

        The customer app supplies these values once, when it creates the client.
        They are kept like this::

            CosmosClient
                -> _adapter: BindingAdapter object
                    -> _endpoint: supplied account address
                    -> _master_key: supplied account key
                    -> _client_config: PreparedClientConfig
                        -> preferred_locations: ("West US",)

        This example uses an account key. The async CosmosClient keeps the same
        fields on an AsyncBindingAdapter.

        If a runtime is passed in, it is kept and used later. If not, the default
        runtime is used when the client first connects to the service.

        Raise ValueError if the settings contain connection timeout, read timeout,
        or proxy settings, which belong to CosmosRuntime. Also raise ValueError for
        fault injection rules unless the SDK was built for testing.

        :param endpoint: Cosmos account endpoint URL.
        :type endpoint: str
        :param master_key: Account key, or None for token authentication.
        :type master_key: str or None
        :param client_config: Prepared client settings, or None for defaults.
        :type client_config: ~azure.cosmos._backend.contracts.PreparedClientConfig or None
        :param token_credential: Borrowed token credential, or None for account-key authentication.
        :type token_credential: typing.Any
        :param runtime: Explicit runtime to retain, or None to select the default at acquisition.
        :type runtime: ~azure.cosmos.runtime.CosmosRuntime or None
        """
        self._endpoint = endpoint
        self._master_key = master_key
        # The async adapter links an async credential to its event loop on first use.
        # Master-key clients have no token credential.
        self._token_credential = token_credential
        if token_credential is not None:
            override = os.environ.get(_Constants.AAD_SCOPE_OVERRIDE) or None
            if override is not None:
                client_config = replace(
                    client_config or PreparedClientConfig(), aad_scope_override=override
                )
        # These settings, such as preferred regions, are used when the client connects.
        self._client_config = client_config
        self._runtime = runtime
        # Connect at async __aenter__() or at the first operation, then reuse the
        # connection until close. Several operations may try to connect at once, so
        # read or change _init_future and _driver_handle only while holding
        # _driver_handle_lock. This makes sure only one connection attempt starts.
        self._init_future: Optional[Future[_DriverHandle]] = None
        self._driver_handle: Optional[_DriverHandle] = None
        self._driver_handle_lock = threading.Lock()
        # Once close sets this flag, do not acquire another driver for the client.
        self._closing = False
        try:
            if runtime is not None and not isinstance(runtime, CosmosRuntime):
                raise TypeError("runtime must be CosmosRuntime or None.")
            try:
                from azure.cosmos import _rust
            except ImportError as error:
                raise ImportError(
                    "A component needed to initialize the client could not be loaded. "
                    "Reinstall the azure-cosmos package for your platform and Python version.",
                    name="azure.cosmos._rust",
                ) from error

            if not hasattr(_rust, "_DriverHandle"):
                raise RuntimeError(
                    "The compiled azure.cosmos._rust extension lacks owning driver handles; "
                    "rebuild it from the current source."
                )
            validate_runtime = getattr(_rust, "_validate_runtime_configuration", None)
            if not callable(validate_runtime):
                raise RuntimeError(
                    "The compiled azure.cosmos._rust extension does not export "
                    "_validate_runtime_configuration; rebuild it from the current source."
                )
            validate_runtime(client_config)
        except BaseException:
            # Creating the client failed, so drop the saved credential.
            self._token_credential = None
            raise

    def abort_construction(self) -> None:
        """Mark failed construction closed and clear runtime and credential references."""
        with self._driver_handle_lock:
            self._closing = True
            self._runtime = None
        self._close_token_credential_bridge()

    def _with_client_headers(self, prepared: PreparedRequest) -> PreparedRequest:
        """Keep unrelated client defaults when a call overrides a header.

        :param prepared: Request with per-call header overrides.
        :type prepared: ~azure.cosmos._backend.contracts.PreparedRequest
        :return: Request containing merged headers, or the original when no defaults apply.
        :rtype: ~azure.cosmos._backend.contracts.PreparedRequest
        """
        if self._client_config is None or not self._client_config.headers:
            return prepared
        headers = CaseInsensitiveDict(self._client_config.headers)
        headers.update(prepared.headers)
        return replace(prepared, headers=headers)

    def _request_deadline(
        self, deadline: Optional[float], timeout: Optional[float] = None
    ) -> Optional[float]:
        """Keep an existing deadline; otherwise set one for this request from ``timeout``.

        :param deadline: Existing absolute monotonic deadline, or None.
        :type deadline: float or None
        :param timeout: Time limit for this request in seconds, or None to use the client default.
        :type timeout: float or None
        :return: Absolute monotonic deadline, or None if no timeout is configured.
        :rtype: float or None
        """
        if deadline is not None:
            return deadline
        if timeout is None and self._client_config is not None:
            timeout = self._client_config.operation_timeout_seconds
        return None if timeout is None else time.monotonic() + timeout

    def _start_driver_acquisition(self, binding: Any, logger: logging.Logger) -> Future[_DriverHandle]:
        """Start getting the driver handle in a background thread, or join the attempt already running.

        The caller must hold _driver_handle_lock.

        Only one attempt runs at a time. Every caller gets the same future, which
        holds the handle, or the error, when the attempt finishes. The client's
        saved inputs are copied before the thread starts, so closing the client
        during the attempt does not affect them. The caller's context variables
        are also copied, because a new thread starts without them. The thread
        is a daemon thread, so Python does not wait for it when the program
        exits. If the thread cannot be started, the error is raised and the
        next request tries again.

        :param binding: The azure.cosmos._rust module.
        :type binding: typing.Any
        :param logger: Logger that records a failed attempt.
        :type logger: logging.Logger
        :return: Future that holds the driver handle, or the error if the attempt fails.
        :rtype: concurrent.futures.Future[azure.cosmos._rust._DriverHandle]
        """
        future = self._init_future
        if future is None:
            args = self._acquire_driver_handle_args()
            context = contextvars.copy_context()
            future = Future()
            self._init_future = future
            try:
                threading.Thread(
                    target=context.run,
                    args=(self._acquire_driver_handle, future, binding, self._runtime, args, logger),
                    name="cosmos-driver-acquisition",
                    daemon=True,
                ).start()
            except BaseException as error:
                self._init_future = None
                future.set_exception(error)
                raise
        return future

    def _acquire_driver_handle(
        self,
        future: Future[_DriverHandle],
        binding: Any,
        runtime: Optional[CosmosRuntime],
        args: tuple[Any, ...],
        logger: logging.Logger,
    ) -> None:
        """Run in the background thread: get the driver handle and give the result to the waiting requests.

        If the client is still open, the handle is saved on the client. If the
        client was closed while the handle was being fetched, the handle is
        released and the waiting requests get a RuntimeError. Any error is
        passed to the waiting requests, and the next request starts a new
        attempt.

        :param future: Future that receives the handle or the error.
        :type future: concurrent.futures.Future[azure.cosmos._rust._DriverHandle]
        :param binding: The azure.cosmos._rust module.
        :type binding: typing.Any
        :param runtime: The client's runtime, or None to use the default runtime.
        :type runtime: ~azure.cosmos.runtime.CosmosRuntime or None
        :param args: The client's saved inputs, copied before the thread started.
        :type args: tuple[typing.Any, ...]
        :param logger: Logger that records a failed attempt.
        :type logger: logging.Logger
        """
        try:
            handle = self._initialize_driver(binding, runtime, acquisition_args=args)
            with self._driver_handle_lock:
                closed = self._closing
                if not closed:
                    self._driver_handle = handle
            if closed:
                release_driver_handle_quietly(handle, binding)
                raise RuntimeError(
                    "CosmosClient was closed during initialization. Create a new client to send requests."
                )
        # Catch every error, including KeyboardInterrupt, so waiting requests never wait forever.
        except BaseException as error:  # pylint: disable=broad-exception-caught
            with self._driver_handle_lock:
                self._init_future = None
            future.set_exception(error)
            logger.debug("Client initialization failed")
        else:
            with self._driver_handle_lock:
                self._init_future = None
            future.set_result(handle)

    def _initialize_driver(
        self,
        binding: Any,
        runtime: Optional[CosmosRuntime] = None,
        *,
        acquisition_args: Optional[tuple[Any, ...]] = None,
    ) -> _DriverHandle:
        """Ask the compiled part of the SDK (azure.cosmos._rust) for a driver handle, using the client's saved inputs.

        The compiled part of the SDK reuses a driver that has the same account address,
        credential, settings and runtime, or creates a new one. Creating one sends a
        request to the service backend to read the account's details. If runtime is
        None, the default runtime is used.

        This method only returns the handle. It does not save it on the client.
        These failures are converted to public exceptions; other errors are raised unchanged:

        - an error response from the service backend becomes CosmosHttpResponseError;
        - a connection failure during account discovery becomes ServiceRequestError when the lookup was not sent;
        - other transport failures become ServiceResponseError.

        :param binding: The azure.cosmos._rust module.
        :type binding: typing.Any
        :param runtime: The client's runtime, or None to use the default runtime.
        :type runtime: ~azure.cosmos.runtime.CosmosRuntime or None
        :keyword acquisition_args: Inputs copied before a background thread started, or None to read the
            client's saved inputs.
        :paramtype acquisition_args: tuple[typing.Any, ...] or None
        :return: The driver handle. The driver stays available while this handle exists.
        :rtype: ~azure.cosmos._rust._DriverHandle
        """
        configure_packaged_query_plan_interop(binding)
        # Use the copied inputs when given, because closing the client can clear the saved ones.
        args = self._acquire_driver_handle_args() if acquisition_args is None else acquisition_args
        try:
            if runtime is not None:
                # runtime._handle is private to the SDK. This class is allowed to use it.
                return binding.acquire_driver_handle(*args, runtime=runtime._handle)  # pylint: disable=protected-access
            return binding.acquire_driver_handle(*args)
        except _binding_error_type(binding, "_DriverResponseError") as exc:
            raise response_exception_from_binding(exc) from exc
        except driver_transport_error_type(binding) as exc:
            raise transport_exception_from_binding(exc) from exc

    def _acquire_driver_handle_args(self) -> tuple[Any, ...]:
        """Build the arguments for acquiring this client's driver handle.

        :return: Positional arguments captured from this client's inputs.
        :rtype: tuple[typing.Any, ...]
        """
        return acquire_driver_handle_args(
            self._endpoint,
            self._master_key,
            self._client_config,
            self._token_credential,
        )

    def _close_token_credential_bridge(self) -> None:
        """Release this client's async credential bridge, not the customer's credential."""
        close_credential_bridge_quietly(self._take_token_credential_for_close())

    def _take_token_credential_for_close(self) -> Optional[Any]:
        """Detach this client's stored credential for cleanup outside the lock.

        Read and clear the reference under the same lock so concurrent cleanup
        callers cannot both take it. Return None if no credential is stored,
        including when another caller has already taken it.

        This only transfers the reference. It does not release the async
        credential bridge or close the customer's credential.

        :return: Detached credential or bridge, or None when already removed.
        :rtype: typing.Any
        """
        with self._driver_handle_lock:
            credential = self._token_credential
            self._token_credential = None
            return credential
