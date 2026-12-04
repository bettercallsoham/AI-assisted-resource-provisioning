"""Disclosed synthetic application metrics, rule-derived VM labels, and hosts.

Bitbrains contains infrastructure telemetry but no application request counts,
latency, required-VM decisions, or physical-host inventory. All values emitted
here are simulated or rule-derived; no output is a measured ground truth.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from datetime import datetime, timezone
from pathlib import Path


SEED = 20261204
REQUEST_CPU_COEFFICIENT = 0.35  # assumed req/s per CPU percentage point
REQUEST_NETWORK_COEFFICIENT = 0.08  # assumed req/s per sqrt(KB/s)
REQUEST_NOISE_FRACTION = 0.10
REQUEST_NOISE_FLOOR = 0.25  # assumed req/s
LATENCY_BASE_MS = 15.0
LATENCY_CPU_COEFFICIENT = 0.5  # assumed ms per CPU percentage point
LATENCY_NETWORK_COEFFICIENT = 0.4  # assumed ms per sqrt(KB/s)
LATENCY_NOISE_FRACTION = 0.025
LATENCY_NOISE_FLOOR_MS = 2.5
ASSUMED_VM_REQUEST_CAPACITY = 100.0  # req/s, synthetic operational assumption
TARGET_UTILIZATION = 0.70
EFFECTIVE_VM_REQUEST_CAPACITY = ASSUMED_VM_REQUEST_CAPACITY * TARGET_UTILIZATION
HOST_COUNT = 128

REQUIRED_PROCESSED_COLUMNS = (
    "vm_id", "timestamp_seconds", "timestamp_utc", "source_rows", "cpu_cores",
    "cpu_capacity_provisioned_mhz", "cpu_usage_mhz", "cpu_usage_percent",
    "memory_capacity_provisioned_kb", "memory_usage_kb", "disk_read_kb_per_s",
    "disk_write_kb_per_s", "network_received_kb_per_s",
    "network_transmitted_kb_per_s",
)
VM_HEADER = (
    "vm_id", "timestamp_seconds", "request_rate_simulated_req_per_s",
    "response_latency_simulated_ms",
)
FLEET_HEADER = (
    "timestamp_seconds", "timestamp_utc", "observed_vm_rows",
    "cpu_usage_mhz_real_sum", "cpu_capacity_provisioned_mhz_real_sum",
    "memory_usage_kb_real_sum", "memory_capacity_provisioned_kb_real_sum",
    "disk_read_kb_per_s_real_sum", "disk_write_kb_per_s_real_sum",
    "network_received_kb_per_s_real_sum", "network_transmitted_kb_per_s_real_sum",
    "request_rate_simulated_req_per_s", "response_latency_simulated_weighted_ms",
    "required_vm_count_rule_derived",
)
HOST_HEADER = (
    "host_id", "host_profile_synthetic", "cpu_cores_capacity_synthetic",
    "cpu_mhz_capacity_synthetic", "memory_kb_capacity_synthetic",
    "storage_gb_capacity_synthetic", "network_kb_per_s_capacity_synthetic",
)


def finite_nonnegative(row: dict[str, str], names: tuple[str, ...], source: Path) -> list[float]:
    try:
        values = [float(row[name]) for name in names]
    except (KeyError, ValueError) as error:
        raise ValueError(f"{source}: invalid processed numeric field") from error
    if any(not math.isfinite(value) or value < 0 for value in values):
        raise ValueError(f"{source}: negative or nonfinite processed value")
    return values


def simulate(cpu_percent: float, network_kb_per_s: float, rng: random.Random) -> tuple[float, float]:
    """Simulated application metrics from real CPU/network plus seeded Gaussian noise.

    request_base = 0.35*CPU[%] + 0.08*sqrt(RX+TX [KB/s]);
    request_noise ~ N(0, (0.10*request_base + 0.25)^2).
    latency_base = 15 + 0.5*CPU[%] + 0.4*sqrt(RX+TX [KB/s]) ms;
    latency_noise ~ N(0, (0.025*latency_base + 2.5)^2).
    If both inputs are zero, request rate and latency are zero. Otherwise
    request rate is floored at zero and latency at one millisecond.
    """
    if cpu_percent == 0 and network_kb_per_s == 0:
        return 0.0, 0.0
    root_network = math.sqrt(network_kb_per_s)
    request_base = REQUEST_CPU_COEFFICIENT * cpu_percent + REQUEST_NETWORK_COEFFICIENT * root_network
    request_rate = max(0.0, request_base + rng.gauss(0.0, REQUEST_NOISE_FRACTION * request_base + REQUEST_NOISE_FLOOR))
    if request_rate == 0:
        return 0.0, 0.0
    latency_base = LATENCY_BASE_MS + LATENCY_CPU_COEFFICIENT * cpu_percent + LATENCY_NETWORK_COEFFICIENT * root_network
    latency = max(1.0, latency_base + rng.gauss(0.0, LATENCY_NOISE_FRACTION * latency_base + LATENCY_NOISE_FLOOR_MS))
    return request_rate, latency


def host_rows() -> list[tuple]:
    """Assumed host inventory; none of these capacities exists in Bitbrains."""
    profiles = (
        ("large", 64, 172800, 1073741824, 16384, 1250000),
        ("medium", 48, 129600, 805306368, 12288, 625000),
        ("small", 32, 86400, 536870912, 8192, 312500),
    )
    return [(f"host-{i:03d}", *profiles[(i - 1) % len(profiles)]) for i in range(1, HOST_COUNT + 1)]


def run(processed_dir: Path, output_dir: Path) -> dict:
    source_manifest = json.loads((processed_dir / "manifest.json").read_text(encoding="utf-8"))
    sources = sorted((path for path in processed_dir.glob("*.csv") if path.stem.isdigit()), key=lambda path: int(path.stem))
    if [int(path.stem) for path in sources] != list(range(1, 1251)) or source_manifest["file_count"] != 1250:
        raise ValueError("Expected processed VM files 1.csv through 1250.csv")
    if output_dir.exists():
        raise FileExistsError(f"Refusing to overwrite existing synthetic output: {output_dir}")
    vm_dir = output_dir / "vm_metrics"
    vm_dir.mkdir(parents=True)
    # One record per fleet timestamp: observed VM rows, real sums (8 fields),
    # simulated request sum, and simulated request-weighted latency sum.
    fleet: dict[int, list[float]] = {}
    vm_rows = 0
    zero_request_rows = 0
    for source in sources:
        vm_id = int(source.stem)
        rng = random.Random(SEED + vm_id)
        with source.open("r", encoding="utf-8", newline="") as stream, (vm_dir / source.name).open("x", encoding="utf-8", newline="") as out:
            reader = csv.DictReader(stream)
            if tuple(reader.fieldnames or ()) != REQUIRED_PROCESSED_COLUMNS:
                raise ValueError(f"{source}: unexpected processed schema")
            writer = csv.writer(out)
            writer.writerow(VM_HEADER)
            for row in reader:
                if int(row["vm_id"]) != vm_id:
                    raise ValueError(f"{source}: VM ID mismatch")
                timestamp = int(row["timestamp_seconds"])
                real = finite_nonnegative(row, (
                    "cpu_usage_mhz", "cpu_capacity_provisioned_mhz",
                    "memory_usage_kb", "memory_capacity_provisioned_kb",
                    "disk_read_kb_per_s", "disk_write_kb_per_s",
                    "network_received_kb_per_s", "network_transmitted_kb_per_s",
                    "cpu_usage_percent",
                ), source)
                rate, latency = simulate(real[8], real[6] + real[7], rng)
                writer.writerow((vm_id, timestamp, rate, latency))
                entry = fleet.setdefault(timestamp, [0.0] * 11)
                entry[0] += 1
                for index in range(8):
                    entry[index + 1] += real[index]
                entry[9] += rate
                entry[10] += rate * latency
                vm_rows += 1
                zero_request_rows += rate == 0
        if vm_id % 250 == 0:
            print(f"augmented {vm_id}/1250 files", flush=True)

    labels = []
    rates = []
    with (output_dir / "fleet_timeseries.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(FLEET_HEADER)
        for timestamp in sorted(fleet):
            entry = fleet[timestamp]
            rate = entry[9]
            latency = entry[10] / rate if rate > 0 else 0.0
            # Rule-derived label from synthetic rate, not measured ground truth.
            required = math.ceil(rate / EFFECTIVE_VM_REQUEST_CAPACITY)
            writer.writerow((timestamp, datetime.fromtimestamp(timestamp, timezone.utc).isoformat().replace("+00:00", "Z"),
                             int(entry[0]), *entry[1:9], rate, latency, required))
            rates.append(rate)
            labels.append(required)

    with (output_dir / "hosts_synthetic.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(HOST_HEADER)
        writer.writerows(host_rows())

    manifest = {
        "all_generated_values_are_simulated_or_rule_derived": True,
        "processed_source": str(processed_dir),
        "random_seed": SEED,
        "vm_rows": vm_rows,
        "vm_files": len(sources),
        "fleet_rows": len(fleet),
        "host_rows": HOST_COUNT,
        "zero_simulated_request_rows": zero_request_rows,
        "request_rate_formula": "max(0, 0.35*real_cpu_usage_percent + 0.08*sqrt(real_network_rx_plus_tx_kb_per_s) + Gaussian(0, 0.10*base + 0.25)) req/s; zero when both inputs zero",
        "latency_formula": "max(1, 15 + 0.5*real_cpu_usage_percent + 0.4*sqrt(real_network_rx_plus_tx_kb_per_s) + Gaussian(0, 0.025*base + 2.5)) ms when simulated rate > 0; else zero",
        "fleet_latency_formula": "sum(simulated_request_rate * simulated_latency) / sum(simulated_request_rate), or zero when fleet rate is zero",
        "vm_count_rule": "ceil(fleet_simulated_request_rate / (100 assumed req/s per VM * 0.70 target utilization))",
        "vm_count_is_measured_ground_truth": False,
        "host_capacity_is_measured": False,
        "host_profiles": "128 assumed hosts, round-robin large/medium/small; columns specify synthetic CPU, memory, storage, and network capacities",
        "min_fleet_request_rate_simulated": min(rates),
        "max_fleet_request_rate_simulated": max(rates),
        "min_required_vm_count_rule_derived": min(labels),
        "max_required_vm_count_rule_derived": max(labels),
        "mean_required_vm_count_rule_derived": sum(labels) / len(labels),
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Simulate Bitbrains application metrics and provisioning labels")
    parser.add_argument("--processed", type=Path, default=Path("data/processed"))
    parser.add_argument("--output", type=Path, default=Path("data/synthetic"))
    args = parser.parse_args()
    print(json.dumps(run(args.processed, args.output), indent=2))
