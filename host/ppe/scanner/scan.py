"""Static panic-site scanner (Phase P2): ELF -> Site records.

Sites: `svc #255` (S2, FACT-P01) and `bl`/`blx` immediates whose target is a libcore
panic helper (FACT-SINKS). Only `$t` ranges are decoded (FACT-MAPSYM).
Not covered: tail calls (`b.w`) into helpers and indirect `blx rN` calls.
"""
from __future__ import annotations

import hashlib
import json
import re
from bisect import bisect_right
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from capstone import CS_OP_IMM
from elftools.elf.elffile import ELFFile
from elftools.elf.sections import SymbolTableSection

from ppe.platforms.armv7em import disassembler, require_arm_elf
from ppe.platforms.hopter import get_runtime
from ppe.platforms.profiles import get_profile
from ppe.platforms.rv32i import scan_fixture
from ppe.schemas.models import Site, SiteClass

_HASH = re.compile(r"17h[0-9a-f]{16}E$")

def _segments(mangled: str) -> list[str]:
    """Split a legacy `_ZN<len><seg>...17h<hash>E` name; other names are one segment."""
    if not mangled.startswith("_ZN"):
        return [mangled]
    body = _HASH.sub("", mangled[3:])
    segs: list[str] = []
    i = 0
    while i < len(body):
        j = i
        while body[j].isdigit():
            j += 1
        n = int(body[i:j])
        segs.append(body[j : j + n])
        i = j + n
    if i != len(body):
        raise ValueError(f"cannot parse mangled name {mangled!r}")
    return segs


# public names for ppe.scanner.sinks / inventory (same demangling and drop-context rules)
segments = _segments
in_drop_context = get_runtime("hopter-v031").is_drop_context


def scan_elf(
    elf_path: Path,
    tool_version: str,
    profile_id: str = "qemu-armv7em-hopter-f10",
) -> list[Site]:
    """Scan an ELF using an explicitly selected target profile.

    This initial adapter intentionally supports only ELF32 little-endian ARM Thumb-2
    and the Hopter panic conventions. Other targets fail closed instead of being decoded
    as Cortex-M by accident.
    """
    profile = get_profile(profile_id)
    if profile.scanner == "rv32i-fixture-v1":
        return scan_fixture(elf_path, tool_version)
    if profile.scanner != "armv7em-hopter-v1":
        raise ValueError(f"profile {profile_id!r} has no implemented panic-site scanner")
    semantics = get_runtime(profile.runtime_adapter)
    require_arm_elf(elf_path)
    data = elf_path.read_bytes()
    build_id = hashlib.sha256(data).hexdigest()
    with elf_path.open("rb") as f:
        elf = ELFFile(f)
        text = elf.get_section_by_name(".text")
        symtab = elf.get_section_by_name(".symtab")
        if text is None or not isinstance(symtab, SymbolTableSection):
            raise ValueError(f"{elf_path}: missing .text or .symtab")
        text_addr: int = text["sh_addr"]
        code: bytes = text.data()
        funcs: list[tuple[int, str]] = []  # (addr, mangled), sorted
        modes: list[tuple[int, str]] = []  # (addr, "t"|"d"), sorted
        for sym in symtab.iter_symbols():
            name: str = sym.name
            if name.startswith(("$t", "$d")):
                modes.append((sym["st_value"], name[1]))
            elif sym["st_info"]["type"] == "STT_FUNC":
                funcs.append((sym["st_value"] & ~1, name))
    funcs.sort()
    modes.sort()
    if not funcs or not modes:
        raise ValueError(f"{elf_path}: no FUNC or mapping symbols (FACT-MAPSYM)")

    sink_names: dict[int, set[SiteClass]] = {}
    sink_alias: dict[int, list[str]] = {}
    for addr, name in funcs:
        cls = semantics.sink_class("::".join(_segments(name)))
        if cls is not None:
            sink_names.setdefault(addr, set()).add(cls)
            sink_alias.setdefault(addr, []).append("::".join(_segments(name)))

    func_addrs = [a for a, _ in funcs]
    md = disassembler()
    sites: list[Site] = []

    def add(cls: SiteClass, addr: int, target: str) -> None:
        caller = funcs[bisect_right(func_addrs, addr) - 1][1]
        segs = _segments(caller)
        in_drop = semantics.is_drop_context(segs)
        cls = semantics.effective_class(cls, in_drop)
        sites.append(
            Site(
                build_id=build_id, tool_version=tool_version, site_id=f"{cls}:0x{addr:08x}",
                cls=cls, addr=addr, panic_target=target, func="::".join(segs), src=None,
                in_drop=in_drop, region="unassigned",
            )
        )

    end = text_addr + len(code)
    for idx, (start, kind) in enumerate(modes):
        if kind != "t" or start >= end or start < text_addr:
            continue
        stop = min(modes[idx + 1][0] if idx + 1 < len(modes) else end, end)
        pc = start
        while pc < stop:
            off = pc - text_addr
            insns = list(md.disasm(code[off : off + 4], pc, count=1))
            if not insns:
                pc += 2
                continue
            insn = insns[0]
            ops = insn.operands
            if (insn.mnemonic == "svc" and ops[0].type == CS_OP_IMM
                    and ops[0].imm == semantics.stack_failure_svc):
                add("S2", pc, "svc#255")
                pc += insn.size + semantics.prologue_trailer_bytes
                continue
            if insn.mnemonic in ("bl", "blx") and ops[0].type == CS_OP_IMM:
                target = ops[0].imm & ~1
                if target in sink_names:
                    # FACT-SINKS: folded helpers can span classes; tie-break = lowest label,
                    # every alias stays in panic_target (ADR-002).
                    add(min(sink_names[target]), pc, "|".join(sorted(sink_alias[target])))
            pc += insn.size
    sites.sort(key=lambda s: s.addr)
    return sites


def write_catalog(sites: list[Site], out_dir: Path) -> None:
    """Deterministic PC-sorted sites.jsonl and sites.parquet."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = [s.model_dump() for s in sorted(sites, key=lambda s: s.addr)]
    (out_dir / "sites.jsonl").write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)
    )
    pq.write_table(pa.Table.from_pylist(rows), out_dir / "sites.parquet", compression="none")
