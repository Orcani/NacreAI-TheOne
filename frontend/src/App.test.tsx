import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { Overview } from './pages/Overview'

describe('overview empty state', () => {
  it('does not present invented dataset metrics', () => {
    render(<MemoryRouter><Overview summary={null} error={null} /></MemoryRouter>)
    expect(screen.getByText('Your dataset starts here')).toBeInTheDocument()
    expect(screen.getAllByText('—')).toHaveLength(3)
  })

  it('subtly tilts the hero mark with pointer movement and resets on leave', () => {
    render(<MemoryRouter><Overview summary={null} error={null} /></MemoryRouter>)
    const hero = screen.getByRole('heading', { name: /Read the structure behind the shimmer/ }).closest('section')
    if (!hero) throw new Error('Overview hero section was not rendered')
    vi.spyOn(hero, 'getBoundingClientRect').mockReturnValue({
      x: 0, y: 0, left: 0, top: 0, right: 400, bottom: 300, width: 400, height: 300, toJSON: () => ({}),
    })

    fireEvent(hero, new MouseEvent('pointermove', { bubbles: true, clientX: 400, clientY: 0 }))
    expect(hero.style.getPropertyValue('--hero-tilt-x')).toBe('4deg')
    expect(hero.style.getPropertyValue('--hero-tilt-y')).toBe('4deg')

    fireEvent.pointerLeave(hero)
    expect(hero.style.getPropertyValue('--hero-tilt-x')).toBe('0deg')
    expect(hero.style.getPropertyValue('--hero-tilt-y')).toBe('0deg')
  })
})

