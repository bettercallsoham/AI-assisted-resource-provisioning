"""Clean the real Bitbrains fastStorage trace without generating measurements.

The source header says milliseconds, but source values are Unix seconds. The
common trace origin anchors 300-second bins; nearest-bin assignment handles
small clock drift and extra records. Measurements within a bin are averaged,
while provisioned capacities and core count use the maximum observed value.
Missing bins remain absent. No clipping, interpolation, or synthetic values.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import datetime, timezone
from pathlib import Path


TRACE_ORIGIN_SECONDS = 1376314846
INTERVAL_SECONDS = 300
SOURCE_COLUMNS = (
    "Timestamp [ms]",
    "CPU cores",
    "CPU capacity provisioned [MHZ]",
    "CPU usage [MHZ]",
    "CPU usage [%]",
    "Memory capacity provisioned [KB]",
    "Memory usage [KB]",
    "Disk read throughput [KB/s]",
    "Disk write throughput [KB/s]",
    "Network received throughput [KB/s]",
    "Network transmitted throughput [KB/s]",
)
OUTPUT_COLUMNS = (
    "cpu_cores",
    "cpu_capacity_provisioned_mhz",
    "cpu_usage_mhz",
    "cpu_usage_percent",
    "memory_capacity_provisioned_kb",
    "memory_usage_kb",
    "disk_read_kb_per_s",
    "disk_write_kb_per_s",
    "network_received_kb_per_s",
    "network_transmitted_kb_per_s",
)
CAPACITY_INDICES = (0, 1, 4)
OUTPUT_HEADER = ("vm_id", "timestamp_seconds", "timestamp_utc", "source_rows", *OUTPUT_COLUMNS)


def utc_string(seconds: int) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat().replace("+00:00", "Z")


def nearest_bin(timestamp_seconds: int) -> int:
    # Positive offsets occur in this trace. Integer half-up avoids Python's
    # banker rounding and makes the 150-second tie deterministic.
    return (timestamp_seconds - TRACE_ORIGIN_SECONDS + INTERVAL_SECONDS // 2) // INTERVAL_SECONDS


def process_vm(source: Path, destination: Path) -> dict:
    vm_id = int(source.stem)
    bins: dict[int, list] = {}
    rows = 0
    previous_timestamp: int | None = None
    first_timestamp: int | None = None
    last_timestamp: int | None = None
    duplicate_timestamps = 0
    non_300_intervals = 0
    max_alignment_error_seconds = 0
    with source.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, delimiter=";")
        header = tuple(cell.strip() for cell in next(reader))
        if header != SOURCE_COLUMNS:
            raise ValueError(f"{source}: unexpected header {header!r}")
        for line, raw in enumerate(reader, start=2):
            if len(raw) != len(SOURCE_COLUMNS):
                raise ValueError(f"{source}:{line}: expected 11 fields, found {len(raw)}")
            try:
                timestamp = int(raw[0].strip())
                values = [float(cell.strip()) for cell in raw[1:]]
            except ValueError as error:
                raise ValueError(f"{source}:{line}: invalid number") from error
            if any(not math.isfinite(value) or value < 0 for value in values):
                raise ValueError(f"{source}:{line}: negative or nonfinite measurement")
            if previous_timestamp is not None:
                delta = timestamp - previous_timestamp
                if delta < 0:
                    raise ValueError(f"{source}:{line}: timestamps out of order")
                duplicate_timestamps += delta == 0
                non_300_intervals += delta != INTERVAL_SECONDS
            previous_timestamp = timestamp
            if first_timestamp is None:
                first_timestamp = timestamp
            last_timestamp = timestamp
            index = nearest_bin(timestamp)
            aligned = TRACE_ORIGIN_SECONDS + index * INTERVAL_SECONDS
            max_alignment_error_seconds = max(max_alignment_error_seconds, abs(timestamp - aligned))
            entry = bins.get(index)
            if entry is None:
                # [source row count, sum/max values]
                bins[index] = [1, values]
            else:
                entry[0] += 1
                for metric_index, value in enumerate(values):
                    if metric_index in CAPACITY_INDICES:
                        entry[1][metric_index] = max(entry[1][metric_index], value)
                    else:
                        entry[1][metric_index] += value
            rows += 1
    if not bins:
        raise ValueError(f"{source}: no data rows")
    with destination.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(OUTPUT_HEADER)
        for index in sorted(bins):
            count, aggregates = bins[index]
            values = [
                aggregates[i] if i in CAPACITY_INDICES else aggregates[i] / count
                for i in range(len(OUTPUT_COLUMNS))
            ]
            timestamp = TRACE_ORIGIN_SECONDS + index * INTERVAL_SECONDS
            writer.writerow((vm_id, timestamp, utc_string(timestamp), count, *values))
    first_bin, last_bin = min(bins), max(bins)
    return {
        "vm_id": vm_id,
        "source_file": source.name,
        "processed_file": destination.name,
        "raw_rows": rows,
        "processed_rows": len(bins),
        "collapsed_rows": rows - len(bins),
        "merged_bins": sum(entry[0] > 1 for entry in bins.values()),
        "duplicate_raw_timestamps": duplicate_timestamps,
        "non_300_second_raw_intervals": non_300_intervals,
        "missing_bins_between_first_and_last": last_bin - first_bin + 1 - len(bins),
        "max_alignment_error_seconds": max_alignment_error_seconds,
        "first_raw_timestamp_seconds": first_timestamp,
        "last_raw_timestamp_seconds": last_timestamp,
        "first_processed_timestamp_seconds": TRACE_ORIGIN_SECONDS + first_bin * INTERVAL_SECONDS,
        "last_processed_timestamp_seconds": TRACE_ORIGIN_SECONDS + last_bin * INTERVAL_SECONDS,
    }


def run(source_dir: Path, output_dir: Path) -> dict:
    sources = sorted(source_dir.glob("*.csv"), key=lambda path: int(path.stem))
    if [int(path.stem) for path in sources] != list(range(1, 1251)):
        raise ValueError("Expected precisely 1.csv through 1250.csv")
    if output_dir.exists():
        raise FileExistsError(f"Refusing to overwrite existing processed output: {output_dir}")
    output_dir.mkdir(parents=True)
    summaries = []
    for source in sources:
        summaries.append(process_vm(source, output_dir / source.name))
        if len(summaries) % 250 == 0:
            print(f"processed {len(summaries)}/1250 files", flush=True)
    with (output_dir / "per_vm_summary.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=summaries[0].keys())
        writer.writeheader()
        writer.writerows(summaries)
    totals = {key: sum(item[key] for item in summaries) for key in (
        "raw_rows", "processed_rows", "collapsed_rows", "merged_bins",
        "duplicate_raw_timestamps", "non_300_second_raw_intervals",
        "missing_bins_between_first_and_last",
    )}
    manifest = {
        "source": str(source_dir),
        "source_is_real": True,
        "file_count": len(summaries),
        "trace_origin_seconds": TRACE_ORIGIN_SECONDS,
        "interval_seconds": INTERVAL_SECONDS,
        "timestamp_header_correction": "Source says [ms], values are Unix seconds",
        "binning": "nearest 300-second bin anchored to trace origin; ties go to later bin",
        "aggregation": "maximum for cores and provisioned capacities; arithmetic mean for usage and throughput",
        "missing_bin_policy": "do not write or impute missing bins",
        "output_columns": list(OUTPUT_HEADER),
        "units": "CPU MHz and percent; memory KB; disk/network KB/s, per original source header",
        "totals": totals,
        "max_alignment_error_seconds": max(item["max_alignment_error_seconds"] for item in summaries),
        "first_processed_timestamp_utc": utc_string(min(item["first_processed_timestamp_seconds"] for item in summaries)),
        "last_processed_timestamp_utc": utc_string(max(item["last_processed_timestamp_seconds"] for item in summaries)),
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clean and resample all Bitbrains fastStorage VM CSVs")
    parser.add_argument("--source", type=Path, default=Path("fastStorage/2013-8"))
    parser.add_argument("--output", type=Path, default=Path("data/processed"))
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.output), indent=2))
