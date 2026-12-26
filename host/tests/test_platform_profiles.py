from __future__ import annotations

import pytest

from ppe.platforms.campaign import campaign_backend
from ppe.platforms.profiles import get_profile, list_profiles


def test_profiles_are_unique_and_sorted() -> None:
    profiles = list_profiles()
    ids = [profile.profile_id for profile in profiles]
    assert ids == sorted(ids)
    assert len(ids) == len(set(ids))


def test_qemu_and_planned_profiles_report_their_own_status() -> None:
    qemu = get_profile("qemu-armv7em-hopter-f10")
    assert qemu.status == "recorded-qemu-validation"
    assert qemu.validation_evidence is not None
    assert get_profile("stm32f412-hopter").status == "planned"


def test_f446_smoke_does_not_enable_qemu_campaign() -> None:
    f446 = get_profile("stm32f446-hopter")
    assert f446.status == "board-smoke-validated"
    assert f446.injector == "swd-named-checkpoints"
    assert f446.trace_backend == "swd-snapshots-and-uart"
    with pytest.raises(ValueError, match="no implemented campaign backend"):
        campaign_backend(f446.profile_id)


def test_undeclared_profile_fails_closed() -> None:
    with pytest.raises(ValueError, match="unknown PPE profile"):
        get_profile("nxp-some-board")
