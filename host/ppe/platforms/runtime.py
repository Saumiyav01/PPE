"""Runtime semantics interface consumed by architecture-specific scanners."""
from __future__ import annotations

from typing import Protocol

from ppe.schemas.models import SiteClass


class PanicSemantics(Protocol):
    """Runtime/compiler conventions that turn machine instructions into panic-site classes."""

    @property
    def runtime_id(self) -> str: ...

    @property
    def stack_failure_svc(self) -> int: ...

    @property
    def prologue_svc_numbers(self) -> tuple[int, ...]: ...

    @property
    def prologue_trailer_bytes(self) -> int: ...

    def sink_class(self, rust_path: str) -> SiteClass | None:
        """Return the semantic panic class for a known compiler/runtime symbol."""
        ...

    def is_drop_context(self, segments: list[str]) -> bool:
        """Identify whether a Rust symbol is in a destructor/drop path."""
        ...

    def effective_class(self, site_class: SiteClass, in_drop: bool) -> SiteClass:
        """Apply runtime-specific reclassification rules such as panic-during-drop."""
        ...
