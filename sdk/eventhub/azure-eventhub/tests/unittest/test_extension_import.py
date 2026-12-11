# --------------------------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------------------------
import subprocess
import sys


def test_import_extension_from_separate_directory(tmp_path):
    extensions = tmp_path / "azure" / "eventhub" / "extensions"
    extensions.mkdir(parents=True)
    (extensions / "example_checkpoint_store.py").touch()

    # A fresh interpreter includes the separate installation before importing azure.eventhub.
    subprocess.run(
        [sys.executable, "-c", "from azure.eventhub.extensions import example_checkpoint_store"],
        cwd=tmp_path,
        check=True,
    )
