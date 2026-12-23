"""Event-based metrics for model endpoints in simulation seconds."""

from dataclasses import dataclass, field
from math import fsum
from statistics import mean, median, quantiles, stdev


@dataclass
class MachineLedger:
    lifecycle: str = "OFFLINE"
    state_started: float = 0
    productive_since: float | None = None
    productive: float = 0
    durations: dict = field(default_factory=dict)
    failures: list = field(default_factory=list)
    maintenance: list = field(default_factory=list)
    cycles: int = 0
    replacements: int = 0

    def set_lifecycle(self, state: str, time: float):
        self.durations[self.lifecycle] = self.durations.get(self.lifecycle, 0) + time - self.state_started
        self.state_started, self.lifecycle = time, state

    def close_cutting(self, time: float):
        if self.productive_since is not None:
            self.productive += time - self.productive_since
            self.productive_since = None

    def consume(self, event: dict):
        time, kind, data = event["simulation_time"], event["kind"], event["data"]
        failure = self.failures[-1] if self.failures else None
        maintenance = self.maintenance[-1] if self.maintenance else None
        if kind == "LIFECYCLE":
            self.set_lifecycle(data["details"], time)
            if failure and self.lifecycle == "RUNNING" and failure["running_at"] is None:
                failure["running_at"] = time
        elif kind == "PRODUCTIVE_START":
            self.productive_since = time
        elif kind == "PRODUCTIVE_END":
            self.close_cutting(time)
        elif kind == "FAILURE":
            if failure and failure["first_cycle_at"] is None:
                failure["censored_at"] = time
            self.failures.append({
                "at": time, "causes": sorted(set(data["conditions"])), "maintenance_started_at": None,
                "maintenance_completed_at": None, "running_at": None, "first_cycle_at": None,
                "censored_at": None,
            })
        elif kind == "FAILURE_CONDITION" and failure:
            failure["causes"] = sorted(set(failure["causes"]) | set(data["conditions"]))
        elif kind == "PROCESS_COMPLETED":
            self.cycles += 1
            # A cycle at the failure boundary can precede failure detection.
            if failure and failure["running_at"] is not None and failure["first_cycle_at"] is None:
                failure["first_cycle_at"] = time
        elif kind == "MAINTENANCE_STARTED":
            self.maintenance.append({
                "kind": data["details"], "at": time, "planned_seconds": data.get("planned_duration_seconds"),
                "completed_at": None,
            })
            if failure and failure["maintenance_started_at"] is None:
                failure["maintenance_started_at"] = time
        elif kind == "MAINTENANCE_COMPLETED" and maintenance:
            maintenance["completed_at"] = time
            if failure and failure["maintenance_completed_at"] is None:
                failure["maintenance_completed_at"] = time
        elif kind == "TOOL_REPLACED":
            self.replacements += 1

    def summarize(self, end: float, terminal: str):
        self.set_lifecycle(self.lifecycle, end)
        self.close_cutting(end)
        planned = self.durations.get("MAINTENANCE", 0)
        unplanned = self.durations.get("FAILED", 0)
        downtime = planned + unplanned
        observed_demand = self.productive + downtime
        causes = {}
        for episode in self.failures:
            for cause in episode["causes"]:
                causes[cause] = causes.get(cause, 0) + 1
            cycle = episode["first_cycle_at"]
            episode["seconds_to_first_cycle"] = None if cycle is None else cycle - episode["at"]
            if cycle is None and episode["censored_at"] is None:
                episode["censored_at"] = end
        for episode in self.maintenance:
            completed = episode["completed_at"]
            episode["actual_seconds"] = (end if completed is None else completed) - episode["at"]
            episode["status"] = ("completed" if completed is not None else
                                 "unresolved" if terminal == "completed" else "interrupted")
        failure_times = [episode["at"] for episode in self.failures]
        first = failure_times[0] if failure_times else None
        return {
            "failure_count": len(failure_times), "causes": causes, "first_failure_seconds": first,
            "failure_observation": {"seconds": end if first is None else first, "event_observed": first is not None},
            "between_failures_seconds": [b - a for a, b in zip(failure_times, failure_times[1:])],
            "failures": self.failures,
            "planned_downtime_seconds": planned, "unplanned_downtime_seconds": unplanned,
            "downtime_seconds": downtime, "productive_seconds": self.productive,
            "other_seconds": max(0, end - observed_demand),
            "offline_seconds": self.durations.get("OFFLINE", 0),
            "stopping_seconds": self.durations.get("STOPPING", 0),
            "availability": self.productive / observed_demand if observed_demand else None,
            "completed_cycles": self.cycles, "cycles_per_hour": self.cycles * 3600 / end if end else None,
            "maintenance_count": len(self.maintenance), "maintenance": self.maintenance,
            "tool_replacements": self.replacements,
        }


def summarize_trial(machine_ids, events, end: float, terminal: str) -> dict:
    events = list(events)
    ledgers = {machine_id: MachineLedger() for machine_id in machine_ids}
    for event in events:
        if event["machine_id"] in ledgers:
            ledgers[event["machine_id"]].consume(event)
    machines = {name: ledger.summarize(end, terminal) for name, ledger in ledgers.items()}
    failure_times = [row["first_failure_seconds"] for row in machines.values() if row["first_failure_seconds"] is not None]
    failures = sum(row["failure_count"] for row in machines.values())
    cycles = sum(row["completed_cycles"] for row in machines.values())
    productive = fsum(row["productive_seconds"] for row in machines.values())
    downtime = fsum(row["downtime_seconds"] for row in machines.values())
    causes: dict[str, int] = {}
    for row in machines.values():
        for cause, count in row["causes"].items():
            causes[cause] = causes.get(cause, 0) + count
    first_failure = min(failure_times, default=None)
    eligible_before_failure = [row["simulation_time"] for row in events if row["kind"] == "ELIGIBLE_SAMPLE"
                               and (first_failure is None or row["simulation_time"] < first_failure)]
    return {
        "elapsed_seconds": end,
        "first_eligible_sample_seconds": min(eligible_before_failure, default=None),
        "eligible_samples_before_first_failure": len(eligible_before_failure),
        "failure_count": failures, "causes": causes,
        "first_failure": {"seconds": min(failure_times, default=end), "event_observed": bool(failure_times)},
        "failure_free_completion": failures == 0 if terminal == "completed" else None,
        "productive_seconds": productive, "downtime_seconds": downtime,
        "planned_downtime_seconds": fsum(row["planned_downtime_seconds"] for row in machines.values()),
        "unplanned_downtime_seconds": fsum(row["unplanned_downtime_seconds"] for row in machines.values()),
        "availability": productive / (productive + downtime) if productive + downtime else None,
        "completed_cycles": cycles, "cycles_per_hour": cycles * 3600 / end if end else None,
        "maintenance_count": sum(row["maintenance_count"] for row in machines.values()),
        "tool_replacements": sum(row["tool_replacements"] for row in machines.values()),
        "machines": machines, "interventions_enabled": False, "intervention_effectiveness": None,
        "interventions": {"records": [], "proposal_count": None, "outcomes": None,
                          "warning_lead_seconds": None, "intervention_lead_seconds": None,
                          "subsequent_recovery_seconds": None},
        "estimated_cost": None,
    }


def distribution(values):
    values = list(values)
    if not values:
        return None
    quartiles = quantiles(values, n=4, method="inclusive") if len(values) >= 2 else None
    return {
        "n": len(values), "mean": mean(values), "median": median(values),
        "sample_sd": stdev(values) if len(values) >= 2 else None,
        "min": min(values), "max": max(values),
        "q1": quartiles[0] if quartiles else None, "q3": quartiles[2] if quartiles else None,
    }


def summarize_batch(trials, stopping):
    rows = [row["metrics"] for row in trials if row["status"] == "completed" and row["metrics"] is not None]
    durations = [row["first_failure"]["seconds"] for row in rows if row["first_failure"]["event_observed"]]
    eligible = [row for row in rows if row["availability"] is not None]
    return {
        "trial_count": len(trials), "completed": len(rows),
        "cancelled": sum(row["status"] == "cancelled" for row in trials),
        "failed": sum(row["status"] == "failed" for row in trials),
        "censored_first_failure": len(rows) - len(durations),
        "failure_free_completions": sum(row["failure_free_completion"] for row in rows),
        "observed_first_failure_seconds": distribution(durations),
        "failures": distribution(row["failure_count"] for row in rows),
        "completed_cycles": distribution(row["completed_cycles"] for row in rows),
        "downtime_seconds": distribution(row["downtime_seconds"] for row in rows),
        "availability": distribution(row["availability"] for row in eligible),
        "pooling": "through_stopping_endpoint" if stopping == "first_failure" else "fixed_horizon",
        "confidence_interval": None,
    }
