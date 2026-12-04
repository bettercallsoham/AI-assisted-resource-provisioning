"""Survey-derived normalized Euclidean-slack MDBFD on synthetic VM demands."""
import csv
import json
import math
from pathlib import Path


SAFE = 0.85
BUFFER = 0.10
RESOURCES = ("cpu_mhz", "memory_kb", "network_kb_s", "storage_gb")


def place(demands, capacities):
    remaining = [list(capacity) for capacity in capacities]
    active = set()
    largest = [max(c[r] for c in capacities) for r in range(4)]
    order = sorted(range(len(demands)),
                   key=lambda i: (-max(demands[i][r] / largest[r] for r in range(3)), i))
    assignments = {}
    for vm in order:
        demand = demands[vm]
        feasible = [h for h in range(len(capacities))
                    if all(demand[r] <= remaining[h][r] + 1e-8 for r in range(4))]
        if not feasible:
            assignments[vm] = None
            continue
        candidates = [h for h in feasible if h in active] or feasible
        def score(h):
            return (sum(((remaining[h][r] - demand[r]) / capacities[h][r]) ** 2
                        for r in range(3)), h)
        chosen = min(candidates, key=score)
        assignments[vm] = chosen
        active.add(chosen)
        remaining[chosen] = [remaining[chosen][r] - demand[r] for r in range(4)]
    return assignments, remaining


def demands_for(row, count):
    # Derived scenario assumes demand changes proportionally to forecast traffic.
    # Memory follows this assumption too. These vectors are simulated demand.
    ratio = min(2.0, max(0.5, float(row["lstm_predicted_request_rate_req_s"]) /
                         max(float(row["request_rate_simulated_req_per_s"]), 1.0)))
    totals = [float(row["cpu_usage_mhz_real_sum"]),
              float(row["memory_usage_kb_real_sum"]),
              float(row["network_received_kb_per_s_real_sum"]) +
              float(row["network_transmitted_kb_per_s_real_sum"])]
    weights = [[(0.5, 1.0, 1.5)[(i + resource) % 3] for i in range(count)]
               for resource in range(3)]
    sums = [sum(w) for w in weights]
    return [[totals[r] * ratio * (1 + BUFFER) * weights[r][i] / sums[r]
             for r in range(3)] + [20.0] for i in range(count)]


def main():
    output = Path("results/placement")
    if output.exists():
        raise FileExistsError("Placement outputs already exist")
    with open("data/synthetic/hosts_synthetic.csv", newline="") as stream:
        hosts = list(csv.DictReader(stream))
    raw = [[float(h[key]) for key in ("cpu_mhz_capacity_synthetic", "memory_kb_capacity_synthetic",
                                     "network_kb_per_s_capacity_synthetic", "storage_gb_capacity_synthetic")]
           for h in hosts]
    capacities = [[value * SAFE for value in host] for host in raw]
    with open("results/rf/test_predictions.csv", newline="") as stream:
        rows = list(csv.DictReader(stream))
    output.mkdir()
    summaries = []
    requested = placed = violations = 0
    with (output / "vm_placements.csv").open("x", newline="") as vf, (output / "host_utilization.csv").open("x", newline="") as hf:
        vm_writer = csv.writer(vf)
        vm_writer.writerow(["target_timestamp", "synthetic_vm_id", "host_id", "status",
                            *[f"synthetic_demand_{r}" for r in RESOURCES]])
        host_writer = csv.writer(hf)
        host_writer.writerow(["target_timestamp", "host_id",
                              *[f"before_{r}_fraction" for r in RESOURCES],
                              *[f"after_{r}_fraction" for r in RESOURCES]])
        for row in rows:
            timestamp = int(row["target_timestamp"])
            count = max(1, math.ceil(float(row["rf_prediction"])))
            demands = demands_for(row, count)
            assignments, remaining = place(demands, capacities)
            active = set(h for h in assignments.values() if h is not None)
            assigned = sum(h is not None for h in assignments.values())
            for vm, host in sorted(assignments.items()):
                vm_writer.writerow([timestamp, vm + 1, hosts[host]["host_id"] if host is not None else "",
                                    "placed" if host is not None else "capacity_rejected", *demands[vm]])
            for h in range(len(hosts)):
                fractions = [(capacities[h][r] - remaining[h][r]) / raw[h][r] for r in range(4)]
                violations += any(value > SAFE + 1e-8 or value < -1e-8 for value in fractions)
                # Before is the empty synthetic cluster for each independent snapshot.
                host_writer.writerow([timestamp, hosts[h]["host_id"], 0, 0, 0, 0, *fractions])
            summaries.append(dict(target_timestamp=timestamp, requested_vms=count, placed_vms=assigned,
                                  rejected_vms=count-assigned, active_hosts=len(active)))
            requested += count
            placed += assigned
    with (output / "snapshot_summary.csv").open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=summaries[0])
        writer.writeheader()
        writer.writerows(summaries)
    # Exercise an infeasible request to check explicit rejection.
    impossible = [[2 * max(c[r] for c in capacities) for r in range(4)]]
    assert place(impossible, capacities)[0][0] is None
    report = dict(snapshots=len(rows), requested_vm_instances=requested, placed_vm_instances=placed,
                  rejected_vm_instances=requested-placed, capacity_violations=violations,
                  min_active_hosts=min(s["active_hosts"] for s in summaries),
                  max_active_hosts=max(s["active_hosts"] for s in summaries),
                  mean_active_hosts=sum(s["active_hosts"] for s in summaries)/len(summaries),
                  safe_capacity_fraction=SAFE, demand_buffer_fraction=BUFFER,
                  demand_ratio_clamp=[0.5, 2.0],
                  scoring="Minimize sum of squared post-placement residual/safe-capacity over CPU, RAM, network. Square root omitted because argmin is identical.",
                  policy="Feasible active hosts first, then inactive hosts. Descending dominant normalized demand, stable VM and host ID ties.",
                  simulation="Independent snapshots start with empty synthetic hosts. Demand vectors partition current real fleet sums scaled by forecast/current simulated traffic and buffer. Rotating 0.5/1/1.5 weights create synthetic resource profiles. Storage is an assumed 20 GB per VM.",
                  limitations="Disk throughput is excluded because host disk I/O capacity is unavailable. Storage capacity is a separate feasibility constraint. Snapshot results measure packing under these assumptions. Energy, SLA and migration outcomes require additional models.")
    assert violations == 0
    (output / "metrics.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
