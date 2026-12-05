# Environmental impact

## Measurements currently available

The pretrained benchmark records elapsed time and peak process resident memory per backbone. When CUDA is active, it also records peak PyTorch GPU allocation. If NVML is available, GPU device-power samples are integrated over the benchmark with the trapezoidal rule and reported in Wh. Green AI visualizes these recorded values and marks unavailable measurements instead of estimating them.

Green AI also provides a separate inference-resource comparison. It requires a selected model from a completed benchmark and checks that the reviewed manifest has not changed. The comparison uses the active experiment's modality, selects at most 64 reviewed images round-robin across specimen IDs, and sends the exact same image paths through each backbone in that experiment. The sample-path SHA-256 is recorded for reproducibility without storing the paths in the report. One warm-up batch per model is excluded; three measured passes report median milliseconds per image and the observed min/max range. GPU energy per image is the per-pass NVML Wh divided by the shared image count, summarized by its median and range. Peak process RAM and peak PyTorch GPU allocation are also reported.

Inference timing includes local image decoding, preprocessing, feature extraction, and classifier scoring. It does not include model loading, training, or downloading pretrained weights. The specimen-level holdout macro-F1 is shown beside resource cost as context, not combined into a single score. Each comparison is saved locally under `artifacts/pretrained_experiments/inference_resources/`; the most recent report is shown in Green AI.

These are workload measurements, not a lifecycle assessment. GPU power samples may include activity from other processes using the same device. CPU energy, whole-system electricity, carbon emissions, water use, embodied hardware impacts, and the energy used to download pretrained weights are not measured.

## Interpretation and comparison

The measurements are useful for comparing runs performed on the same machine with comparable software, model, input data, and timing boundaries. Benchmark totals and inference-per-image results represent different workloads and must not be compared as if they were the same quantity. The inference sample digest can verify whether two reports used the same relative image paths; the manifest digest verifies the reviewed manifest. Process memory is not total machine memory, and PyTorch GPU allocation is not the GPU's full system-wide memory use. Do not compare bar lengths across substantially different hardware or workloads as if they were controlled environmental scores.

Operational electricity alone cannot support a complete environmental claim. Any future estimate of emissions or lifecycle impact must state its assumptions and remain clearly separated from direct measurements.

