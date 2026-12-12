# Capacity Planner

A live Docker application with measured request traffic, LSTM/Random Forest forecasts, model-specific SHAP and evidence-based CPU/RAM/application-bandwidth recommendations. A separate, documented Bitbrains subset experiment evaluates real resource-demand forecasting.

## Start

```powershell
docker compose up -d --build
docker compose ps
docker compose run --rm loadgen --kind cpu --profile demo --duration 90 --peak 18
```

Open http://localhost:5180/ . The real application is at http://localhost:9000/ and Prometheus at http://localhost:9090/ . If Docker is not on PATH, use the discovery commands in commandsLatests.md. Five services stay running; loadgen is temporary.

## Read these files

| File | Purpose |
| --- | --- |
| [CODE_GUIDE.md](CODE_GUIDE.md) | Folder map, every important source file, execution flow and how to explain the code |
| [commandsLatests.md](commandsLatests.md) | CPU/RAM/network workloads, actual upgrades, reset and verification commands |
| [BITBRAINS_COLAB_GUIDE.md](BITBRAINS_COLAB_GUIDE.md) | Eight-cell real Bitbrains preprocessing/training/evaluation workflow |
| [PRESENTATION_README.md](PRESENTATION_README.md) | Raksha introduces; Soham explains architecture/working; Amey covers results/limits/future scope |
| [CLEANUP_REPORT.md](CLEANUP_REPORT.md) | Removed legacy files, preserved evidence and post-reorganization checks |

Share `ml-service/colab/Bitbrains20_Colab.zip` with the Bitbrains guide. The portable ZIP retains its own notebook source layout; local code now belongs to service folders.

## Architecture

```mermaid
flowchart LR
  G[workload-generator] -->|Actual HTTP| A[application]
  A -->|Measured request/resource telemetry| B[backend]
  B -->|Past 12 seconds| M[ml-service]
  M -->|RPS forecasts + SHAP| B
  B -->|Resource policy + measured calibration| D[dashboard]
  P[Prometheus] -.-> A
  P -.-> B
  P -.-> M
```

Application source is in `application/application_service/`, API/policy in `backend/backend_service/`, and ML source/data/models/results in `ml-service/`. `workload-generator/` contains the client, not the measured targets. Docker sets package import paths; `run.py` supplies equivalent paths for local Python tools.

## Data and model scope

| Experiment | Real input | Forecast target | Main evidence |
| --- | --- | --- | --- |
| Live Docker requests | Counted requests, completion/errors, timed p95 latency | Future RPS | `ml-service/results/live_requests_v1/` |
| Bitbrains Colab subset | Raw IDs 1-20, fixed four groups of five VMs | CPU MHz, memory KB, network RX+TX KB/s | `ml-service/results/bitbrains20_colab_verified_20261211/` |

The live LSTM/RF use 264/66/66 train/validation/test windows. Bitbrains uses documented 2,400/800/1,200 origin samples after cleaning 172,688 observations from 262,746 raw rows. All 1,250 original Bitbrains files remain in `ml-service/data/raw_bitbrains/2013-8/`; the 20-VM scores are subset results, not dataset-wide results. Historical synthetic RPS/latency work is archived and is not ground truth for these experiments.

## Measured request-forecasting results

Held-out next-full-second RPS, 66 test windows:

| Model | MAE | MSE | RMSE | R2 |
| --- | ---: | ---: | ---: | ---: |
| Random Forest | 1.372138 | 7.678927 | 2.771088 | 0.796744 |
| LSTM | 1.464087 | 7.765820 | 2.786722 | 0.794444 |
| Persistence | 1.075758 | 8.287879 | 2.878868 | 0.780626 |
| Moving average | 3.020202 | 24.964647 | 4.996463 | 0.339203 |

MAE/RMSE use req/s; MSE uses squared req/s. Persistence wins MAE. Learned models improve RMSE modestly; no universal superiority or production accuracy is claimed. Full resource-model metrics and baselines use their own original units in the Bitbrains result folder.

## What needs scaling?

CPU advice uses observed utilization/throttling plus same-workload load-test profiles and applicable request forecasts. Memory advice uses actual working-set pressure. Network advice concerns an enforced **application payload-egress allowance**, not a measured physical NIC limit. Targets include declared headroom; estimated targets are labeled. No resource change is automatic.

Seven new controlled before/after cases passed the recorded criterion: CPU 0.75 -> 1.5 vCPU reduced failed responses from 15/450 to 0/450; RAM 256 -> 384 MiB reduced peak working-set fraction from 89.235% to 56.989%; application allowance 2 -> 9 Mbps reduced failures from 49/75 to 0/76. These are feasibility tests, not independent production classification accuracy. The proposed four VM cards are not provisioned VMs.

SHAP explains each selected RPS model. It does not prove causal hardware bottlenecks. Telemetry collection is independent of inference; resource cards retain labeled last-confirmed values when samples are missing. Memory/network request forecasts are outside the CPU-task training distribution and are marked experimental.

## Verify locally

```powershell
.venv\Scripts\python.exe run.py unittest backend_service.tests.test_collection backend_service.tests.test_scaling -v
node dashboard/test/resource-panel.mjs
.venv\Scripts\python.exe -m scripts.verify_resources --docker "C:/Users/soham/AppData/Local/Programs/DockerDesktop/resources/bin/docker.exe" --duration 25
```

Do not run other generators during integration verification. It executes actual requests and temporarily changes allocations, restores them in finally, and saves a new timestamped result folder. Model/results directories are protected from overwrite. See the command guide for the complete procedure.

## Artifacts and development environment

Datasets and binary weights stay local and are ignored by Git; a fresh clone needs matching trained artifacts or a new real training run. The current `.env` uses a verified local CPU dependency image cache. `.env.example` uses the portable registry-install target; that local cache is not downloadable from a registry. `ml-service/requirements.txt` records training dependencies.

Earlier research models/data/results are retained in `ml-service/research_archive/`; retired source/notes are in `archive/legacy-code-and-notes.zip`. They are not loaded by Docker. Published survey and earlier paper material are in `docs/`. PHASE_OUTPUT.md is the append-only execution record; projectDescription.md remains the original user-authored scope.

AI assistance was used to implement and execute experiments. Training actually ran on CPU through PyTorch/scikit-learn. No GPU, hosted Colab execution, automatic VM provisioning or production SLA is implied.
