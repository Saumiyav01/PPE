"""Stable data and extension points shared by target-specific PPE adapters.

These contracts intentionally do not encode register names, clock units, object layouts,
or panic semantics. Implementations attach those details to a named TargetProfile.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, TypeVar

from ppe.schemas.models import Point, Site

TraceOutT_co = TypeVar("TraceOutT_co", covariant=True)
RunOutT_co = TypeVar("RunOutT_co", covariant=True)
OracleRunT_contra = TypeVar("OracleRunT_contra", contravariant=True)
OracleTraceT_contra = TypeVar("OracleTraceT_contra", contravariant=True)
OutcomeOutT_co = TypeVar("OutcomeOutT_co", covariant=True)


@dataclass(frozen=True)
class ClockReading:
    """A counter paired with its declared domain; unlike counters are never silently mixed."""

    value: int
    domain: str


class SiteScanner(Protocol):
    """Discover possible panic points for one declared architecture/runtime profile."""

    profile_id: str

    def scan(self, elf_path: Path, tool_version: str) -> list[Site]:
        """Return deterministic, address-sorted sites or fail on unsupported artifacts."""
        ...


class TraceBackend(Protocol[TraceOutT_co]):
    """Collect a no-fault baseline trace without assuming a specific emulator or probe."""

    backend_id: str

    def golden_trace(self, elf_path: Path, sites: list[Site]) -> TraceOutT_co:
        """Return raw evidence whose clock domain and build identity are explicit."""
        ...


class FaultInjectionBackend(Protocol[RunOutT_co]):
    """Inject one selected site occurrence using a backend-specific mechanism."""

    backend_id: str

    def inject(self, point: Point) -> RunOutT_co:
        """Return raw evidence; backend must not decide the semantic PPE outcome."""
        ...


class OutcomeOracle(Protocol[OracleRunT_contra, OracleTraceT_contra, OutcomeOutT_co]):
    """Interpret normalized evidence, independently of how evidence was collected."""

    runtime_id: str

    def classify(
        self, raw_run: OracleRunT_contra, golden: OracleTraceT_contra
    ) -> OutcomeOutT_co:
        """Return measured predicates and preserve unknown values as unknown."""
        ...
