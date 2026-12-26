"""Declared build/runtime profiles; a declaration is not by itself a support claim."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ProfileStatus = Literal[
    "recorded-qemu-validation", "board-smoke-validated", "scanner-only", "planned"
]


@dataclass(frozen=True)
class TargetProfile:
    """Hardware/compiler/runtime contract used to choose PPE's architecture adapters."""

    profile_id: str
    architecture: str
    target_triple: str
    object_format: str
    runtime: str
    runtime_adapter: str
    board: str
    scanner: str
    injector: str
    trace_backend: str
    clock_domain: str
    status: ProfileStatus
    validation_evidence: str | None


_PROFILES: dict[str, TargetProfile] = {
    "qemu-armv7em-hopter-f10": TargetProfile(
        profile_id="qemu-armv7em-hopter-f10",
        architecture="armv7em-thumb2",
        target_triple="thumbv7em-none-eabihf",
        object_format="ELF32 little-endian ARM",
        runtime="Hopter v0.3.1, forced segmented-stack unwind",
        runtime_adapter="hopter-v031",
        board="QEMU netduinoplus2",
        scanner="armv7em-hopter-v1",
        injector="qemu-gdb-rsp-v1",
        trace_backend="qemu-tcg-memtrace-v1",
        clock_domain="QEMU retired-instruction count",
        status="recorded-qemu-validation",
        validation_evidence="docs/portability_foundation_report.md and results/E1/manifest.json",
    ),
    "rv32i-panic-fixture": TargetProfile(
        profile_id="rv32i-panic-fixture",
        architecture="rv32i",
        target_triple="riscv64-linux-gnu binutils (RV32I / ILP32)",
        object_format="ELF32 little-endian RISC-V",
        runtime="Explicit panic sink ending in a trap. No unwind.",
        runtime_adapter="panic-fixture",
        board="Offline fixture",
        scanner="rv32i-fixture-v1",
        injector="not-implemented",
        trace_backend="not-implemented",
        clock_domain="none",
        status="scanner-only",
        validation_evidence="validation/test_portability_elf.py",
    ),
    "stm32f412-hopter": TargetProfile(
        profile_id="stm32f412-hopter",
        architecture="armv7em-thumb2",
        target_triple="thumbv7em-none-eabihf",
        object_format="ELF32 little-endian ARM",
        runtime="Hopter v0.3.1, board port not present",
        runtime_adapter="hopter-v031",
        board="STM32F412 (planned)",
        scanner="armv7em-hopter-v1",
        injector="not-implemented",
        trace_backend="not-implemented",
        clock_domain="board cycle counter (not validated)",
        status="planned",
        validation_evidence=None,
    ),
    "stm32f446-hopter": TargetProfile(
        profile_id="stm32f446-hopter",
        architecture="armv7em-thumb2",
        target_triple="thumbv7em-none-eabihf",
        object_format="ELF32 little-endian ARM",
        runtime="Hopter v0.3.1, F446 smoke firmware",
        runtime_adapter="hopter-v031",
        board="NUCLEO-F446RE / STM32F446RET6",
        scanner="armv7em-hopter-v1",
        injector="swd-named-checkpoints",
        trace_backend="swd-snapshots-and-uart",
        clock_domain="SysTick (no campaign timing evidence)",
        status="board-smoke-validated",
        validation_evidence="docs/portability_foundation_report.md#stm32f446re-hardware-validation",
    ),
}


def get_profile(profile_id: str) -> TargetProfile:
    """Return one declared profile; reject typos and undeclared target combinations."""
    try:
        return _PROFILES[profile_id]
    except KeyError as exc:
        choices = ", ".join(sorted(_PROFILES))
        raise ValueError(
            f"unknown PPE profile {profile_id!r}; declared profiles: {choices}"
        ) from exc


def list_profiles() -> tuple[TargetProfile, ...]:
    """Return profiles in deterministic ID order."""
    return tuple(_PROFILES[key] for key in sorted(_PROFILES))
