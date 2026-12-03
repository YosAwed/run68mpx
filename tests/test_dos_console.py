"""Exercise the public DOSCALL ABI with raw 68000 guests and real host I/O."""

import os
from pathlib import Path
import pty
import shutil
import struct
import subprocess
import sys
import tempfile


def ioctrl(mode, handle, expected):
    return (0xFF44, (mode, handle), expected)


def keyctrl(expected):
    return (0xFF24, (1,), expected)


def keysns(expected):
    return (0xFF0B, (), expected)


def kbhit(expected):
    return (0xFF06, (0xFE,), expected)


def fgetc(expected):
    return (0xFF1B, (0,), expected)


def guest(path, checks):
    words = []
    for number, (call, args, expected) in enumerate(checks, 1):
        for value in reversed(args):
            words.extend((0x3F3C, value & 0xFFFF))  # MOVE.W #value,-(SP)
        words.append(call)
        if args:
            words.append(0x508F | (len(args) * 2 << 9))  # ADDQ.L #bytes,SP
        words.extend((0x0C80, (expected >> 16) & 0xFFFF, expected & 0xFFFF,
                      0x6706, 0x3F3C, number, 0xFF4C))  # CMPI.L; BEQ.S; EXIT2
    words.append(0xFF00)
    path.write_bytes(struct.pack(f">{len(words)}H", *words))


def exercise(run68, cpu, directory):
    program = Path(directory) / "check.r"

    def run(case, checks, source, output=subprocess.DEVNULL):
        guest(program, checks)
        result = subprocess.run(
            [run68, f"--cpu={cpu}", program.name], cwd=directory,
            stdin=source, stdout=output, stderr=subprocess.PIPE, timeout=5,
        )
        if result.returncode:
            index = result.returncode - 1
            check = checks[index] if 0 <= index < len(checks) else None
            raise RuntimeError(
                f"{case} ({cpu}): exit {result.returncode}, check {check}, "
                f"stderr {result.stderr!r}"
            )

    no_input = (ioctrl(0, 0, 0), ioctrl(6, 0, 0), keysns(0), keyctrl(0), kbhit(0))
    run("closed stdin", no_input + (
        ioctrl(0, -1, -6), ioctrl(6, 20, -6), ioctrl(7, 5, -6),
        ioctrl(1, 0, 0), ioctrl(1, -1, -6), ioctrl(15, 0, -1),
    ), subprocess.DEVNULL)

    with tempfile.TemporaryFile() as redirected, tempfile.TemporaryFile() as output:
        redirected.write(b"AB")
        redirected.seek(0)
        run("regular files", (
            ioctrl(0, 0, 0), ioctrl(0, 1, 0),
            ioctrl(7, 0, 0), ioctrl(6, 1, 0), ioctrl(7, 1, 255),
            ioctrl(6, 0, 255), keysns(-1), keyctrl(ord("A")),
            keyctrl(ord("A")), fgetc(ord("A")), fgetc(ord("B")),
            ioctrl(6, 0, 0), keysns(0), keyctrl(0),
        ), redirected, output)

    read_end, write_end = os.pipe()
    try:
        run("open pipe with no bytes", no_input + (
            ioctrl(0, 1, 0), ioctrl(7, 1, 255),
        ), read_end, write_end)
        os.write(write_end, b"\0B")
        run("open pipe with buffered bytes", (
            ioctrl(6, 0, 255), keysns(-1), kbhit(0), keyctrl(0), fgetc(0),
            # The second byte is in stdio even though the pipe is now empty.
            ioctrl(6, 0, 255), keysns(-1), keyctrl(ord("B")), fgetc(ord("B")),
        ) + no_input, read_end, write_end)
        os.write(write_end, b"C")
    finally:
        os.close(write_end)
    try:
        run("pipe EOF after last byte", (keysns(-1), fgetc(ord("C")),) +
            no_input, read_end)
    finally:
        os.close(read_end)

    master, slave = pty.openpty()
    try:
        os.write(master, b"A\n")
        run("terminal", (
            ioctrl(0, 0, 0x80C1), ioctrl(0, 1, 0x80C2),
            ioctrl(7, 1, 255), keysns(-1), fgetc(ord("A")), fgetc(10),
        ), slave, slave)
    finally:
        os.close(master)
        os.close(slave)

    master, slave = pty.openpty()
    try:
        # Ctrl-D ends one read on a canonical terminal, not all later input.
        os.write(master, b"\x04A\n")
        run("terminal after Ctrl-D", (
            fgetc(-1), keysns(-1), ioctrl(6, 0, 255), fgetc(ord("A")),
        ), slave, slave)
    finally:
        os.close(master)
        os.close(slave)


def exercise_pc98(run68, cpu, directory):
    """Peeked keys go back as read, so file reads see the original byte."""
    program = Path(directory) / "check.r"
    checks = (
        kbhit(0x1F), fgetc(0x0A),
        keyctrl(0x1F), (0xFF24, (0,), 0x1F),
        keyctrl(0x1E), fgetc(0x0B),
    )
    guest(program, checks)
    with tempfile.TemporaryFile() as redirected:
        redirected.write(b"\n\n\x0b")
        redirected.seek(0)
        result = subprocess.run(
            [run68, f"--cpu={cpu}", program.name], cwd=directory,
            stdin=redirected, stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE, timeout=5,
        )
    if result.returncode:
        index = result.returncode - 1
        check = checks[index] if 0 <= index < len(checks) else None
        raise RuntimeError(
            f"pc98 keys ({cpu}): exit {result.returncode}, check {check}, "
            f"stderr {result.stderr!r}"
        )


def main():
    run68 = str(Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory(prefix="run68-dos-", dir="/tmp") as directory:
        # run68 reads run68.ini from beside its own executable.
        pc98_run68 = Path(directory) / "run68"
        shutil.copy2(run68, pc98_run68)
        (Path(directory) / "run68.ini").write_text("[all]\npc98\n")
        for cpu in ("legacy", "musashi"):
            exercise(run68, cpu, directory)
            exercise_pc98(str(pc98_run68), cpu, directory)


if __name__ == "__main__":
    main()
