import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Experiments } from './Experiments'

afterEach(() => vi.unstubAllGlobals())

describe('saved experiments', () => {
  it('keeps the benchmark empty until real runs are returned', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 }),
    ))
    render(<Experiments benchmark />)
    expect(await screen.findByText('No experiments recorded')).toBeInTheDocument()
    expect(screen.queryByText(/0\.000/)).not.toBeInTheDocument()
  })

  it('renders metrics from a saved experiment response', async () => {
    const record = {
      experiment_id: 'a'.repeat(32),
      created_at: '2026-01-01T00:00:00Z',
      feature_family: 'color',
      modality_filter: 'micro',
      image_count: 8,
      specimen_count: 4,
      models: ['svm_linear'],
    }
    const result = {
      ...record,
      seed: 42,
      feature_count: 63,
      manifest_sha256: 'b'.repeat(64),
      cross_validation: {
        status: 'complete',
        method: 'StratifiedGroupKFold',
        requested_folds: 3,
        fold_count: 3,
        specimen_overlap_count: 0,
      },
      split: {
        method: 'GroupShuffleSplit',
        test_size: 0.25,
        train_specimen_count: 3,
        test_specimen_count: 1,
        specimen_overlap_count: 0,
      },
      models: {
        svm_linear: {
          elapsed_seconds: 0.1,
          image_level: { accuracy: 1, macro_f1: 1, balanced_accuracy: 1 },
          specimen_level: { accuracy: 1, macro_f1: 1, balanced_accuracy: 1 },
          cross_validation: {
            status: 'complete',
            specimen_level: { accuracy: 1, macro_f1: 1, balanced_accuracy: 1 },
          },
        },
      },
      scientific_note: 'Synthetic unit-test result only.',
    }
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ items: [record], total: 1 }), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify(result), { status: 200 })))
    render(<Experiments benchmark />)
    expect(await screen.findByText('COLOR · MICRO · 1 MODELS')).toBeInTheDocument()
    expect(await screen.findByRole('row', { name: /svm linear/i })).toHaveTextContent('1.000')
    expect(screen.getByText('GroupShuffleSplit')).toBeInTheDocument()
  })
})
