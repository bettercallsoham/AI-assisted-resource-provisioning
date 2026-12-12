The original Bitbrains files have 11 columns, including the timestamp—not eight. The “eight” refers to the real resource fields aggregated in our earlier experiment.
Resource fields used	Why we used them
CPU usage (MHz)	Measures processing demand
Provisioned CPU capacity (MHz)	Shows allocated processing capacity
Memory usage (KB)	Measures RAM demand
Provisioned memory capacity (KB)	Shows allocated RAM capacity
Disk read throughput (KB/s)	Captures storage-read activity
Disk write throughput (KB/s)	Captures storage-write activity
Network received throughput (KB/s)	Measures incoming network traffic
Network transmitted throughput (KB/s)	Measures outgoing network traffic


The other original columns are timestamp, CPU core count and CPU usage (%). Timestamp orders observations; CPU percentage was also used in the synthetic-generation formula. We preserved these during preprocessing. Different models used different subsets—not every column went into every model.

The two extra parameters were:
1. Request rate (requests/second): intended to represent application demand—how many requests arrive.
2. Response latency (milliseconds): intended to represent application performance—how long requests take.
We generated them because Bitbrains records infrastructure activity, but does not record HTTP request counts or response times. The earlier code created them using assumed formulas based on CPU percentage, network throughput and random noise.

But they weren’t necessary for forecasting CPU, memory and network directly. They were added to support the earlier application-demand design. They are simulated values, not recovered measurements, so they cannot prove real request-rate forecasting accuracy.

For the current live Docker implementation, this has changed: request rate is counted from actual requests and latency is timed during execution. The current request models use those measured application signals; their latest reported scores are not Bitbrains results.

For your paper, the distinction is:
Bitbrains supplied real infrastructure telemetry for the resource experiments. Request rate and latency were synthetic in the earlier augmentation experiment. The live Docker experiment subsequently collected actual request counts and response latencies for request-rate forecasting.