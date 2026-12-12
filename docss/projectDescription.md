# AI-Driven Resource Provisioning System for On-Premises Virtualized Infrastructure

## 1. Project Goal

Build an end-to-end system that predicts future infrastructure workload, estimates how many virtual machines (VMs) will be needed to serve that workload, places those VMs onto physical hosts without violating capacity limits, and explains why the system made each provisioning decision. The system targets on-premises virtualized infrastructure, where (unlike public cloud) physical resources are fixed and cannot be elastically rented.

This implements the architecture proposed in our survey paper, "AI-Driven Resource Provisioning System for On-Premises Virtualized Infrastructure," end to end.

## 2. Architecture (full pipeline, all phases build toward this)

```
Physical Infrastructure → Infrastructure Monitoring → Metric Collection
        ↓
Data Storage → Data Preprocessing → LSTM Workload Prediction
        ↓
Future Workload → Random Forest Regression (VM count)
        ↓
Required VM Count → Capacity-Aware Allocation
        ↓
Best-Fit Decreasing VM Placement → SHAP Explainability
        ↓
Monitoring Dashboard
```

Components:
1. LSTM workload forecasting model
2. Random Forest required-VM-count prediction model
3. Capacity-aware allocation module
4. Best-Fit Decreasing (BFD) VM placement algorithm
5. SHAP-based explainability module
6. Web-based monitoring dashboard

## 3. Dataset — what's real vs. what's simulated

**Real data source:** GWA-T-12 Bitbrains `fastStorage` trace (downloaded from Kaggle). Per-VM CSV files at 5-minute intervals containing real CPU usage, memory usage, disk I/O, and network I/O for ~1,250 VMs from a managed hosting provider.

**What's real:**
- CPU usage
- Memory usage
- Disk read/write (storage proxy)
- Network received/transmitted

**What's simulated and why:**
- **Request rate** and **response latency** — Bitbrains is an infrastructure-layer trace; it does not capture application-layer metrics. No public dataset pairs these with the above metrics at this granularity. These two will be generated as a function of real CPU and network usage plus Gaussian noise, so they stay internally consistent with the real signal rather than being pure noise. The exact formula will be fixed once the real data is inspected, and documented in code comments and in the final paper's Limitations section.
- **Required VM count (the Random Forest's prediction target)** — this quantity does not exist as a measured value in any public dataset anywhere, because it reflects an internal business/operational decision, not a physical measurement. It will be derived with an explicit, disclosed rule such as: `required_vms = ceil(predicted_workload / assumed_per_vm_capacity_threshold)`, where the threshold is a stated assumption (e.g., each VM can absorb up to 70% of one normalized CPU-equivalent unit before another VM is considered necessary). This must be clearly labeled as a rule-derived target, never presented as ground truth.
- **Physical host capacity table** — Bitbrains contains no information about the physical hosts VMs ran on. A table of N synthetic hosts, each with a fixed CPU/memory/storage/network capacity vector, will be defined for the Best-Fit Decreasing placement stage. This is standard practice for placement-algorithm research and needs no disclosure caveat beyond stating the values used.

This mix (real forecasting input, disclosed synthetic labels/infrastructure for the allocation stage) is the only way to implement the full proposed architecture, since no real public dataset provides a measured "VMs needed" ground truth or a real+synthetic host pairing. All of this will be stated plainly in the paper's Limitations section — nothing here is meant to be hidden or presented as more "real" than it is.

## 4. Tech stack

- **Language:** Python 3.x for all ML/data components
- **Data processing:** pandas, numpy
- **LSTM:** PyTorch or TensorFlow/Keras (Codex to confirm based on what's already in the codebase, if anything)
- **Random Forest + evaluation:** scikit-learn
- **Explainability:** shap
- **Placement algorithm:** pure Python (no ML dependency — BFD is deterministic)
- **Dashboard:** Streamlit (fastest path to all 6 panels) unless the existing codebase already has a different frontend in progress, in which case continue with that
- **Storage:** CSV/Parquet files for processed data; SQLite or PostgreSQL only if the existing codebase already depends on it — otherwise files are sufficient for a final-year project scope

## 5. Folder structure (target)

```
project-root/
  PROJECT_DESCRIPTION.md
  data/
    raw/                  # original fastStorage files, untouched
    processed/            # cleaned, resampled, windowed data
    synthetic/            # generated request_rate, latency, VM-count labels, host table
  src/
    data_preprocessing/
    lstm_model/
    rf_model/
    allocation/           # capacity-aware allocation + BFD
    explainability/       # SHAP
    dashboard/
  models/                 # saved trained model artifacts
  results/                # evaluation tables, plots, metrics (for the paper)
  notebooks/              # optional exploration notebooks
```

## 6. Phase-by-phase build plan

**Phase 1 — Scoping and documentation (this document)**
No code. Deliverable: this PROJECT_DESCRIPTION.md, reviewed and approved before any implementation begins.

**Phase 2 — Cleanup**
Audit the existing workspace against the architecture above. Remove dead code, broken stubs, and anything out of scope. List every deletion and its reason before deleting, wait for approval, then confirm the resulting folder structure is a sane starting point for Section 5 above.

**Phase 3 — Dataset inspection and preprocessing**
Inspect fastStorage directly (file count, format, real column names/units, time range, sampling interval, missing values). Build the cleaning/resampling pipeline. Output verified processed CSVs into `data/processed/`.

**Phase 4 — Synthetic augmentation**
Implement the request-rate/latency simulation (correlated with real CPU/network, documented formula) and the required-VM-count label derivation (documented formula). Implement the synthetic host capacity table. Output into `data/synthetic/`.

**Phase 5 — Feature engineering and splitting**
Build sliding windows for the LSTM, normalize/scale features, and split chronologically into train/val/test (no random shuffling — this is time series).

**Phase 6 — LSTM workload prediction**
Build, train, and evaluate the LSTM against a naive baseline (e.g., last-value or moving-average forecast). Report MAE/MSE on the test set. Save the trained model to `models/`.

**Phase 7 — Random Forest VM-count prediction**
Train RF on predicted workload + current infra state to predict the derived VM-count label. Report MAE/RMSE/R². Save the trained model.

**Phase 8 — Capacity-aware allocation + Best-Fit Decreasing**
Implement the capacity check and BFD placement algorithm exactly per the paper's scoring formula. Produce host-utilization-before/after tables and placement-status output.

**Phase 9 — SHAP explainability**
Run SHAP on the trained RF model. Produce the feature-contribution table and summary plot.

**Phase 10 — Dashboard**
Build all 6 panels: infrastructure monitoring, workload prediction (actual vs. predicted), VM requirement, host capacity, VM placement, SHAP explanation.

**Phase 11 — Final experimental evaluation**
Run the complete pipeline end to end and produce every results table/figure needed for the implementation paper, using real output — no placeholder numbers.

At the end of each phase: stop, summarize what was built, show how to run/verify it, and wait for approval before continuing.

## 7. Standing rules (apply to every phase)

- Never silently fabricate a number or result. Anything simulated or derived must be labeled as such in code comments and docs.
- Do not delete or modify anything outside this project's workspace.
- Ask before any destructive operation (deletion, overwriting existing trained models or results).
- Do not skip ahead to a later phase before the current one is reviewed and approved.