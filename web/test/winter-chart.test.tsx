import { useState } from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import Chart, { type ChartSelection } from '../src/winter/Chart'
import { cold, normal } from './fixtures'

function Study({ compact = false, noEdits = false }) {
  const [selection, select] = useState<ChartSelection>({
    metric: 'heatDemandKwh',
    hour: 0,
    view: 'runs',
  })
  return (
    <Chart
      report={noEdits ? normal.data : cold.data}
      selection={selection}
      select={select}
      compact={compact}
    />
  )
}

const selectView = (name: string) => fireEvent.click(screen.getByRole('button', { name }))
const measure = (value: string) =>
  fireEvent.change(screen.getByLabelText('Hourly measure'), { target: { value } })

describe('Hourly skyline comparison', () => {
  it('selects the tapped bar and ignores pointer events while the plot has no width', () => {
    render(<Study />)
    selectView('Skyline change')
    const plot = screen.getByRole('img').parentElement!
    const slider = screen.getByRole('slider')
    const bounds = vi
      .spyOn(plot, 'getBoundingClientRect')
      .mockReturnValue(new DOMRect(5, 0, 240, 100))
    fireEvent.pointerDown(plot, { clientX: 15 })
    expect(slider).toHaveValue('1')
    fireEvent.pointerDown(plot, { clientX: 245 })
    expect(slider).toHaveValue('23')
    bounds.mockReturnValue(new DOMRect())
    fireEvent.pointerDown(plot, { clientX: 0 })
    expect(slider).toHaveValue('23')
    bounds.mockRestore()
  })

  it('isolates the edits under the same weather and preserves the selected hour and measure', () => {
    render(<Study />)
    const slider = screen.getByRole('slider')
    expect(slider).toHaveAttribute('aria-valuetext', expect.stringContaining('1,329.21 kWh heat'))
    selectView('Skyline change')
    expect(screen.getByRole('button', { name: 'Skyline change' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    expect(slider).toHaveAttribute('aria-valuetext', expect.stringContaining('+0.17 kWh heat'))
    expect(screen.getByRole('img')).toHaveAccessibleName(/skyline change.*heat demand/i)
    measure('solarGainKwh')
    expect(slider).toHaveAttribute('aria-valuetext', expect.stringContaining('−0.17 kWh heat'))
    measure('facadeSunPct')
    expect(slider).toHaveAttribute(
      'aria-valuetext',
      expect.stringContaining('−0.21 percentage points'),
    )
    fireEvent.change(slider, { target: { value: '23' } })
    expect(slider).toHaveAttribute('aria-valuetext', expect.stringContaining('7:00 AM IST'))
    selectView('All runs')
    expect(slider).toHaveValue('23')
    expect(screen.getByLabelText('Hourly measure')).toHaveValue('facadeSunPct')
    expect(slider).toHaveAttribute('aria-valuetext', expect.stringContaining('2.69 %'))
  })

  it('keeps a zero-impact day legible and distinguishes small expected flows', () => {
    const { rerender } = render(<Study compact noEdits />)
    selectView('Skyline change')
    expect(screen.getByText(/No skyline change over 24 hours/)).toBeVisible()
    expect(screen.getByRole('img')).toHaveAccessibleName(/no skyline change/i)
    expect(screen.getByRole('img').outerHTML).not.toMatch(/NaN|Infinity/)
    rerender(<Study compact />)
    measure('requests')
    expect(screen.queryByText(/No skyline change over 24 hours/)).toBeNull()
    fireEvent.change(screen.getByRole('slider'), { target: { value: '1' } })
    expect(screen.getByRole('slider')).toHaveAttribute(
      'aria-valuetext',
      expect.stringContaining('+<0.01 people'),
    )
  })
})
