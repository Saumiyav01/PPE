"""Exercise the scanner boundary with linked firmware artifacts."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from ppe.platforms.campaign import campaign_backend
from ppe.scanner.cfg import load_binary
from ppe.scanner.scan import scan_elf

ROOT = Path(__file__).resolve().parents[1]


def test_rv32i_fixture_and_arm_rejection(tmp_path: Path) -> None:
    sysroot = ROOT / ".tools/sysroot/usr"
    env = os.environ.copy()
    if (sysroot / "bin/riscv64-linux-gnu-as").is_file():
        env["LD_LIBRARY_PATH"] = str(sysroot / "lib/x86_64-linux-gnu")
        bin_dir = sysroot / "bin"
    elif executable := shutil.which("riscv64-linux-gnu-as"):
        bin_dir = Path(executable).parent
    else:
        pytest.skip("requires GNU RISC-V binutils")
    obj, elf = tmp_path / "fixture.o", tmp_path / "fixture.elf"
    subprocess.run([str(bin_dir / "riscv64-linux-gnu-as"), "-march=rv32i", "-mabi=ilp32",
                    "-o", str(obj), str(ROOT / "validation/fixtures/rv32i-panic.S")],
                   env=env, check=True)
    subprocess.run([str(bin_dir / "riscv64-linux-gnu-ld"), "-m", "elf32lriscv", "--no-relax",
                    "-o", str(elf), str(obj)], env=env, check=True)
    sites = scan_elf(elf, "fixture", "rv32i-panic-fixture")
    assert [(s.func, s.cls, s.panic_target) for s in sites] == [
        ("_start", "S1", "ppe_panic_abort")
    ]
    with pytest.raises(ValueError, match="little-endian ARM ELF"):
        scan_elf(elf, "fixture")
    with pytest.raises(ValueError, match="little-endian ARM ELF"):
        load_binary(elf)
    with pytest.raises(ValueError, match="no implemented campaign backend"):
        campaign_backend("rv32i-panic-fixture")
