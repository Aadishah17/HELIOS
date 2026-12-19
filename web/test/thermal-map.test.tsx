import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { expect, it } from 'vitest'
import type { PublicSpace } from '../src/contracts'
import Thermal from '../src/components/Thermal'
import { DataContext, type Queries } from '../src/data'
import { duration } from '../src/format'
import { flatProjector, visibleRoutes, type Project } from '../src/map/geometry'
import Overlay from '../src/map/Overlay'
import { spacePins } from '../src/map/spacePins'
import { makeSpace, SpaceContext } from '../src/state'
import { area, fixture, snapshot, walks } from './fixtures'

const places = fixture<{ places: PublicSpace[] }>('discover').data.places
const { project } = flatProjector(snapshot.data.scenario.camera, 1060, 800)

function thermal(projection: Project = project) {
  const store = makeSpace(area)
  const frame = (results: PublicSpace[]) => {
    const data = {
      page: 'thermal',
      walk: area.demo,
      comparison: walks.data,
      grid: {},
      ground: {},
      change: {},
      discovery: { data: { data: { places: results } } },
    } as Queries
    return (
      <MemoryRouter>
        <SpaceContext.Provider value={store}>
          <DataContext.Provider value={data}>
            <Thermal />
            <Overlay project={projection} width={1060} height={800} />
          </DataContext.Provider>
        </SpaceContext.Provider>
      </MemoryRouter>
    )
  }
  const view = render(frame(places))
  return { store, view, refresh: (results: PublicSpace[]) => view.rerender(frame(results)) }
}

it('explains equal exposure ranks and shows the other time window for both sort orders', () => {
  const { view } = thermal()
  const result = within(view.container.querySelector<HTMLElement>('.space-list li')!)
  expect(result.getByText(places[0]!.name)).toBeVisible()
  expect(screen.getByText(/Ties use daily sun/)).toBeVisible()
  expect(result.getByText(/560 min today/)).toBeVisible()
  fireEvent.change(screen.getByLabelText('Rank public spaces'), { target: { value: 'daily' } })
  expect(screen.getByText(/Ties use the next 30 min/)).toBeVisible()
  expect(result.getByText(/30 min ahead/)).toBeVisible()
})

it('keeps close ranks clickable without changing their inspection coordinates', () => {
  const { store } = thermal(() => ({ x: 500, y: 320 }))
  const pins = screen.getAllByRole('button', { name: /Inspect Rajiv/ })
  expect(pins.length).toBeGreaterThanOrEqual(7)
  const positions = pins.map((pin) => pin.style.translate.split(' ').map(parseFloat))
  for (const [i, [x, y]] of positions.entries()) {
    for (const [a, b] of positions.slice(i + 1)) {
      expect(Math.hypot(x! - a!, y! - b!)).toBeGreaterThanOrEqual(36)
    }
  }
  const pin = screen.getByRole('button', { name: /^4\. Inspect/ })
  fireEvent.click(pin)
  expect(store.getState().point).toEqual(places[3]!.point)
  expect(pin).toHaveAttribute('aria-current', 'location')
  const choice = screen.getByText(places[3]!.name)
  expect(choice.closest('button')).toHaveAttribute('aria-current', 'location')
  expect(choice.closest('li')).toHaveTextContent('Walk to this spot')
})

it('keeps the walk action available when the selected place falls out of the top ten', () => {
  const { refresh } = thermal()
  fireEvent.click(screen.getByText(places[0]!.name))
  refresh(places.slice(1))
  expect(screen.getByText(places[1]!.name).closest('li')).toHaveTextContent('Walk to this spot')
})

it('uses the same whole-second travel times in the route overlay as the panel', () => {
  const { view } = thermal()
  const map = view.container.querySelector('.map-overlay')!
  for (const r of visibleRoutes(walks.data))
    expect(map).toHaveTextContent(duration(r.durationSeconds))
})

it('groups close benches on compact maps and promotes the selected rank without moving the anchor', () => {
  const close = places.slice(0, 7)
  const center = { x: 145, y: 142 }
  const result = spacePins(close, close[5]!.id, () => center, 320, 318, [], [])
  expect(result).toHaveLength(1)
  expect(result[0]).toMatchObject({ rank: 6, nearby: 6, anchor: center })
  expect(spacePins(close, undefined, () => ({ x: -30, y: 200 }), 320, 318, [], [])).toEqual([])
})

it('marks the height of the active virtual tower and respects the labels switch', () => {
  const store = makeSpace(area)
  const edits = [area.parcel, { ...area.parcel, id: 'second', heightM: 160 }]
  const data = { page: 'twin', walk: { ...area.demo, edits } } as Queries
  store.getState().set({ activeEdit: 'second' })
  const frame = () => (
    <SpaceContext.Provider value={store}>
      <DataContext.Provider value={data}>
        <Overlay
          project={project}
          width={1060}
          height={800}
          projectRoof={() => ({ x: 500, y: 340 })}
        />
      </DataContext.Provider>
    </SpaceContext.Provider>
  )
  const view = render(frame())
  expect(screen.getByText('160 m')).toBeVisible()
  view.unmount()
  store.getState().set({ layers: { ...store.getState().layers, labels: false } })
  render(frame())
  expect(screen.queryByText('160 m')).toBeNull()
})
