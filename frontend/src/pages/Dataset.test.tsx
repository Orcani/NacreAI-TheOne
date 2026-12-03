import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Dataset } from './Dataset'

afterEach(() => vi.unstubAllGlobals())

describe('dataset image catalog', () => {
  it('starts the challenge workbook import when the configured files are available', async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const body = url.endsWith('/api/dataset/challenge/status')
        ? { status: 'not_imported', workbook_available: true, image_root_available: true }
        : url.includes('/api/dataset/images?')
          ? { items: [], total: 0, offset: 0, limit: 24 }
          : { job_id: 'job-123', status: 'queued', stage: 'challenge workbook import' }
      return Promise.resolve(new Response(JSON.stringify(body), { status: init?.method === 'POST' ? 202 : 200 }))
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<MemoryRouter><Dataset summary={null} onSummary={vi.fn()} /></MemoryRouter>)

    const button = await screen.findByRole('button', { name: 'Import workbook' })
    expect(button).toBeEnabled()
    fireEvent.click(button)
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      'http://localhost:8000/api/dataset/challenge/import',
      { method: 'POST' },
    ))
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
    render(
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
