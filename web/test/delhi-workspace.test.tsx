import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../src/App'
import type { Area, Envelope, Snapshot, Walk } from '../src/contracts'
import { area, areas, fixture, resources, snapshot } from './fixtures'
import { city, cityRoute, dwarka, sparse } from './delhiFixtures'

const assets: Record<string, Envelope<unknown>> = Object.fromEntries(
  Object.entries(resources).map(([path, name]) => [path, fixture(name)]),
)
assets['/api/v1/solar/day-profile'] = { meta: areas.meta, data: { samples: [] } }
const selected: Record<string, Area> = { [dwarka.areaId]: dwarka, [sparse.areaId]: sparse }
const meta = (version: string) => ({ ...areas.meta, datasetVersion: version })
const requestError = (message: string) => Response.json({ error: { message } }, { status: 422 })
const reply = (data: unknown, version = city.version) =>
  Response.json({ data, meta: meta(version) })
const stored: Envelope<Snapshot> = {
  meta: meta(dwarka.datasetVersion),
  data: {
    ...snapshot.data,
    datasetVersion: dwarka.datasetVersion,
    scenario: {
      ...snapshot.data.scenario,
      walk: dwarka.demo,
      point: dwarka.inspection,
      layer: 'route',
      camera: { ...snapshot.data.scenario.camera, center: dwarka.center },
    },
  },
}
type ActualRequest = {
  path: string
  areaId: string | null
  body: Partial<Walk> & { scene?: Walk; walk?: Walk }
  signal: AbortSignal
}
const requests: ActualRequest[] = []
let intercept: ((req: ActualRequest) => Response | Promise<Response> | undefined) | undefined
let client: QueryClient

beforeEach(() => {
  requests.length = 0
  intercept = undefined
  client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity, gcTime: Infinity } },
  })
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
    vi.fn(async (url: URL, opts: RequestInit) => {
      const path = url.pathname
      const areaId = url.searchParams.get('areaId')
      const body: ActualRequest['body'] = opts.body ? JSON.parse(String(opts.body)) : {}
      const request = { path, areaId, body, signal: opts.signal! }
      // Record only the path and area selector when an operation uses a capability.
      if (!path.includes('/shares/') && !path.includes('/scenarios')) requests.push(request)
      const custom = intercept?.(request)
      if (custom) return custom
      if (path.endsWith('/geography/delhi')) return reply(city)
      if (path.endsWith('/routes/delhi')) return reply(cityRoute)
      if (path.endsWith('/shares/resolve')) return Response.json(stored)
      const selectedArea = areaId ? selected[areaId] : undefined
      if (path.endsWith('/locations') && areaId)
        return selectedArea
          ? reply({ areas: [selectedArea] }, selectedArea.datasetVersion)
          : requestError('Outside this test area.')
      const version =
        selectedArea?.datasetVersion ??
        body.scene?.datasetVersion ??
        body.walk?.datasetVersion ??
        body.datasetVersion
      if (assets[path]) return reply(assets[path].data, version ?? area.datasetVersion)
      return requestError('Unknown operation.')
    }),
  )
})

afterEach(() => {
  onlineManager.setOnline(true)
  client.clear()
  vi.unstubAllGlobals()
})

function workspace(path = '/route') {
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}
const button = (name: string | RegExp) => screen.getByRole('button', { name })
const press = (name: string | RegExp) => fireEvent.click(button(name))
const modal = () => within(screen.getByRole('dialog'))
const choose = (name: string | RegExp) => fireEvent.click(modal().getByRole('button', { name }))
const requested = (path: string) => requests.filter((r) => r.path.endsWith(path))
const type = (value: string) =>
  fireEvent.change(modal().getByRole('searchbox'), { target: { value } })
async function discover() {
  fireEvent.click(await screen.findByRole('button', { name: /Search Delhi and nearby places/ }))
  await screen.findByRole('searchbox', { name: 'Search all of Delhi' })
}
async function openArea(name: RegExp) {
  await discover()
  choose(name)
  choose('Open neighbourhood')
}

describe('Delhi workspace', () => {
  it('keeps city lookup on demand, selects a neighbourhood, recalculates locally and resets to CP', async () => {
    workspace()
    await screen.findByText('Best found')
    expect(requested('/geography/delhi')).toHaveLength(0)
    await discover()
    const before = requests.length
    type('dwarka')
    expect(modal().getByText('2 results')).toBeVisible()
    fireEvent.keyDown(modal().getByRole('searchbox'), { key: 'Enter' })
    expect(requests).toHaveLength(before)
    choose('Open neighbourhood')
    await screen.findByRole('heading', { name: 'Dwarka' })
    expect(screen.getByText(dwarka.coverageNote!)).toBeVisible()
    for (const path of ['/locations', '/geography/network', '/geography/buildings']) {
      expect(requested(path).map((r) => r.areaId)).toEqual([null, dwarka.areaId])
    }
    await waitFor(() =>
      expect(requested('/routes/compare').at(-1)?.body.areaId).toBe(dwarka.areaId),
    )
    expect(requested('/solar/position').at(-1)?.body.datasetVersion).toBe(dwarka.datasetVersion)
    fireEvent.click(screen.getByRole('link', { name: 'Route' }))
    press('Winter Walk')
    await waitFor(() =>
      expect(requested('/routes/compare').at(-1)?.body).toMatchObject({
        areaId: dwarka.areaId,
        winterWalk: { weatherScenario: 'clear' },
      }),
    )
    press('Launch Demo')
    await screen.findByText('Best found')
    expect(button(/Search Delhi and nearby/)).toHaveTextContent('Connaught Place')
    expect(button(/Choose origin/)).toHaveTextContent('Rajiv Chowk')
    expect(requested('/locations')).toHaveLength(2)
  })

  it('leaves the map, sun, skyline and thermal controls available without inventing a route', async () => {
    workspace()
    await openArea(/^Rohini/)
    await screen.findByRole('heading', { name: 'Rohini' })
    expect(screen.getByText(sparse.coverageNote!)).toBeVisible()
    await screen.findByText('Sun position')
    expect(screen.queryByText('Walk here')).toBeNull()
    fireEvent.click(screen.getByRole('link', { name: 'Twin' }))
    press('Add demo tower')
    await waitFor(() =>
      expect(requested('/thermal/point').at(-1)?.body.scene?.edits).toHaveLength(1),
    )
    expect(screen.queryByText('Winterverse')).toBeNull()
    fireEvent.click(screen.getByRole('link', { name: 'Thermal' }))
    await screen.findByText('Sunlit places')
    await waitFor(() =>
      expect(requested('/thermal/grid').at(-1)?.body.scene?.areaId).toBe(sparse.areaId),
    )
    fireEvent.click(screen.getByRole('link', { name: 'Route' }))
    expect(screen.getByText('Local walks unavailable')).toBeVisible()
    expect(screen.queryByText('Comparing walks…')).toBeNull()
    expect(screen.queryByText('Winter Walk')).toBeNull()
    for (const path of ['/routes/compare', '/simulation/compare', '/simulation/winterverse']) {
      expect(requested(path).some((r) => (r.body.walk ?? r.body).areaId === sparse.areaId)).toBe(
        false,
      )
    }
  })

  it('shows mapped distance, estimated time and path gaps only after an explicit city request', async () => {
    workspace()
    await discover()
    choose('City walk')
    choose(/Change city walk start/)
    choose(/^Dwarka suburb/)
    choose(/^Rohini/)
    expect(requested('/routes/delhi')).toHaveLength(0)
    choose('Find city walk')
    await screen.findByText('23.75 km')
    expect(modal().getByText(/about 5 h/)).toBeVisible()
    expect(modal().getByText(/15 m from A and ends 24 m from B/)).toBeVisible()
    expect(document.querySelector('.city-line')).not.toBeNull()
    expect(requested('/routes/delhi')[0]?.body).toEqual({
      origin: cityRoute.line[0],
      destination: cityRoute.line.at(-1),
      speedMps: area.demo.speedMps,
    })
    choose('Swap city walk endpoints')
    expect(document.querySelector('.city-line')).toBeNull()
    expect(modal().queryByText('23.75 km')).toBeNull()
    intercept = ({ path }) =>
      path.endsWith('routes/delhi') ? requestError('No continuous path here.') : undefined
    choose('Find city walk')
    await screen.findByText('No continuous path here.')
    expect(requested('/routes/delhi')[1]?.body.origin).toEqual(cityRoute.line.at(-1))
    expect(requested('/locations')).toHaveLength(1)
  })

  it('allows a keyboard pin, reports a rejected area and leaves the active map unchanged on dismissal', async () => {
    workspace()
    await discover()
    const map = modal().getByRole('button', { name: 'Pick a point on the Delhi map' })
    expect(modal().getByRole('button', { name: 'Zoom out of Delhi' })).toBeDisabled()
    fireEvent.keyDown(map, { key: '+' })
    fireEvent.keyDown(map, { key: 'ArrowRight' })
    fireEvent.click(map)
    expect(modal().getByRole('button', { name: 'Zoom out of Delhi' })).toBeEnabled()
    choose('Open neighbourhood')
    await screen.findByText('Outside this test area.')
    expect(requested('/locations')[1]?.areaId).toMatch(/^delhi-\d{5}-\d{5}$/)
    choose('Close')
    expect(button(/Search Delhi and nearby/)).toHaveTextContent('Connaught Place')
  })

  it('cancels a pending area read on close and ignores a delayed success', async () => {
    let finish!: (response: Response) => void
    intercept = ({ path, areaId }) =>
      path.endsWith('locations') && areaId
        ? new Promise<Response>((resolve) => {
            finish = resolve
          })
        : undefined
    workspace()
    await openArea(/^Dwarka suburb/)
    const request = requested('/locations').at(-1)!
    choose('Close')
    expect(request.signal.aborted).toBe(true)
    await act(async () => finish(reply({ areas: [dwarka] }, dwarka.datasetVersion)))
    expect(button(/Search Delhi and nearby/)).toHaveTextContent('Connaught Place')
  })

  it('keeps nearby search working when the city dataset is unavailable and offline', async () => {
    workspace()
    intercept = ({ path }) =>
      path.endsWith('/geography/delhi') ? requestError('Map unavailable.') : undefined
    fireEvent.click(await screen.findByRole('button', { name: /Search Delhi and nearby/ }))
    await screen.findByText('Map unavailable.')
    intercept = undefined
    choose('Retry')
    await screen.findByText('Popular areas')
    act(() => onlineManager.setOnline(false))
    await screen.findByText(/Reconnect to explore Delhi/)
    choose('Nearby')
    type('Palika Park')
    expect(modal().getByRole('button', { name: /Palika Park/ })).toBeVisible()
    expect(modal().queryByRole('button', { name: /Walk to Palika/ })).toBeNull()
    act(() => onlineManager.setOnline(true))
  })

  it('opens a shared study in its own map and asks for location consent before sharing the suggested walk', async () => {
    workspace('/saved')
    fireEvent.click(await screen.findByRole('button', { name: 'Open shared snapshot' }))
    fireEvent.change(modal().getByLabelText('Share code or link'), {
      target: { value: 'x'.repeat(43) },
    })
    choose('Open shared snapshot')
    await screen.findByText('Read-only snapshot')
    expect(button(/Search Delhi and nearby/)).toHaveTextContent('Dwarka')
    expect(requested('/locations').at(-1)?.areaId).toBe(dwarka.areaId)
    press('Recalculate with current conditions')
    await waitFor(() => expect(button('Share walk')).toBeEnabled())
    press('Share walk')
    const create = await screen.findByRole('button', { name: 'Create read-only link' })
    expect(create).toBeDisabled()
    fireEvent.click(modal().getByLabelText(/Include my selected locations/))
    expect(create).toBeEnabled()
  })
})
