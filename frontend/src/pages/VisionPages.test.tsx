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
      'http://localhost:8000/api/explainability/latest/images/' + 'b'.repeat(32) + '/0',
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
})
