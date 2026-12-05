import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Dataset } from './Dataset'

afterEach(() => vi.unstubAllGlobals())

describe('dataset image catalog', () => {
  it('starts the challenge annotation import when the configured files are available', async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const body = url.endsWith('/api/dataset/challenge/status')
        ? { status: 'not_imported', annotations_available: true, image_root_available: true }
        : url.includes('/api/dataset/images?')
          ? { items: [], total: 0, offset: 0, limit: 24 }
          : { job_id: 'job-123', status: 'queued', stage: 'challenge annotation import' }
      return Promise.resolve(new Response(JSON.stringify(body), { status: init?.method === 'POST' ? 202 : 200 }))
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<MemoryRouter><Dataset summary={null} onSummary={vi.fn()} /></MemoryRouter>)

    expect(await screen.findByText(/By default, the audit scans data\/raw\/DataChallenge_Nacre\/dataset_etudiants/)).toBeInTheDocument()
    const button = await screen.findByRole('button', { name: 'Import annotations' })
    expect(button).toBeEnabled()
    fireEvent.click(button)
    expect(await screen.findByRole('progressbar', { name: 'Annotation import' })).toBeInTheDocument()
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      'http://localhost:8000/api/dataset/challenge/import',
      { method: 'POST' },
    ))
  })

  it('shows progress while the dataset audit runs', async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const body = url.endsWith('/api/dataset/challenge/status')
        ? { status: 'not_imported', annotations_available: true, image_root_available: true }
        : url.includes('/api/dataset/images?')
          ? { items: [], total: 0, offset: 0, limit: 24 }
          : { job_id: 'audit-123', status: 'queued', stage: 'dataset audit' }
      return Promise.resolve(new Response(JSON.stringify(body), { status: init?.method === 'POST' ? 202 : 200 }))
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<MemoryRouter><Dataset summary={null} onSummary={vi.fn()} /></MemoryRouter>)

    fireEvent.click(await screen.findByRole('button', { name: 'Run local audit' }))

    expect(await screen.findByRole('progressbar', { name: 'Dataset audit' })).toBeInTheDocument()
  })

  it('loads images from the API and exposes a direct laboratory action', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      items: [{
        image_id: 'a'.repeat(16),
        relative_path: 'specimen/photo.png',
        format: 'PNG',
        width: 120,
        height: 80,
        size_bytes: 4096,
        duplicate_of: null,
        near_duplicate_of: null,
        near_duplicate_hamming_distance: null,
      }],
      total: 1,
      offset: 0,
      limit: 24,
    }), { status: 200 })))
    const { container } = render(
      <MemoryRouter>
        <Dataset
          summary={{ image_count: 1, specimen_count: 0, class_count: 0, annotations_status: 'not_configured' }}
          onSummary={vi.fn()}
        />
      </MemoryRouter>,
    )

    expect(await screen.findByText('specimen/photo.png')).toBeInTheDocument()
    expect(screen.getByText('120 × 80 · 0.00 MB')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open specimen/photo.png in image laboratory' })).toHaveAttribute(
      'href',
      '/laboratory?image=aaaaaaaaaaaaaaaa',
    )
    expect(container.querySelector('.image-thumb img')).toHaveAttribute(
      'src',
      'http://localhost:8000/api/dataset/images/aaaaaaaaaaaaaaaa/thumbnail',
    )
  })

  it('debounces filename search and supports duplicate-only filtering', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      items: [], total: 0, offset: 0, limit: 24,
    }), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    render(<MemoryRouter><Dataset summary={null} onSummary={vi.fn()} /></MemoryRouter>)
    fireEvent.change(screen.getByRole('textbox', { name: 'Search images' }), { target: { value: 'sample' } })
    fireEvent.click(screen.getByRole('checkbox', { name: 'Show duplicate candidates' }))
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('duplicates_only=true'),
      undefined,
    ))
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('q=sample'), undefined))
  })
})
