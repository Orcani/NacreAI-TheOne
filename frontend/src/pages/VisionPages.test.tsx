import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ExplainabilityPage, GreenAIPage, IdentificationPage, PretrainedBenchmarkPanel } from './VisionPages'

afterEach(() => {
  vi.unstubAllGlobals()
  window.sessionStorage.clear()
})

describe('pretrained vision pages', () => {
  it('requires manifest review before starting a pretrained comparison', async () => {
    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/api/vision/benchmark/run')) {
        return Promise.resolve(new Response(JSON.stringify({
          job_id: 'a'.repeat(32),
          status: 'queued',
          progress: 0,
          stage: 'pretrained model benchmark',
          elapsed_seconds: 0,
        }), { status: 202 }))
      }
      if (url.includes('/api/vision/benchmark/jobs/')) {
        return Promise.resolve(new Response(JSON.stringify({
          job_id: 'a'.repeat(32),
          status: 'running',
          progress: 0,
          stage: 'pretrained model benchmark',
          elapsed_seconds: 1,
        }), { status: 200 }))
      }
      return Promise.resolve(new Response(JSON.stringify({ items: [], total: 0, active_model_id: null }), { status: 200 }))
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<PretrainedBenchmarkPanel />)

    const runButton = await screen.findByRole('button', { name: 'Run selected model(s)' })
    expect(runButton).toBeDisabled()
    fireEvent.click(screen.getByLabelText(/suitable for this exploratory model comparison/i))
    fireEvent.click(screen.getByRole('checkbox', { name: 'ConvNeXt-Tiny' }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'EfficientNetV2-S' }))
    expect(runButton).toBeEnabled()
    fireEvent.click(runButton)

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('/api/vision/benchmark/run'),
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({
          modality: 'micro',
          backbones: ['dinov2_vit_b14'],
          confirm_reviewed_manifest: true,
        }),
      }),
    ))
  })

  it('guides users to benchmark a model before identification', async () => {
    vi.stubGlobal('fetch', vi.fn().mockImplementation(() => Promise.resolve(
      new Response(JSON.stringify({ items: [], total: 0, active_model_id: null }), { status: 200 }),
    )))
    render(<MemoryRouter><IdentificationPage /></MemoryRouter>)

    expect(await screen.findByText(/No model is selected yet/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open Model benchmark' })).toHaveAttribute('href', '/benchmark')
  })

  it('reopens saved identifications and offers PDF and CSV exports', async () => {
    const predictionId = 'e'.repeat(32)
    const prediction = {
      prediction_id: predictionId,
      generated_at: '2026-01-01T00:00:00Z',
      model_id: 'model-1',
      backbone_id: 'convnext_tiny',
      backbone_name: 'ConvNeXt-Tiny',
      scientific_note: 'Scores are not calibrated.',
      items: [{
        filename: 'shell.png',
        sha256: 'd'.repeat(64),
        width: 100,
        height: 80,
        format: 'PNG',
        predicted_label: 'Bivalve',
        confidence: 0.8,
        class_probabilities: { Bivalve: 0.8, Gasteropode: 0.2 },
        nearest_specimens: [],
      }],
    }
    const historyEntry = {
      prediction_id: predictionId,
      generated_at: prediction.generated_at,
      backbone_name: prediction.backbone_name,
      image_count: 1,
      predicted_labels: ['Bivalve'],
    }
    vi.stubGlobal('fetch', vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/api/models')) {
        return Promise.resolve(new Response(JSON.stringify({
          items: [{ model_id: 'model-1', display_name: 'ConvNeXt-Tiny', class_labels: ['Bivalve'] }],
          total: 1,
          active_model_id: 'model-1',
        }), { status: 200 }))
      }
      if (url.endsWith('/api/identification/history')) {
        return Promise.resolve(new Response(JSON.stringify({ items: [historyEntry], total: 1 }), { status: 200 }))
      }
      return Promise.resolve(new Response(JSON.stringify(prediction), { status: 200 }))
    }))
    render(<MemoryRouter><IdentificationPage /></MemoryRouter>)

    expect(await screen.findByText('RESULTS · ConvNeXt-Tiny')).toBeInTheDocument()
    expect(screen.getByText('SAVED IDENTIFICATIONS · 1')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Export history CSV/ })).toHaveAttribute(
      'href',
      'http://localhost:8000/api/identification/history.csv',
    )
    expect(screen.getByRole('img', { name: 'Reduced preview of shell.png' })).toHaveAttribute(
      'src',
      `http://localhost:8000/api/identification/history/${predictionId}/images/0`,
    )

    const printSpy = vi.spyOn(window, 'print').mockImplementation(() => undefined)
    fireEvent.click(screen.getByRole('button', { name: /Export PDF/ }))
    expect(printSpy).toHaveBeenCalledOnce()
  })

  it('loads example-based nearest-specimen explanations', async () => {
    const result = {
      prediction_id: 'b'.repeat(32),
      generated_at: '2026-01-01T00:00:00Z',
      model_id: 'c'.repeat(32),
      backbone_id: 'dinov2_vit_b14',
      backbone_name: 'DINOv2 ViT-B/14',
      scientific_note: 'Similarity is not causal evidence.',
      items: [{
        filename: 'shell.png',
        sha256: 'd'.repeat(64),
        width: 100,
        height: 80,
        format: 'PNG',
        predicted_label: 'Bivalve',
        confidence: 0.8,
        class_probabilities: { Bivalve: 0.8, Gasteropode: 0.2 },
        nearest_specimens: [{
          specimen_id: 'lot:1|individu:1',
          label: 'Bivalve',
          image_path: 'micro/specimen-1.png',
          cosine_similarity: 0.93,
        }],
      }],
    }
    vi.stubGlobal('fetch', vi.fn().mockImplementation(() => Promise.resolve(
      new Response(JSON.stringify(result), { status: 200 }),
    )))
    render(<MemoryRouter><ExplainabilityPage /></MemoryRouter>)

    const preview = await screen.findByRole('img', { name: 'Reduced preview of shell.png' })
    expect(preview).toHaveAttribute(
      'src',
      'http://localhost:8000/api/identification/history/' + 'b'.repeat(32) + '/images/0',
    )
    expect(screen.getByText('MODEL PREDICTION · REVIEW REQUIRED')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Bivalve' })).toBeInTheDocument()
    expect(screen.getByText('lot:1|individu:1')).toBeInTheDocument()
    expect(screen.getByText('0.930')).toBeInTheDocument()
    fireEvent.error(preview)
    expect(screen.getByRole('img', { name: 'Preview unavailable for shell.png' })).toBeInTheDocument()
  })

  it('visualizes measured resource use and labels GPU energy as unavailable when missing', async () => {
    const summary = {
      measurements_available: true,
      message: 'Measurements cover the pretrained benchmark.',
      active_model_id: 'efficientnet-model',
      runs: [{
        experiment_id: 'a'.repeat(32),
        model_id: 'efficientnet-model',
        model_name: 'EfficientNetV2-S',
        metrics: {
          duration_seconds: 633.3,
          peak_process_memory_bytes: 1024 ** 3,
          peak_gpu_memory_bytes: 512 * 1024 ** 2,
          gpu_energy_wh: 0.012345,
          gpu_energy_measurement: 'NVML power samples integrated with trapezoidal rule',
          gpu_energy_unavailable_reason: null,
        },
      }, {
        experiment_id: 'c'.repeat(32),
        model_id: 'dinov2-model',
        model_name: 'DINOv2 ViT-B/14',
        metrics: {
          duration_seconds: 841.2,
          peak_process_memory_bytes: null,
          peak_gpu_memory_bytes: null,
          gpu_energy_wh: null,
          gpu_energy_measurement: 'unavailable',
          gpu_energy_unavailable_reason: 'NVML unavailable',
        },
      }],
    }
    vi.stubGlobal('fetch', vi.fn().mockImplementation(() => Promise.resolve(
      new Response(JSON.stringify(summary), { status: 200 }),
    )))
    render(<GreenAIPage />)

    expect(await screen.findByText('RESOURCE PROFILE · 2 MODEL RUNS')).toBeInTheDocument()
    expect(screen.getAllByText('1.00 GiB')).toHaveLength(2)
    expect(screen.getAllByText('0.0123 Wh')).toHaveLength(2)
    expect(screen.getByText('NVML unavailable')).toBeInTheDocument()
    expect(screen.getAllByRole('meter').length).toBeGreaterThan(0)
    expect(screen.getAllByText('ACTIVE').length).toBeGreaterThan(0)
  })

  it('runs and displays a repeated per-image inference resource comparison', async () => {
    const benchmark = {
      run_id: 'a'.repeat(32),
      experiment_id: 'b'.repeat(32),
      generated_at: '2026-03-01T12:00:00+00:00',
      manifest_sha256: 'c'.repeat(64),
      sample_sha256: 'd'.repeat(64),
      modality: 'micro',
      sample_count: 24,
      specimen_count: 12,
      sample_policy: 'Round-robin specimen sample.',
      warmup_batches: 1,
      repetitions: 3,
      device: 'Test GPU',
      scientific_note: 'NVML GPU board power; no CO2e.',
      models: [{
        model_id: 'efficientnet-model',
        backbone_id: 'efficientnetv2_s',
        model_name: 'EfficientNetV2-S',
        specimen_macro_f1: 0.927,
        median_duration_seconds: 0.96,
        median_ms_per_image: 40,
        ms_per_image_range: [38, 42],
        median_gpu_energy_wh_per_image: 0.00001,
        gpu_energy_wh_per_image_range: [0.000009, 0.000011],
        energy_measured_repeats: 3,
        peak_process_memory_bytes: 1024 ** 3,
        peak_gpu_memory_bytes: 512 * 1024 ** 2,
        gpu_energy_measurement: 'NVML GPU device-power samples',
        gpu_energy_unavailable_reason: null,
      }],
    }
    const summary = {
      measurements_available: true,
      message: 'Benchmark measurements available.',
      active_model_id: 'efficientnet-model',
      runs: [],
      latest_inference_benchmark: null,
    }
    const jobId = 'e'.repeat(32)
    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/api/environmental/summary')) {
        return Promise.resolve(new Response(JSON.stringify(summary), { status: 200 }))
      }
      if (url.endsWith('/api/environmental/inference-benchmark/run')) {
        return Promise.resolve(new Response(JSON.stringify({ job_id: jobId, status: 'queued' }), { status: 202 }))
      }
      if (url.includes('/api/environmental/inference-benchmark/jobs/')) {
        return Promise.resolve(new Response(JSON.stringify({
          job_id: jobId,
          status: 'completed',
          progress: 1,
          stage: 'completed',
          elapsed_seconds: 1,
          result: benchmark,
        }), { status: 200 }))
      }
      throw new Error(`Unexpected request: ${url}`)
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<GreenAIPage />)

    fireEvent.click(await screen.findByRole('button', { name: 'Measure inference cost' }))

    expect(await screen.findByText('Inference cost per image')).toBeInTheDocument()
    expect(await screen.findByText('40.0 ms/image · 38.0–42.0 range')).toBeInTheDocument()
    expect(screen.getByText('1.00e-5 Wh/image')).toBeInTheDocument()
    expect(screen.getByText('0.927')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith(
      'http://localhost:8000/api/environmental/inference-benchmark/run',
      expect.objectContaining({ method: 'POST' }),
    )
  })
})
