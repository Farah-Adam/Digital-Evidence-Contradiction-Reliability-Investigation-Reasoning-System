import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { StatusBadge } from './StatusBadge'

describe('StatusBadge', () => {
  it('always renders a visible text label, not colour alone', () => {
    render(<StatusBadge tone="critical" label="Unavailable" />)
    expect(screen.getByText('Unavailable')).toBeVisible()
  })

  it('hides the decorative icon from assistive technology', () => {
    const { container } = render(<StatusBadge tone="ok" label="Online" />)
    expect(container.querySelector('[aria-hidden="true"]')).not.toBeNull()
  })
})
