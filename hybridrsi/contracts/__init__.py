"""Portable experiment boundary. Project implementations receive plain data."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import math
from typing import Any, Protocol

Record = dict[str, Any]


@dataclass(frozen=True)
class ProjectSpec:
    project: str
    adapter: str
    workload: Record
    resources: Record
    gates: Record
    repositories: dict[str, str] = field(default_factory=dict)
    schema_version: int = 1

    def validate(self):
        if self.schema_version != 1 or not self.project or not self.adapter:
            raise ValueError("unsupported or incomplete project")
        if not all(isinstance(x, dict) and x for x in (self.workload, self.resources, self.gates)):
            raise ValueError("workload, resources and gates required")
        json.dumps(asdict(self), allow_nan=False)
        return self


@dataclass(frozen=True)
class VersionSet:
    pins: dict[str, str]
    controller: str
    policy: str
    artifacts: str
    dataset: str
    contract: str
    environment: str
    schema_version: int = 1


@dataclass(frozen=True)
class ExperimentPlan:
    phase: str
    roles: tuple[str, ...]
    entry: str
    minutes: float
    versions: VersionSet

    def validate(self):
        if not self.roles or not self.entry or not self.phase:
            raise ValueError("missing experiment plan")
        if not math.isfinite(self.minutes) or not 0 < self.minutes <= 1440:
            raise ValueError("invalid estimate")
        return self


class ProjectAdapter(Protocol):
    def describe(self) -> ProjectSpec: ...
    def review(self, change: Record) -> Record: ...
    def plan(self, phase: str, versions: VersionSet) -> ExperimentPlan: ...


class ResourceProvider(Protocol):
    def submit(self, request: Record, submission_id: str) -> str: ...
    def lookup(self, submission_id: str) -> Record | None: ...
    def status(self, reservation: str) -> Record: ...
    def cancel(self, reservation: str) -> None: ...
    def attempts(self, reservation: str) -> list[Record]: ...
    def logs(self, reservation: str) -> str: ...


class AgentProvider(Protocol):
    def propose(self, context: Record) -> Record: ...
    def implement(self, proposal: Record, source: str) -> Record: ...


class ExecutionAdapter(Protocol):
    def build_plan(self, change: Record) -> ExperimentPlan: ...
    def run_plan(self, plan: ExperimentPlan) -> Record: ...
    def collect_receipt(self, job: str) -> Record: ...


class EngineAdapter(Protocol):
    def capabilities(self) -> Record: ...
    def prepare(self, candidate: Record) -> Record: ...
    def trial(self, ticket: str) -> Record: ...
    def commit(self, ticket: str) -> Record: ...
    def rollback(self, ticket: str) -> Record: ...
    def describe_active(self) -> Record: ...


class EvidenceVerifier(Protocol):
    def verify(self, raw: Record, manifest: VersionSet) -> Record: ...


class WorkspaceStore(Protocol):
    def snapshot(self) -> Record: ...
    def materialize(self, version: Record) -> Record: ...
    def apply(self, change: Record) -> Record: ...
    def verify(self, version: Record) -> bool: ...
    def archive(self, version: Record) -> str: ...
    def restore(self, name: str) -> Record: ...


class DecisionPolicy(Protocol):
    def screen(self, control: Record, candidate: Record) -> Record: ...
    def promote(self, pairs: list, anchor: Record, noise: float) -> Record: ...
    def finalize(self, pairs: list, anchor: Record) -> Record: ...
    def compare_strategy(self, baseline: Record, trial: Record, metric: str) -> Record: ...
