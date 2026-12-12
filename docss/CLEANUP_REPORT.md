# Service layout cleanup - 11 December 2026

The active project now has one implementation per service. `CODE_GUIDE.md` explains the folders and source files; `README.md` and `commandsLatests.md` contain current launch paths. The Bitbrains Colab guide and presentation README are retained at the root. The standalone Colab ZIP is now `ml-service/colab/Bitbrains20_Colab.zip`.

## Removed from the active tree

| Former path | Reason / replacement |
| --- | --- |
| `backend/src/`, old Node package files and backend `node_modules/` | Docker's active backend is Python; replaced by `backend/backend_service/api.py` and `scaling.py` |
| Old `ml-service/main.py`, `prediction/`, `training/`, tests and old Dockerfile | Earlier implementation was not the runtime; replaced by `ml-service/ml_service/` |
| `decision-engine/` | Retired separate service; current policy belongs to the backend |
| Old `workload-generator/app.py`, `generator.py`, scenarios and metric helpers | Replaced by actual application in `application/` and actual HTTP client in `workload-generator/workload_generator/load.py` |
| Central `src/live_requests/` | Active modules relocated and separated into their real service owners |
| Central `src/resource_capacity/` and `src/data_preprocessing/` | Required real-resource training/cleaning moved into the ML package; older unused variants archived |
| `src/demo/`, `src/dashboard/`, `src/allocation/`, `src/explainability/`, `src/lstm_model/`, `src/rf_model/` | Historical replay/synthetic/earlier experiment code; no current Compose import |
| `dashboard/src/Demo.tsx`, `Planner.tsx`, `ResourcePlanner.tsx`, `styles.css` | Inactive pages/styles, not imported by the current App entry point |
| `dashboard/public/pipeline/` | 1,302 unused generated replay/snapshot files; preserved in a separate verified archive |
| Old monitoring configs | Compose uses only `monitoring/live-prometheus.yml` |
| `docker-compose.bitbrains.yml` | Superseded stack definition, preserved in the legacy source archive |
| One-off PDF/packaging/finalization generators | Generated artifacts preserved; scripts were not needed for current services or supported verification |
| Superseded root guides/notes | Archived before removal to keep root navigation focused |
| `.pytest_cache/`, old `tmp/`, duplicate `paper/test/` extraction | Disposable caches or duplicate generated content; tests may recreate ignored caches |

The original user-authored `projectDescription.md` and append-only `PHASE_OUTPUT.md` remain at the root, as required by the project's standing documentation instructions. `.venv` and dashboard dependencies remain because they support local execution/builds; they are ignored by Git.

## Relocated evidence

| Former location | New location |
| --- | --- |
| `fastStorage/2013-8/` | `ml-service/data/raw_bitbrains/2013-8/` |
| `data/processed/` | `ml-service/data/processed/` |
| `data/live_requests/` | `ml-service/data/live_requests/` |
| Active live and verified Bitbrains model versions | `ml-service/models/` |
| Current metrics, predictions and experiments | `ml-service/results/` |
| Earlier data/model/result versions | `ml-service/research_archive/` |
| Historical exported deliverables | `archive/deliverables/` |
| Survey PDF | `docs/Survey_paper.pdf` |
| Earlier implementation paper and figures | `docs/research/` |

Data/model moves were directory renames, not regenerated datasets or retraining. Historical records retain their original paths as provenance; current docs and commands use the new paths.

## Recovery and integrity

- `archive/legacy-code-and-notes.zip`: 132 source/note files preserved and verified before removal. This includes user notes and retired training guides.
- `archive/legacy-dashboard-export.zip`: the 1,302 unused generated frontend export files.
- `archive/cleanup_manifest.json`: removal and preservation checks. Old Compose/Dockerfile/README copies are also preserved under `archive/`.
- All 1,250 raw CSVs remain present. The 20-VM subset's hashes match the recorded originals.
- Live `lstm.pt`, `rf.joblib` and RF training background match the earlier delivered artifact. Models were not retrained during cleanup.
- The Bitbrains Colab ZIP remains byte-for-byte unchanged from its verified reference.

Historical archives are not imported by any service and are ignored by Git. They preserve research evidence without cluttering active source folders.

## Verification after reorganization

- Nine backend collector/policy tests passed under the new package imports.
- Frontend resource-card regression passed; Docker's TypeScript/Vite production build passed. The existing bundle-size advisory remains.
- Local Bitbrains preparation/training entry points resolve through `run.py`.
- The initial 45-second integration run failed the unchanged minimum of 20 timely forecasts. Its failure is retained in a new timestamped result folder.
- A fresh 90-second run passed: 795 actual requests, 175 source/dashboard equality checks, 24 before-target forecasts, genuine model outputs, RF SHAP reconstruction, future-schedule rejection and normal/warning/critical capacity states. The 43 failed responses occurred during deliberately overloaded traffic. These tests do not claim production accuracy or full forecast coverage.
- Reload checks compare the moved Bitbrains models and running live model API with their saved reference predictions; detailed verification is in `ml-service/results/layout_cleanup/`.

No commit/push was performed. No data outside this workspace was deleted or moved. A Windows permission failure on an archived legacy stylesheet was resolved by completing the same workspace-confined cleanup with the required file permissions.
