# Latest live Docker demonstration commands

Run PowerShell from `E:\AIProvisioning\ai-resource-provisioning`. All workload commands send new real HTTP requests. They do not replay Bitbrains rows or send future schedules to the models. Run one workload at a time.

## 1. Start the project

```powershell
Set-Location E:\AIProvisioning\ai-resource-provisioning
$docker = (Get-Command docker -ErrorAction SilentlyContinue).Source
if (-not $docker) { $docker = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe" }
& $docker desktop start
& $docker compose up -d --build
& $docker compose ps
```

Dashboard: http://localhost:5180/ . Real application: http://localhost:9000/ . Prometheus: http://localhost:9090/ . Allow at least 12 closed seconds for the first model forecast. If a build was interrupted, finish startup with `& $docker compose up -d --no-build`.

The default lab application has 0.75 vCPU quota, 256 MiB RAM and an actually enforced 2-Mbps application payload-egress allowance. Docker services are not four provisioned VMs. The VM cards remain proposed deployment specs.

## 2. Quiet control: no resource upgrade should be indicated

```powershell
& $docker compose run --rm loadgen --kind cpu --rps 3 --duration 40 --seed 91001
```

## 3. CPU bottleneck: compute real hashes

```powershell
& $docker compose run --rm loadgen --kind cpu --rps 18 --duration 45 --seed 91002
```

Watch CPU use/throttling, errors and the **Scale application CPU** recommendation. Under the saved laboratory configuration the suggested tested upgrade is normally 0.75 -> 1.5 vCPU. This is a quota/core-allocation increase, not a GHz claim. Existing tests validate 26 RPS at 1.5 vCPU under their stated conditions; your hardware conditions can differ.

To apply the CPU allocation manually and repeat the same workload:

```powershell
$env:APPLICATION_CPUS = "1.5"
& $docker compose up -d --no-build --no-deps application
& $docker compose run --rm loadgen --kind cpu --rps 18 --duration 45 --seed 91003
```

## 4. Restore the baseline between experiments

```powershell
$env:APPLICATION_CPUS = "0.75"
$env:APPLICATION_MEMORY = "256m"
$env:APPLICATION_EGRESS_MBPS = "2"
& $docker compose up -d --no-build --no-deps application
Start-Sleep -Seconds 12
```

Changing application configuration recreates that container and resets its counters/history. Models remain fixed and saved. The API reconnects automatically. Environment settings apply to Compose commands in this terminal; repeat the setup block in a new terminal.

## 5. Memory bottleneck: allocate a real cache

After restoring baseline:

```powershell
& $docker compose run --rm loadgen --kind memory --memory-mib 200 --rps 2 --duration 45 --seed 91004
```

This allocates and retains an actual 200-MiB in-process cache, refreshed by requests. It is not a fake memory percentage. The cache expires about eight seconds after the last request. Watch **Scale application memory** when the measured working set exceeds 85% of the memory limit. The target is derived to retain 30% headroom and rounded to 64-MiB increments; read the live value. Select the highest recommendation observed during the sustained workload. The stricter executed test selected 384 MiB.

Apply the displayed target (384 MiB in the stricter executed test) and repeat:

```powershell
$env:APPLICATION_MEMORY = "384m"
& $docker compose up -d --no-build --no-deps application
& $docker compose run --rm loadgen --kind memory --memory-mib 200 --rps 2 --duration 45 --seed 91005
```

The same cache should occupy a smaller fraction of the real memory limit. This is a pressure/headroom experiment, not proof of a memory-related latency improvement or a learned RAM forecast. Cache sizes are bounded to protect the demo; invalid sizes return HTTP 400.

## 6. Network bottleneck: transfer real payloads

Restore baseline first, then:

```powershell
& $docker compose run --rm loadgen --kind network --payload-kib 256 --rps 3 --duration 45 --seed 91006
```

Each admitted request transfers 256 KiB of real HTTP data. A shared limiter enforces the application's 2-Mbps payload-egress allowance. Watch **Scale application bandwidth** as delivered payload throughput approaches that allowance. The suggested target is based on measured requested payload bytes and 30% headroom, normally around 9 Mbps here.

Apply the displayed allowance (9 Mbps example for this declared workload) and repeat:

```powershell
$env:APPLICATION_EGRESS_MBPS = "9"
& $docker compose up -d --no-build --no-deps application
& $docker compose run --rm loadgen --kind network --payload-kib 256 --rps 3 --duration 45 --seed 91007
```

**Scope:** this is a real application bandwidth-limit experiment. It does not measure the host's physical NIC capacity or prove a physical network upgrade is necessary. Outside an enforced/calibrated bandwidth limit, the system reports that capacity is unknown rather than inventing a NIC upgrade.

## 7. New variable traffic for the graph

Restore baseline. Use a seed you have not used before:

```powershell
& $docker compose run --rm loadgen --kind cpu --profile demo --duration 90 --peak 18 --seed 92001
& $docker compose run --rm loadgen --kind cpu --profile surprise --duration 60 --peak 20 --seed 92002
```

These are newly generated traffic schedules executed against the real app, not trace replay. A new seed/run is not proof of generalization to a different production application. Unexpected spikes can be missed until observations arrive.

## 8. Inspect actual measurements and decisions

```powershell
$state = Invoke-RestMethod http://localhost:3000/api/state
$state.resources | Format-List
$state.resource_plan.actions | Format-List
$state.decision | Format-List
Invoke-RestMethod http://localhost:9000/telemetry | Select-Object received_total,success_total,failed_total
& $docker compose logs --tail 30 application backend ml-service
```

Select **LSTM + SHAP** or **Random Forest + SHAP** on the dashboard. SHAP explains the selected request-rate model. The resource decision is a separate disclosed policy using measured pressure; SHAP is not a causal hardware diagnosis.

## 9. Execute the complete unseen-workload verification

```powershell
.venv\Scripts\python.exe run.py unittest backend_service.tests.test_scaling -v
.venv\Scripts\python.exe -m scripts.verify_resources --docker $docker --duration 25
```

The second command actually runs seven cases: quiet control; CPU before/after; memory before/after; application bandwidth before/after. It generates fresh seeds, uses the fixed saved models, checks both SHAP sums and recorded forecast timestamps, saves actual counters, client results and available on-time forecast metrics in a new `ml-service/results/resource_unseen_<timestamp>/` directory, and restores the original application configuration in `finally`. It applies the highest suggested allocation observed during the pre-upgrade case and requires the expected state in at least 80% of steady samples for every case. Allow several minutes. Do not run another load generator or change settings while this verification is active. An `audit.json` rejecting a run takes precedence over that run's original status.

## 10. Stop the project

For Prometheus graphs, see the monitoring section at the end of this guide. Its home page starts as a query workspace, not a preconfigured project dashboard.

```powershell
& $docker compose stop
```

This preserves models and results. Recommendations never apply upgrades automatically.

## What can be claimed

- The LSTM/RF forecast request rate, not future CPU/RAM/network usage directly.
- CPU advice combines forecast/current demand, measured CPU pressure and same-workload calibration. RAM and application-bandwidth advice respond to directly measured pressure and explicit headroom rules.
- Memory/network modes are new behaviors outside the CPU-task model training distribution. The UI marks their request forecasts experimental; existing CPU-task test metrics must not be reused as their accuracy.
- Controlled before/after cases demonstrate feasibility. They do not establish production recommendation accuracy, automatic VM provisioning, physical-host placement or a production SLA.


## Executed reference results (11 December 2026)

| Case | Recommended resource | Steady samples matching expectation | Failed / sent | Client p95 (ms) |
| --- | --- | ---: | ---: | ---: |
| quiet-control | none | 23/23 | 0/76 | 50.063 |
| cpu-before | cpu | 21/21 | 15/450 | 262.785 |
| cpu-after | none | 22/22 | 0/450 | 47.190 |
| memory-before | memory | 23/23 | 0/50 | 326.699 |
| memory-after | none | 23/23 | 0/50 | 313.653 |
| network-before | network | 25/25 | 49/75 | 4067.205 |
| network-after | none | 20/20 | 0/76 | 227.791 |

Final accepted run: `ml-service/results/resource_unseen_20261211_220700/verification.json`. Detailed measured counters and full available-forecast metrics with baselines are saved alongside it. All settings were restored afterward. These are controlled feasibility tests, not production accuracy.

## Prometheus: display live traffic and resources

Open http://localhost:9090/targets first. The application, predictor and live-api targets should be UP. Then open http://localhost:9090/ , enter a query below, execute it and choose the graph view. Use a short time range such as five minutes and enable periodic refresh; otherwise a short workload may look flat on a long historical range.

| What to graph | PromQL expression | Unit |
| --- | --- | --- |
| Received workload rate | `rate(live_http_received_total[20s])` | requests/second, averaged over 20 seconds |
| Successful completion rate | `rate(live_http_success_total[20s])` | responses/second |
| Failed completion rate | `rate(live_http_failed_total[20s])` | responses/second |
| CPU quota utilization | `100 * live_app_cpu_utilization` | percent of allocated application CPU quota |
| RAM limit utilization | `100 * live_app_memory_utilization` | percent of container memory limit |
| RAM working set | `live_app_memory_working_mib` | MiB |
| Received network throughput | `live_app_network_rx_mbps` | Mbps, container interface |
| Transmitted network throughput | `live_app_network_tx_mbps` | Mbps, container interface |

Scraping occurs every two seconds. The 20-second rate is smoothed and takes time to rise/fall; this differs from the dashboard's closed one-second request buckets. Raw `_total` metrics are cumulative counters, not instantaneous RPS. CPU-only work need not raise memory or network utilization substantially; run the matching memory/network workload commands when demonstrating those resources. The main project dashboard at http://localhost:5180/ already displays the actual/predicted request graph without entering PromQL.
