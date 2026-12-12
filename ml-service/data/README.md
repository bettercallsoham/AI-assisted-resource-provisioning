# ML datasets

`raw_bitbrains/2013-8/` preserves original files 1.csv through 1250.csv. `processed/` contains documented five-minute cleaning and the 20-VM Colab preparation. `live_requests/` contains measured Docker request-count/latency CSV runs and split manifests.

These datasets have different targets and units. Do not train live request models from assumed Bitbrains HTTP labels or mix their reported scores. Local datasets are ignored by Git; the small, explicitly selected Bitbrains subset is supplied in the self-contained `../colab/Bitbrains20_Colab.zip`. Original dataset contents were moved without rewriting.
