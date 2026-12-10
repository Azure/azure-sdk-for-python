# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Prints where a test's child process is waiting, if it runs too long.

``sdk_subprocess`` starts this in each child process when
``AZURE_COSMOS_TEST_CHILD_STACK_DUMP_SECONDS`` is set. The stacks go to stderr, so a
test that stops the child for running too long can show them in its failure report.

The Python stacks are read by a normal thread that holds the GIL. ``faulthandler``
is not used: it reads other threads without the GIL, which can crash a process
while threads started by the SDK's compiled code are running.
"""

import os
import subprocess
import sys
import tempfile
import threading
import traceback


def start(seconds: float) -> None:
    """Prints the stacks of every thread once, after ``seconds``.

    On macOS it then also prints a native stack sample from the ``sample`` tool,
    which shows where threads outside Python, such as those started by the SDK's compiled code,
    are waiting.
    """
    timer = threading.Timer(seconds, _dump, args=(seconds,))
    timer.daemon = True
    timer.name = "cosmos-test-stack-dump"
    timer.start()


def _dump(seconds: float) -> None:
    names = {thread.ident: thread.name for thread in threading.enumerate()}
    lines = [f"\n--- Python stacks of process {os.getpid()} after {seconds:g} seconds ---\n"]
    for ident, frame in sys._current_frames().items():  # pylint: disable=protected-access
        lines.append(f"Thread {names.get(ident, '?')} ({ident}):\n")
        lines.extend(traceback.format_stack(frame))
    sys.stderr.write("".join(lines))
    sys.stderr.flush()
    if sys.platform == "darwin":
        sys.stderr.write(f"\n--- native stack sample of process {os.getpid()} ---\n{_native_sample()}\n")
        sys.stderr.flush()


def _native_sample() -> str:
    report = os.path.join(tempfile.gettempdir(), f"cosmos-child-{os.getpid()}.sample.txt")
    try:
        done = subprocess.run(
            ["/usr/bin/sample", str(os.getpid()), "1", "-mayDie", "-file", report],
            capture_output=True, text=True, timeout=10, check=False,
        )
        with open(report, encoding="utf-8", errors="replace") as file:
            text = file.read()
        os.remove(report)
    except (OSError, subprocess.SubprocessError) as error:
        return f"native stack sample failed: {error!r}"
    return done.stdout + done.stderr + text
