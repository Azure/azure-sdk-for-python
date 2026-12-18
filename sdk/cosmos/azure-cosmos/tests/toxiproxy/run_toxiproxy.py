# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Run the Toxiproxy tests with pytest and the pinned Windows x64 Toxiproxy server.

The tests that talk to the emulator also need ACCOUNT_HOST and ACCOUNT_KEY.
"""

import argparse
import os
from pathlib import Path
import subprocess
import sys

if __package__:
    from ._toxiproxy_config import verify_server
else:
    from _toxiproxy_config import verify_server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", required=True, type=Path, help="Checked Toxiproxy server executable")
    parser.add_argument("--output", required=True, type=Path, help="A new directory for results and server logs")
    args = parser.parse_args()
    server = verify_server(args.server).resolve()
    suite = Path(__file__).resolve().parent
    package = suite.parent.parent
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    # "python -m" puts the working directory on sys.path. Run from the results folder, not the
    # package folder, so the tests import the installed test-probes wheel instead of the source tree.
    return subprocess.call(
        [
            sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
            "-c", str(package / "pytest.ini"), "--rootdir", str(package),
            "--confcutdir", str(suite), "--basetemp", str(output / "sockets"),
            "--junitxml", str(output / "pytest.xml"), str(suite),
        ],
        cwd=output,
        env=dict(os.environ, TOXIPROXY_SERVER=str(server)),
    )


if __name__ == "__main__":
    sys.exit(main())
