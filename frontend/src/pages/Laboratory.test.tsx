import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { Laboratory } from './Laboratory'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('image laboratory controls', () => {
  it('supports local image selection, zoom, and side-by-side comparison mode', () => {
    vi.stubGlobal('URL', { createObjectURL: vi.fn(() => 'blob:test-image'), revokeObjectURL: vi.fn() })
    render(<MemoryRouter><Laboratory /></MemoryRouter>)
    const firstFile = new File(['image'], 'first.png', { type: 'image/png' })
    fireEvent.change(screen.getByLabelText('Choose primary image'), { target: { files: [firstFile] } })
    expect(screen.getByRole('img', { name: 'Preview of first.png' })).toHaveAttribute('src', 'blob:test-image')
    fireEvent.change(screen.getByRole('combobox', { name: 'Image display mode' }), { target: { value: 'grayscale' } })
    expect(screen.getByRole('img', { name: 'Preview of first.png' })).toHaveStyle({ filter: 'grayscale(1)' })
    fireEvent.click(screen.getByRole('button', { name: 'Zoom in' }))
    expect(screen.getByText('125%')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Compare image' }))
    expect(screen.getByLabelText('Comparison image')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Choose comparison image'), {
      target: { files: [new File(['other'], 'second.png', { type: 'image/png' })] },
    })
    expect(screen.getByRole('img', { name: 'Preview of second.png' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Analyze both' })).toBeEnabled()
  })
})
