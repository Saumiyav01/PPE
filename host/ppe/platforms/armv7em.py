"""Cortex-M/Thumb-2 target primitives isolated from scanner and injection policy."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_MCLASS, CS_MODE_THUMB, Cs
from elftools.elf.elffile import ELFFile

SVC_STACK = 255
PROLOGUE_TRAILER_BYTES = 4
THUMB_BL_BYTES = 4
THUMB_BGE_N_BYTES = 2
PROLOGUE_RESUME_DELTA = 8
SEMIHOST_EXIT_PATTERN = bytes((0xAB, 0xBE, 0xFE, 0xE7))


@dataclass(frozen=True)
class Thumb2Trigger:
    """Registers/PC values required by the current Hopter Thumb-2 injection recipe."""

    pc: int
    return_address: int | None
    resume_address: int | None


def disassembler() -> Cs:
    """Create a Thumb-2 decoder for Cortex-M code."""
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
    decoder.detail = True
    return decoder


def require_arm_elf(elf_path: Path) -> None:
    """Fail closed unless the input is the ELF/ARM format this adapter understands."""
    with elf_path.open("rb") as stream:
        elf = ELFFile(stream)
        is_supported = (
            elf.elfclass == 32
            and elf.little_endian is True
            and elf.header["e_machine"] == "EM_ARM"
        )
        if not is_supported:
            raise ValueError(
                f"{elf_path}: armv7em-thumb2 adapter requires a 32-bit little-endian ARM ELF"
            )


def trigger(cls: str, address: int) -> Thumb2Trigger:
    """Compute the current Hopter injection stop/return/resume values for a panic site."""
    if cls == "S2":
        pc = address - THUMB_BGE_N_BYTES
        return Thumb2Trigger(pc, None, pc + PROLOGUE_RESUME_DELTA)
    return Thumb2Trigger(address, (address + THUMB_BL_BYTES) | 1, None)
