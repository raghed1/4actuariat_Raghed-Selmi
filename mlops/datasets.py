import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Probe:
    started_ms: int
    finished_ms: int
    status: int

    @property
    def successful(self) -> bool:
        return 200 <= self.status < 300


@dataclass(frozen=True)
class Scenario:
    name: str
    source: str
    probes: list[Probe]
    incident: tuple[int, int] | None = None


def simulate(name: str, seed: int, count: int, degradation: str = "normal") -> Scenario:
    import numpy as np

    rng = np.random.default_rng(seed)
    incident = None if degradation == "normal" else (120, 165)
    probes = []
    for index in range(count):
        duration = rng.lognormal(mean=np.log(80), sigma=0.24)
        status = 200
        # Healthy traffic includes occasional isolated failures and slow requests.
        if rng.random() < 0.008:
            status = 502
        if rng.random() < 0.015:
            duration *= 2.1
        if incident and incident[0] <= index < incident[1]:
            if degradation in ("errors", "mixed") and rng.random() < 0.65:
                status = 503
            if degradation in ("latency", "mixed"):
                duration *= 4
        started_ms = index * 1000
        probes.append(Probe(started_ms, started_ms + int(min(duration, 950)), status))
    return Scenario(name, "synthetic", probes, incident)


def read_recovery(path: Path) -> Scenario:
    probes = []
    columns = ("started_epoch_ms", "finished_epoch_ms", "http_status")
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source)
        if not set(columns).issubset(rows.fieldnames or []):
            raise ValueError("Recovery CSV must contain started_epoch_ms, finished_epoch_ms and http_status")
        for line, row in enumerate(rows, start=2):
            try:
                probe = Probe(*(int(row[column]) for column in columns))
            except (TypeError, ValueError) as error:
                raise ValueError(f"Invalid recovery probe on line {line}") from error
            if probe.started_ms < 0 or probe.finished_ms < probe.started_ms:
                raise ValueError(f"Invalid recovery probe timestamps on line {line}")
            if probe.status != 0 and not 100 <= probe.status <= 599:
                raise ValueError(f"Invalid HTTP status on line {line}")
            if probes and probe.started_ms < probes[-1].finished_ms:
                raise ValueError(f"Recovery probes must be sequential on line {line}")
            probes.append(probe)

    failed = [index for index, probe in enumerate(probes) if not probe.successful]
    if not failed or failed[0] == 0 or failed[-1] == len(probes) - 1:
        raise ValueError("Expected successful probes before and after the recovery outage")
    start, stop = failed[0], failed[-1] + 1
    if len(failed) != stop - start:
        raise ValueError("Expected a single consecutive outage in the recovery CSV")
    return Scenario("pod-recovery", "vm-drill", probes, (start, stop))
