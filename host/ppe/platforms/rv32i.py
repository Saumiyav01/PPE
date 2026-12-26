"""Static adapter for the RV32I panic fixture with direct JAL calls."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from elftools.elf.elffile import ELFFile
from elftools.elf.sections import SymbolTableSection

from ppe.schemas.models import Site

SINK = "ppe_panic_abort"


def scan_fixture(path: Path, tool_version: str) -> list[Site]:
    data = path.read_bytes()
    elf = ELFFile(BytesIO(data))
    if (elf.elfclass != 32 or not elf.little_endian or elf["e_machine"] != "EM_RISCV"
            or elf["e_flags"] != 0 or elf["e_type"] != "ET_EXEC"):
        raise ValueError(f"{path}: expected linked RV32I ELF with base ABI and no RVC")
    text = elf.get_section_by_name(".text")
    symbols = elf.get_section_by_name(".symtab")
    if text is None or not isinstance(symbols, SymbolTableSection):
        raise ValueError(f"{path}: expected .text and .symtab")
    code = text.data()
    base = int(text["sh_addr"])
    text_index = elf.get_section_index(".text")
    functions = [s for s in symbols.iter_symbols()
                 if s["st_shndx"] == text_index and s["st_info"]["type"] == "STT_FUNC"]
    sinks = [int(s["st_value"]) for s in functions if s.name == SINK]
    if len(sinks) != 1:
        raise ValueError(f"{path}: expected exactly one {SINK} function")
    build_id = sha256(data).hexdigest()
    sites: dict[int, Site] = {}
    for function in sorted(functions, key=lambda s: s.name):
        start = int(function["st_value"])
        size = int(function["st_size"])
        if start % 4 or size % 4 or start < base or start + size > base + len(code):
            raise ValueError(f"{path}: invalid RV32I function range for {function.name}")
        for pc in range(start, start + size, 4):
            word = int.from_bytes(code[pc - base:pc - base + 4], "little")
            if word & 0xFFF != 0x0EF:  # JAL with destination x1 (return address)
                continue
            imm = (((word >> 31) & 1) << 20 | ((word >> 12) & 0xFF) << 12
                   | ((word >> 20) & 1) << 11 | ((word >> 21) & 0x3FF) << 1)
            offset = (imm ^ (1 << 20)) - (1 << 20)
            if pc + offset == sinks[0] and pc not in sites:
                sites[pc] = Site(build_id=build_id, tool_version=tool_version, cls="S1",
                                 site_id=f"S1:0x{pc:08x}", addr=pc, panic_target=SINK,
                                 func=function.name, src=None, in_drop=False, region="unassigned")
    return [sites[pc] for pc in sorted(sites)]
