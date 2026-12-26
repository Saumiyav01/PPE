"""Panic-site semantics for the pinned Hopter/compiler profile."""
from __future__ import annotations

from ppe.platforms.runtime import PanicSemantics
from ppe.schemas.models import SiteClass

_EXACT: dict[str, SiteClass] = {
    "core::panicking::panic": "S1",
    "core::panicking::panic_fmt": "S1",
    "core::panicking::panic_explicit": "S1",
    "core::panicking::panic_nounwind": "S1",
    "core::panicking::panic_nounwind_fmt": "S1",
    "core::panicking::panic_nounwind_nobacktrace": "S1",
    "core::panicking::assert_failed": "S1",
    "core::option::unwrap_failed": "S1",
    "core::result::unwrap_failed": "S1",
    "core::panicking::panic_bounds_check": "S3",
    "core::option::expect_failed": "S4",
}


class HopterPanicSemantics:
    """Pinned Hopter 0.3.1 Rust unwind and stack-prologue classification rules."""

    runtime_id = "hopter-v031"
    stack_failure_svc = 255
    prologue_svc_numbers = (254, 255)
    prologue_trailer_bytes = 4

    def sink_class(self, rust_path: str) -> SiteClass | None:
        """Map Rust panic symbols to PPE classes for the Hopter workload."""
        if rust_path in _EXACT:
            return _EXACT[rust_path]
        if rust_path.startswith("core::panicking::panic_const::panic_const_"):
            return "S3"
        if rust_path.startswith("core::slice::index::slice_") and rust_path.endswith("_fail"):
            return "S3"
        return None

    def is_drop_context(self, segments: list[str]) -> bool:
        """Detect Rust drop glue and explicit Drop::drop implementations."""
        return segments[-1].startswith("drop_in_place") or (
            segments[-1] == "drop" and any("core..ops..drop..Drop" in part for part in segments)
        )

    def effective_class(self, site_class: SiteClass, in_drop: bool) -> SiteClass:
        """Classify a panic reached while running a destructor as S4."""
        return "S4" if site_class != "S2" and in_drop else site_class


_RUNTIMES: dict[str, PanicSemantics] = {
    "hopter-v031": HopterPanicSemantics(),
}


def get_runtime(runtime_id: str) -> PanicSemantics:
    """Resolve an explicitly supported runtime convention implementation."""
    try:
        return _RUNTIMES[runtime_id]
    except KeyError as exc:
        known = ", ".join(sorted(_RUNTIMES))
        raise ValueError(
            f"runtime adapter {runtime_id!r} is not implemented; known: {known}"
        ) from exc
