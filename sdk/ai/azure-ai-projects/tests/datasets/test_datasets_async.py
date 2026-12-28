# pylint: disable=line-too-long,useless-suppression
# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
import os
import re
from unittest.mock import AsyncMock, MagicMock

import pytest
from test_base import TestBase, EnvVar, queryServicePreparer
from devtools_testutils.aio import recorded_by_proxy_async
from devtools_testutils import is_live, is_live_and_not_recording, add_general_regex_sanitizer
from azure.ai.projects.aio import AIProjectClient
from azure.ai.projects.aio.operations._patch_datasets_async import DatasetsOperations
from azure.ai.projects.models import AsyncDatasetGenerationLROPoller, DatasetVersion, DatasetType
from azure.ai.projects.models._enums import ConnectionType
from azure.core.exceptions import HttpResponseError

# Construct the paths to the data folder and data file used in this test
script_dir = os.path.dirname(os.path.abspath(__file__))
data_folder = os.environ.get("DATA_FOLDER", os.path.join(script_dir, "../test_data/datasets"))
data_file1 = os.path.join(data_folder, "data_file1.txt")
data_file2 = os.path.join(data_folder, "data_file2.txt")


@pytest.mark.asyncio
async def test_begin_create_generation_job_exposes_job_id_async():
    """The async create operation exposes its job ID without SDK polling."""
    operation = DatasetsOperations.__new__(DatasetsOperations)
    operation._client = MagicMock()  # pylint: disable=protected-access
    operation._config = MagicMock(polling_interval=0)  # pylint: disable=protected-access
    operation._serialize = MagicMock()  # pylint: disable=protected-access
    operation._serialize.url.return_value = "https://example.test"  # pylint: disable=protected-access
    operation._deserialize = MagicMock()  # pylint: disable=protected-access

    initial_response = MagicMock()
    initial_response.http_response.json.return_value = {"id": "job-async"}
    initial_response.http_response.read = AsyncMock()
    operation._create_generation_job_initial = AsyncMock(  # pylint: disable=protected-access
        return_value=initial_response
    )

    poller = await operation.begin_create_generation_job(job={}, polling=False)

    assert isinstance(poller, AsyncDatasetGenerationLROPoller)
    assert poller.details["job_id"] == "job-async"


@pytest.mark.skipif(
    not is_live_and_not_recording(),
    reason="Skipped when using recordings due to flakiness of recording blob storage calls",
)
class TestDatasetsAsync(TestBase):

    # To run this test, use the following command in the \sdk\ai\azure-ai-projects folder:
    # cls & pytest tests\datasets\test_datasets_async.py::TestDatasetsAsync::test_datasets_upload_file_async -s
    @queryServicePreparer(EnvVar.foundry_project_endpoint)
    @recorded_by_proxy_async
    async def test_datasets_upload_file_async(self, **kwargs):

        dataset_name = self.test_datasets_params["dataset_name_3"]
        dataset_version = self.test_datasets_params["dataset_version"]
        expected_dataset_name = dataset_name if is_live() else "sanitized-dataset-name"
        add_general_regex_sanitizer(
            regex=r"test-dataset-name-\d{5}", value="sanitized-dataset-name", function_scoped=True
        )

        async with self.create_async_client(**kwargs) as project_client:

            print("Get the default Azure Storage connection to use for uploading files.")
            connection_name = (await project_client.connections.get_default(ConnectionType.AZURE_STORAGE_ACCOUNT)).name
            print(
                f"[test_datasets_upload_file_async] Upload a single file and create a new Dataset `{dataset_name}`, version `{dataset_version}`, to reference the file."
            )
            dataset: DatasetVersion = await project_client.datasets.upload_file(
                name=dataset_name,
                version=str(dataset_version),
                file_path=data_file1,
                connection_name=connection_name,
            )
            print(dataset)
            TestBase.validate_dataset(
                dataset,
                expected_dataset_type=DatasetType.URI_FILE,
                expected_dataset_name=expected_dataset_name,
                expected_dataset_version=str(dataset_version),
            )

            print(f"[test_datasets_upload_file] Get an existing Dataset version `{dataset_version}`:")
            dataset = await project_client.datasets.get(name=dataset_name, version=dataset_version)
            print(dataset)
            TestBase.validate_dataset(
                dataset,
                expected_dataset_type=DatasetType.URI_FILE,
                expected_dataset_name=expected_dataset_name,
                expected_dataset_version=str(dataset_version),
            )

            print(
                f"[test_datasets_upload_file] Upload a single file and create a new version in existing Dataset `{dataset_name}`, to reference the file."
            )
            dataset: DatasetVersion = await project_client.datasets.upload_file(
                name=dataset_name,
                version=str(dataset_version + 1),
                file_path=data_file2,
                connection_name=connection_name,
            )
            print(dataset)
            TestBase.validate_dataset(
                dataset,
                expected_dataset_type=DatasetType.URI_FILE,
                expected_dataset_name=expected_dataset_name,
                expected_dataset_version=str(dataset_version + 1),
            )

            print(f"[test_datasets_upload_file] Get credentials of an existing Dataset version `{dataset_version}`:")
            dataset_credential = await project_client.datasets.get_credentials(
                name=dataset_name, version=str(dataset_version)
            )
            print(dataset_credential)
            TestBase.validate_dataset_credential(dataset_credential)

            # pylint: disable=pointless-string-statement
            """
            print("[test_datasets_upload_file] List latest versions of all Datasets:")
            empty = True
            for dataset in project_client.datasets.list():
                empty = False
                print(dataset)
                TestBase.validate_dataset(dataset)
            assert not empty

            print(f"[test_datasets_upload_file] Listing all versions of the Dataset named `{dataset_name}`:")
            empty = True
            for dataset in project_client.datasets.list_versions(name=dataset_name):
                empty = False
                print(dataset)
                TestBase.validate_dataset(dataset, expected_dataset_name=dataset_name)
            assert not empty
            """

            print(
                f"[test_datasets_upload_file] Delete Dataset `{dataset_name}`, version `{dataset_version}` that was created above."
            )
            await project_client.datasets.delete(name=dataset_name, version=str(dataset_version))
            await project_client.datasets.delete(name=dataset_name, version=str(dataset_version + 1))

            print(
                "[test_datasets_upload_file] Delete the same (now non-existing) Dataset. REST API call should return 204 (No content). This call should NOT throw an exception."
            )
            await project_client.datasets.delete(name=dataset_name, version=str(dataset_version))

            print(
                f"[test_datasets_upload_file] Try to get a non-existing Dataset `{dataset_name}`, version `{dataset_version}`. This should throw an exception."
            )
            try:
                exception_thrown = False
                dataset = await project_client.datasets.get(name=dataset_name, version=str(dataset_version))
            except HttpResponseError as e:
                exception_thrown = True
                print(f"Expected exception occurred: {e}")
                assert "Could not find asset with ID" in e.message
            assert exception_thrown

    # To run this test, use the following command in the \sdk\ai\azure-ai-projects folder:
    # cls & pytest tests\datasets\test_datasets_async.py::TestDatasetsAsync::test_datasets_upload_folder_async -s
    @queryServicePreparer(EnvVar.foundry_project_endpoint)
    @recorded_by_proxy_async
    async def test_datasets_upload_folder_async(self, **kwargs):

        endpoint = kwargs.pop("foundry_project_endpoint")
        print("\n=====> Endpoint:", endpoint)

        dataset_name = self.test_datasets_params["dataset_name_4"]
        dataset_version = self.test_datasets_params["dataset_version"]
        expected_dataset_name = dataset_name if is_live() else "sanitized-dataset-name"
        add_general_regex_sanitizer(
            regex=r"test-dataset-name-\d{5}", value="sanitized-dataset-name", function_scoped=True
        )

        async with AIProjectClient(
            endpoint=endpoint,
            credential=self.get_credential(AIProjectClient, is_async=True),
        ) as project_client:

            print("Get the default Azure Storage connection to use for uploading files.")
            connection_name = (await project_client.connections.get_default(ConnectionType.AZURE_STORAGE_ACCOUNT)).name
            print(
                f"[test_datasets_upload_folder_async] Upload files in a folder (including sub-folders) and create a new version `{dataset_version}` in the same Dataset, to reference the files."
            )
            dataset = await project_client.datasets.upload_folder(
                name=dataset_name,
                version=str(dataset_version),
                folder=data_folder,
                connection_name=connection_name,
                file_pattern=re.compile(r"\.(txt|csv|md)$", re.IGNORECASE),
            )
            print(dataset)
            TestBase.validate_dataset(
                dataset,
                expected_dataset_type=DatasetType.URI_FOLDER,
                expected_dataset_name=expected_dataset_name,
                expected_dataset_version=str(dataset_version),
            )

            print(f"[test_datasets_upload_file] Get an existing Dataset version `{dataset_version}`:")
            dataset = await project_client.datasets.get(name=dataset_name, version=str(dataset_version))
            print(dataset)
            TestBase.validate_dataset(
                dataset,
                expected_dataset_type=DatasetType.URI_FOLDER,
                expected_dataset_name=expected_dataset_name,
                expected_dataset_version=str(dataset_version),
            )

            print(f"[test_datasets_upload_file] Get credentials of an existing Dataset version `{dataset_version}`:")
            dataset_credential = await project_client.datasets.get_credentials(
                name=dataset_name, version=str(dataset_version)
            )
            print(dataset_credential)
            TestBase.validate_dataset_credential(dataset_credential)

            print(
                f"[test_datasets_upload_file] Delete Dataset `{dataset_name}`, version `{dataset_version}` that was created above."
            )
            await project_client.datasets.delete(name=dataset_name, version=str(dataset_version))
