# Trained models

`live_requests_v1/` supplies the running inference service: LSTM weights, RF, normalization metadata and both training-background arrays. `bitbrains20_colab_verified_20261211/` supplies the separate real-resource study.

Binary model artifacts are local and ignored by Git. A fresh clone requires matching artifacts or a new, actually executed training run. Earlier models remain preserved in `../research_archive/models/`. Do not overwrite an existing trained version.
