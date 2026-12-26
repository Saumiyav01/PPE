"""Select the execution and runtime adapters for the F10 campaign."""
from pathlib import Path

from ppe.inject.qemu_replay import RawRun, golden_run, inject, trigger_for
from ppe.oracle.score import score_record
from ppe.platforms.hopter_layout import MUTEX_OWNER_PTR, MUTEX_SYMBOL
from ppe.platforms.profiles import get_profile
from ppe.qemu.memtrace import TraceRecord, symbol_addrs
from ppe.schemas.models import RunRecord

DEFAULT_PROFILE = "qemu-armv7em-hopter-f10"


class HopterF10Runtime:
    def score(self, elf: Path, record: RunRecord, raw: RawRun,
              golden: list[TraceRecord]) -> RunRecord:
        owner = symbol_addrs(elf)[MUTEX_SYMBOL] + MUTEX_OWNER_PTR  # FACT-OFF
        return score_record(record, raw.trace, golden, raw.final, owner)


class QemuF10Backend:
    golden = staticmethod(golden_run)
    inject = staticmethod(inject)
    trigger = staticmethod(trigger_for)
    runtime = HopterF10Runtime()


def campaign_backend(profile_id: str) -> QemuF10Backend:
    profile = get_profile(profile_id)
    if profile.profile_id == DEFAULT_PROFILE:
        return QemuF10Backend()
    raise ValueError(f"profile {profile_id!r} has no implemented campaign backend")
