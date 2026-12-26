"""Verify F446 flash, UART outcomes, and B2c checkpoint injection over SWD."""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import select
import subprocess
import tempfile
import termios
import time
import tty
from pathlib import Path

from ppe.platforms.armv7em import trigger
from ppe.qemu.memtrace import symbol_addrs, unwind_entry
from ppe.scanner.scan import scan_elf

PROJECT = Path(__file__).resolve().parents[1]


def capture(fd: int, last_prefix: bytes) -> bytes:
    deadline = time.monotonic() + 5
    data = bytearray()
    while (remaining := deadline - time.monotonic()) > 0:
        if not select.select([fd], [], [], remaining)[0]:
            break
        data.extend(os.read(fd, 4096))
        if any(line.endswith(b"\r") and line.startswith(last_prefix)
               for line in data.split(b"\n")[:-1]):
            break
    return bytes(data)


def checkpoint(image: Path, site: str, request: int, redirect: bool) -> str:
    symbols = symbol_addrs(image)
    pc = symbols[site] & ~1
    trace = symbols["PPE_B2C_TRACE"]
    if redirect:
        sites = scan_elf(image, "f446-checkpoints", "stm32f446-hopter")
        matches = [candidate for candidate in sites if candidate.cls == "S2"
                   and candidate.func == site]
        if len(matches) != 1:
            raise ValueError(f"{site}: expected exactly one scanner S2 site")
        pc = trigger(matches[0].cls, matches[0].addr).pc
        entry = unwind_entry(symbols, image) & ~1
        mail = symbols["PPE_B2C_REDIRECT"]
        inject = (
            f"mww {mail:#x} 1; set old_lr [dict get [get_reg {{lr}}] lr]; reg pc {entry:#x}; "
            f"if {{[dict get [get_reg {{pc}}] pc] != {entry:#x} || "
            '[dict get [get_reg {lr}] lr] != $old_lr} {error "invalid S2 redirect"}; '
            f'echo "PPE REDIRECT {entry:#x} LR $old_lr"; '
        )
    else:
        mail = symbols["PPE_B2C_REQUEST"]
        inject = f"mww {mail:#x} {request}; "
    return (
        f"reset halt; bp {pc:#x} 2 hw; resume; wait_halt 4000; "
        f"if {{[dict get [get_reg {{pc}}] pc] != {pc:#x}}} {{error \"wrong checkpoint PC\"}}; "
        f'echo "PPE SNAPSHOT {pc:#x} [read_memory {trace:#x} 32 4]"; '
        f"{inject}rbp {pc:#x}; resume; shutdown"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="/dev/ttyACM0")
    args = parser.parse_args()
    directory = PROJECT / "build/f446"
    cases: list[tuple[str, str, str | None, bool]] = [
        (mode, scenario, None, False)
        for mode in ("B0", "B1r", "B1c", "B2c")
        for scenario in ("baseline", "panic")
    ]
    cases.extend([
        ("B2c", "baseline", "ppe_before_dirty", False),
        ("B2c", "baseline", "ppe_before_commit", False),
        ("B2c", "baseline", "ppe_before_dirty", True),
        ("B2c", "baseline", "ppe_before_commit", True),
    ])
    for mode, scenario, _, _ in cases:
        image = directory / f"{mode}-{scenario}.elf"
        if not image.is_file():
            parser.error(f"{image} missing. Run make f446-elfs.")

    evidence = Path(tempfile.mkdtemp(prefix="run-", dir=directory))
    print(f"Evidence directory: {evidence}", flush=True)
    fd = os.open(args.port, os.O_RDWR | os.O_NOCTTY)
    previous = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        attrs = termios.tcgetattr(fd)
        attrs[4] = attrs[5] = termios.B115200
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        for mode, scenario, site, redirect in cases:
            image = directory / f"{mode}-{scenario}.elf"
            label = f"{mode}-{site}" if site else image.stem
            if redirect:
                label += "-s2"
            termios.tcflush(fd, termios.TCIFLUSH)
            intrinsic_panic = scenario == "panic"
            inject = intrinsic_panic or site is not None
            starts = 1 + int(inject and mode != "B0")
            completions = int(not inject or mode != "B0")
            shared = 1 if mode == "B2c" else starts
            boot = f"PPE F446 BOOT {mode} inject={str(intrinsic_panic).lower()}"
            result = (
                f"PPE F446 RESULT pass=true starts={starts} injections={int(inject and not redirect)} "
                f"drops={starts} shared={shared} completions={completions}"
            )
            expected = [boot, result]
            last_prefix = b"PPE F446 RESULT "
            if mode == "B2c":
                detections = int(inject and site != "ppe_before_dirty")
                expected.append(f"PPE F446 DIRTY detections={detections} pending=false")
                last_prefix = b"PPE F446 DIRTY "
            command = f"program build/f446/{image.name} verify"
            request = 1 if site == "ppe_before_dirty" else 2
            if site is None:
                command += " reset exit"
            else:
                command += "; " + checkpoint(image, site, request, redirect)
            log = evidence / f"{label}.openocd.log"
            with log.open("wb") as output:
                output.write(f"ELF SHA-256 {hashlib.sha256(image.read_bytes()).hexdigest()}\n".encode())
                output.flush()
                subprocess.run(
                    ["bash", "toolchain/openocd.sh", "-f", "interface/stlink.cfg",
                     "-f", "target/stm32f4x.cfg", "-c", "gdb_port disabled",
                     "-c", "tcl_port disabled", "-c", "telnet_port disabled",
                     "-c", command],
                    cwd=PROJECT, stdout=output, stderr=subprocess.STDOUT, check=True, timeout=30,
                )
            debug = log.read_text()
            if "** Verified OK **" not in debug:
                raise SystemExit(f"{label}: OpenOCD did not report successful verification")
            if site:
                match = re.search(r"^PPE SNAPSHOT \S+ (.+)$", debug, re.MULTILINE)
                expected_words = [0, 0, 0, 0] if request == 1 else [1, 1, 0, 0]
                if match is None or [int(word, 0) for word in match[1].split()] != expected_words:
                    raise SystemExit(f"{label}: expected SWD snapshot {expected_words}, see {log}")
            data = capture(fd, last_prefix)
            (evidence / f"{label}.uart.log").write_bytes(data)
            observed = [line for line in data.decode(errors="replace").splitlines()
                        if line.startswith("PPE F446 ")]
            if observed != expected:
                raise SystemExit(f"{label}: expected {expected!r}, observed {observed!r}")
            print(f"{label}: " + " | ".join(observed[1:]), flush=True)
    finally:
        try:
            termios.tcsetattr(fd, termios.TCSANOW, previous)
        finally:
            os.close(fd)


if __name__ == "__main__":
    main()
