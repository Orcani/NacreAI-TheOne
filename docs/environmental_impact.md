# Environmental impact

## Measurements currently available

The pretrained benchmark records elapsed time and peak process resident memory per backbone. When CUDA is active, it also records peak PyTorch GPU allocation. If NVML is available, GPU device-power samples are integrated over the benchmark with the trapezoidal rule and reported in Wh. Green AI visualizes these recorded values and marks unavailable measurements instead of estimating them.

These are workload measurements, not a lifecycle assessment. GPU power samples may include activity from other processes using the same device. CPU energy, whole-system electricity, carbon emissions, water use, embodied hardware impacts, and the energy used to download pretrained weights are not measured.

## Interpretation and comparison

The measurements are useful for comparing runs performed on the same machine with comparable software, model, input data, and timing boundaries. Process memory is not total machine memory, and PyTorch GPU allocation is not the GPU's full system-wide memory use. Do not compare bar lengths across substantially different hardware or workloads as if they were controlled environmental scores.

Operational electricity alone cannot support a complete environmental claim. Any future estimate of emissions or lifecycle impact must state its assumptions and remain clearly separated from direct measurements.

