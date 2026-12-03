import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { Shell } from './Shell'

describe('workspace navigation', () => {
  it('opens the quick navigator with Ctrl+K and navigates to a selected page', () => {
    render(<MemoryRouter initialEntries={['/']}><Shell backend="online"><div>Workspace content</div></Shell></MemoryRouter>)
    fireEvent.keyDown(window, { key: 'k', ctrlKey: true })
    expect(screen.getByRole('dialog', { name: 'Quick navigation' })).toBeInTheDocument()
    fireEvent.change(screen.getByRole('textbox', { name: 'Search pages' }), { target: { value: 'image laboratory' } })
    fireEvent.click(screen.getByRole('option', { name: /Image laboratory/ }))
    expect(screen.queryByRole('dialog', { name: 'Quick navigation' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Image laboratory' })).toHaveAttribute('aria-current', 'page')
  })
})
