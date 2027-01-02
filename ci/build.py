#!/usr/bin/env python3
"""Builds the example for every board. Run: python3 ci/build.py

The build directories are temporary, the source tree is not changed.
"""

import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLCHAIN_FILE = ROOT / "examples" / "gcc-arm-none-eabi.cmake"

BOARDS = [
    "NucleoF411RE",
    "nRF54L15DK",
    "FRDM-MCXA156",
    "EK-RA8M1",
]


def build_board(board, build_dir):
    """Returns (passed, log)."""
    commands = [
        ["cmake", "-G", "Ninja", "-S", ROOT, "-B", build_dir,
         f"-DCMAKE_TOOLCHAIN_FILE={TOOLCHAIN_FILE}", f"-DSTARTUP_BOARD={board}"],
        ["cmake", "--build", build_dir],
    ]
    log = ""
    for command in commands:
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                encoding="utf-8", errors="replace")
        log += result.stdout
        if result.returncode != 0:
            return False, log
    elf = build_dir / "examples" / "blink.elf"
    if not elf.is_file():
        return False, f"{log}{elf} is not created\n"
    return True, log


def main():
    version = subprocess.run(["arm-none-eabi-g++", "--version"], check=True, stdout=subprocess.PIPE, encoding="utf-8")
    print(version.stdout.splitlines()[0], flush=True)

    failed = []
    with tempfile.TemporaryDirectory() as out, ThreadPoolExecutor(len(BOARDS)) as pool:
        # The boards are built in parallel, each one in its own directory
        results = pool.map(build_board, BOARDS, [Path(out) / board for board in BOARDS])
        for board, (passed, log) in zip(BOARDS, results):
            print(f"{board}: {'passed' if passed else 'FAILED'}", flush=True)
            if not passed:
                failed.append(board)
                print(log, end="", flush=True)

    if failed:
        print(f"Build failed for: {', '.join(failed)}", file=sys.stderr)
        return 1
    print("All boards are built")
    return 0


if __name__ == "__main__":
    sys.exit(main())
