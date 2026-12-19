import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from '../src/App'
import { Modal } from '../src/ui'
import { area, areas, fixture, normal, resources, snapshot, walks } from './fixtures'
import { duration, selected } from '../src/format'
import type { Change, Walk, LensResult, PublicSpace } from '../src/contracts'

// jsdom does not lay out WebGL viewports. Keep the area unsized in component
// tests and cover measured layout, real modal focus, picking and shader output in Playwright.
const pending = new Set<QueryClient>()
const called: string[] = []
const comparisons: Walk[] = []
const assets: Record<string, unknown> = Object.fromEntries(
  Object.entries(resources).map(([p, name]) => [p, fixture(name)]),
)
assets['/api/v1/solar/day-profile'] = { meta: areas.meta, data: { samples: [] } }
assets['/api/v1/shares/resolve'] = snapshot

beforeEach(() => {
  called.length = 0
  comparisons.length = 0
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      disconnect() {}
    },
  )
  Object.assign(HTMLDialogElement.prototype, {
    showModal(this: HTMLDialogElement) {
      this.open = true
    },
    close(this: HTMLDialogElement) {
      this.open = false
    },
  })
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: URL, init: RequestInit) => {
      const path = url.pathname
      called.push(path)
      if (path.endsWith('/routes/compare')) comparisons.push(JSON.parse(String(init.body)))
      if (!assets[path]) throw Error('No fixture for ' + path)
      return Response.json(assets[path])
    }),
  )
})
afterEach(() => {
  onlineManager.setOnline(true)
  for (const client of pending) client.clear()
  pending.clear()
  vi.unstubAllGlobals()
})

function workspace(path = '/route') {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity, gcTime: Infinity } },
  })
  pending.add(client)
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}
const button = (name: string | RegExp) => screen.getByRole('button', { name })
const findButton = (name: string | RegExp) =>
  screen.findByRole('button', { name }, { timeout: 3400 })
const press = (name: string | RegExp) => fireEvent.click(button(name))
const change = (input: HTMLElement, value: string) => fireEvent.change(input, { target: { value } })

describe('HELIOS workspace', () => {
  it('leaves a blank detour editable and restores the previous limit on blur', async () => {
    workspace()
    await screen.findByText('Best found')
    const input = screen.getByLabelText('Extra walking time')
    change(input, '')
    expect(input).toHaveValue(null)
    expect(screen.getByText('Best found')).toBeVisible()
    fireEvent.blur(input)
    expect(input).toHaveValue(3)
    change(input, '0')
    expect(input).toHaveValue(0)
    change(input, '200')
    fireEvent.blur(input)
    expect(input).toHaveValue(15)
    press('Use 25% instead')
    expect(input).toHaveValue(25)
    change(input, '')
    fireEvent.keyDown(input, { key: 'Escape' })
    expect(input).toHaveValue(25)
  })

  it('discards a partial text clock on an offline lock even without a blur event', async () => {
    workspace()
    await screen.findByText('Best found')
    const time = screen.getByLabelText('Departure time') as HTMLInputElement
    const previous = time.value
    fireEvent.focus(time)
    // Emulate a browser that exposes an unsupported time control as plain text.
    time.type = 'text'
    change(time, '08:7')
    expect(time).toHaveAttribute('aria-invalid', 'true')
    act(() => onlineManager.setOnline(false))
    expect(screen.getByLabelText('Departure time')).toBeDisabled()
    expect(screen.getByLabelText('Departure time')).toHaveValue(previous)
    act(() => onlineManager.setOnline(true))
    expect(screen.getByLabelText('Departure time')).toHaveValue(previous)
  })

  it('uses a distinct accessible title for each open dialog', () => {
    render(
      <>
        <Modal title="First" close={vi.fn()}>
          One
        </Modal>
        <Modal title="Second" close={vi.fn()}>
          Two
        </Modal>
      </>,
    )
    const first = screen.getByRole('dialog', { name: 'First' })
    const second = screen.getByRole('dialog', { name: 'Second' })
    expect(first.getAttribute('aria-labelledby')).not.toEqual(
      second.getAttribute('aria-labelledby'),
    )
  })

  it('keeps map picking active when Escape belongs to Help', async () => {
    workspace()
    fireEvent.click(await findButton(/Choose origin/))
    press('Set on map')
    press('Help')
    fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' })
    press('Close')
    expect(button('Cancel selection')).toBeVisible()
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(screen.queryByRole('button', { name: 'Cancel selection' })).toBeNull()
  })

  it('uses minutes and seconds on the same walk card as the headline', async () => {
    workspace()
    await screen.findByText('Best found')
    const chosen = selected(walks.data)!
    const card = screen.getByTitle('View Sunniest route details')
    expect(card).toHaveTextContent(duration(chosen.durationSeconds))
    expect(card).toHaveTextContent(duration(chosen.sunSeconds) + ' sun')
  })

  it('marks the date or optional limit invalid before submitting a Lens request', async () => {
    workspace('/lens')
    const date = await screen.findByLabelText('Date (IST)')
    const limit = screen.getByLabelText('Until (optional)')
    change(limit, '2026-12-29')
    expect(limit).toHaveAttribute('aria-invalid', 'true')
    change(limit, '')
    expect(limit).not.toHaveAttribute('aria-invalid', 'true')
    change(date, '')
    expect(date).toHaveAttribute('aria-invalid', 'true')
    expect(called).not.toContain('/api/v1/lens/estimate')
  })

  it('shows server exposure and the exact recommended path, then applies preference and detour edits', async () => {
    workspace()
    const chosen = selected(walks.data)!
    await screen.findByText('Best found')
    expect(
      screen.getAllByText('+' + duration(chosen.gainedSunSeconds) + ' more sun').length,
    ).toBeGreaterThan(0)
    fireEvent.click(screen.getByTitle('View Sunniest route details'))
    const modal = within(screen.getByRole('dialog'))
    expect(modal.getByText(chosen.id)).toBeVisible()
    expect(modal.getAllByRole('listitem')).toHaveLength(chosen.segments.length)
    press('Close')
    press('Show sun & shade')
    expect(button('Hide segments')).toHaveAttribute('aria-pressed', 'true')
    press('Use 25% instead')
    press('More detour')
    press('Less detour')
    press('Shaded')
    press('Swap endpoints')
    await waitFor(() =>
      expect(comparisons.at(-1)).toMatchObject({
        detour: { unit: 'percent', value: 25 },
        preference: 'shaded',
        origin: area.demo.destination,
      }),
    )
    press('Launch Demo')
    expect(button('Sunniest')).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByLabelText('Extra walking time')).toHaveValue(area.demo.detour.value)
  })

  it('supports keyboard search, explicit walk settings and location consent', async () => {
    const user = userEvent.setup()
    workspace()
    await user.click(await findButton(/Choose origin/))
    await user.type(screen.getByRole('searchbox'), 'Gate No 2')
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: /Gate No 2/ }))
    await user.click(button('Walking settings'))
    change(screen.getByRole('slider', { name: /Walking speed/ }), '1.5')
    change(screen.getByRole('slider', { name: /Distance between/ }), '10')
    await user.click(screen.getByLabelText('Reduce map detail'))
    await user.click(button('Done'))
    await waitFor(() => expect(comparisons.at(-1)).toMatchObject({ speedMps: 1.5, spacingM: 10 }))
    await waitFor(() => expect(button('Share walk')).toBeEnabled())
    await user.click(button('Share walk'))
    const create = await findButton('Create read-only link')
    expect(create).toBeDisabled()
    await user.click(screen.getByLabelText(/Include my selected locations/))
    expect(create).toBeEnabled()
    await user.click(button('Close'))
    expect(called.some((p) => p.includes('scenarios'))).toBe(false)
  })

  it('tracks point comfort and skyline history without mutating the base walk', async () => {
    workspace('/twin')
    fireEvent.click(await findButton('Add demo tower'))
    const study = fixture<Change>('study').data
    const row = (await screen.findByText('Point comfort')).closest('tr')!
    expect(row.cells[1]).toHaveTextContent(study.before.point.comfort.toFixed(1) + '/100')
    expect(row.cells[2]).toHaveTextContent(study.after.point.comfort.toFixed(1) + '/100')
    press('50-storey study')
    expect(screen.getByRole('slider', { name: /Height/ })).toHaveValue('160')
    press('Undo')
    expect(screen.getByRole('slider', { name: /Height/ })).toHaveValue(String(area.parcel.heightM))
    press('Redo')
    press('Remove building')
    expect(screen.queryByText('Skyline impact')).toBeNull()
    expect(area.demo.edits).toHaveLength(0)
  })

  it('preserves the custom reference for fog and cold, then resets study parameters without removing the towers', async () => {
    workspace('/twin')
    fireEvent.click(await findButton('Winterverse'))
    await screen.findByText('24-hour simulation')
    press('Assumptions')
    change(screen.getByLabelText('Reference air (°C)'), '9.5')
    change(screen.getByLabelText('Shelter places'), '1')
    press('Apply settings')
    expect(screen.getByText('Initial occupancy exceeds shelter capacity.')).toBeInTheDocument()
    change(screen.getByLabelText('Shelter places'), '120')
    press('Apply settings')
    press('50-storey study')
    press('Fog only · 9.5 °C')
    expect(button('Fog only · 9.5 °C')).toHaveAttribute('aria-pressed', 'true')
    press('Cold wave')
    expect(button('9.5 °C reference')).toHaveAttribute('aria-pressed', 'false')
    expect(screen.getByText('Scenario').parentElement).toHaveTextContent('2 °C')
    press('Reset study')
    expect(button('15 °C reference')).toHaveAttribute('aria-pressed', 'true')
    expect(button('50-storey study')).toHaveAttribute('aria-pressed', 'true')
    press('Launch Demo')
    fireEvent.click(screen.getByRole('link', { name: 'Twin' }))
    expect(await findButton('Add demo tower')).toBeEnabled()
  })

  it('opens a link without a live walk, serves its frozen report, then explicitly recalculates', async () => {
    workspace('/share#' + 'q'.repeat(43))
    const open = await findButton('Open shared snapshot')
    expect(comparisons).toHaveLength(0)
    fireEvent.click(open)
    await screen.findByText('Read-only snapshot')
    await screen.findByText('24-hour simulation')
    expect(button('Cold wave')).toBeDisabled()
    expect(called).not.toContain('/api/v1/simulation/winterverse')
    expect(comparisons).toHaveLength(0)
    expect(screen.getByText(new RegExp(normal.data.modelVersion))).toHaveTextContent(
      'Saved snapshot',
    )
    press('Recalculate with current conditions')
    await waitFor(() => expect(called).toContain('/api/v1/simulation/winterverse'))
    expect(comparisons).toHaveLength(1)
    expect(button('Cold wave')).toBeEnabled()
  })

  it('navigates per-hour, whole-day and weather-only views without changing the walk time', async () => {
    workspace('/twin')
    fireEvent.click(await findButton('Winterverse'))
    fireEvent.click(await findButton('Explore hourly effects'))
    const dialog = within(screen.getByRole('dialog'))
    change(dialog.getByLabelText('Hourly measure'), 'delayMinutes')
    change(dialog.getByLabelText(/Simulation hour/), '23')
    expect(dialog.getByLabelText(/Simulation hour/)).toHaveAttribute(
      'aria-valuetext',
      expect.stringContaining('7:00 AM IST'),
    )
    press('Hour 24')
    expect(dialog.getByText(/hourly values/)).toHaveTextContent('7:00 AM IST')
    press('All hours')
    const table = within(dialog.getByRole('region', { name: 'Simulation values by run' }))
    expect(table.getAllByRole('row')).toHaveLength(25)
    press('24 h totals')
    expect(table.getByText('24-hour totals and peaks')).toBeVisible()
    press('Back to Twin')
    expect(screen.getByLabelText('Local time')).toHaveValue('480')
    press('Comfort map')
    expect(await screen.findByLabelText('Heatmap layer')).toHaveValue('comfort')
  })

  it('explores public spaces, changes the heatmap layer, and routes to the selected outdoor point', async () => {
    workspace('/thermal')
    const layer = await screen.findByLabelText('Heatmap layer')
    change(layer, 'daily')
    expect(layer).toHaveValue('daily')
    change(screen.getByLabelText('Rank public spaces'), 'daily')
    const space = fixture<{ places: PublicSpace[] }>('discover').data.places[0]!
    const item = await screen.findByText(space.name)
    fireEvent.click(item)
    await screen.findByText('Sun in next 30 min')
    press('Walk to this spot')
    await waitFor(() => expect(comparisons.at(-1)?.destination).toEqual(space.point))
    expect(screen.getByText('Plan your walk')).toBeVisible()
  })

  it('keeps the calibrated photograph on device, reconstructs the selected time and drops Lens on a time change', async () => {
    workspace('/lens')
    fireEvent.click(await findButton('Photo'))
    press('Load synthetic example')
    press('Edit points')
    const overlay = screen.getByRole('dialog')
    const marks = Array.from(
      overlay.querySelectorAll('[data-mark]'),
      (el) => el.getAttribute('transform')?.split(' rotate')[0],
    )
    expect(marks.length).toBeGreaterThanOrEqual(8)
    press('Rotate right')
    press('Zoom into photo')
    press('Pan')
    press('Reset photo view')
    expect(
      Array.from(
        overlay.querySelectorAll('[data-mark]'),
        (el) => el.getAttribute('transform')?.split(' rotate')[0],
      ),
    ).toEqual(marks)
    press('Use calibration')
    press('Estimate time')
    fireEvent.click(await findButton('Reconstruct in Twin'))
    await screen.findByText('Reconstructed shadow')
    const sent = vi.mocked(fetch).mock.calls.find(([url]) => String(url).endsWith('/lens/estimate'))
    expect(String(sent?.[1]?.body)).toContain('calibration')
    expect(String(sent?.[1]?.body)).not.toMatch(/image|base64|blob:|\.svg/)
    const time = fixture<LensResult>('lens').data.candidates[0]!.time
    await waitFor(() => expect(comparisons.at(-1)?.departure).toBe(time))
    press('Next hour')
    expect(screen.queryByText('Reconstructed shadow')).toBeNull()
  })

  it('reports real calculation provenance and lets the keyboard user change time, layers and map controls', async () => {
    workspace()
    await screen.findByText('Best found')
    press(/Calculation details/)
    const dialog = screen.getByRole('dialog')
    expect(dialog).toHaveTextContent(areas.meta.datasetVersion)
    expect(dialog).toHaveTextContent(walks.meta.modelVersion)
    press('Close')
    press('Map layers')
    fireEvent.click(screen.getByLabelText('Ground shadows'))
    press('Done')
    press('Orbit left')
    press('Orbit right')
    press('Face north')
    press('Switch to 2D')
    expect(screen.queryByRole('button', { name: 'Orbit left' })).toBeNull()
    press('Switch to 3D')
    press('Fit walk and reset camera')
    press('Fullscreen map')
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(button('Fullscreen map')).toBeInTheDocument()
    press('Previous hour')
    expect(screen.getByLabelText('Local time')).toHaveValue('420')
    change(screen.getByLabelText('Playback speed'), '5')
    press('Play sunlight')
    await waitFor(() => expect(screen.getByLabelText('Local time')).not.toHaveValue('420'))
    press('Pause playback')
    change(screen.getByLabelText('Local time'), '480')
    press('Help')
    press('Plan a walk')
    expect(screen.getByLabelText('Local time')).toHaveValue('480')
  })

  it('surfaces a lost connection and retries the neighbourhood without reloading the app', async () => {
    vi.mocked(fetch).mockRejectedValueOnce(Error('offline'))
    workspace()
    expect(await screen.findByRole('alert')).toHaveTextContent('Cannot reach HELIOS')
    press('Retry')
    expect(await screen.findByText('Plan your walk')).toBeVisible()
  })
})
