import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import type { Coord, PublicSpace } from '../src/contracts'
import { DataContext, type Queries } from '../src/data'
import { flatProjector, visibleRoutes } from '../src/map/geometry'
import Overlay from '../src/map/Overlay'
import { makeSpace, SpaceContext } from '../src/state'
import { area, fixture, snapshot, walks } from './fixtures'

const data = { page: 'route', walk: area.demo, comparison: walks.data } as Queries
const routes = visibleRoutes(walks.data)
const { project } = flatProjector(snapshot.data.scenario.camera, 1060, 800)

it('projects each vertex once for strokes, labels and exposure, including after a pan', () => {
  const store = makeSpace(area)
  const state = store.getState()
  state.set({ layers: { ...state.layers, exposure: true } })
  let offset = 0
  const camera = vi.fn((point: Coord) => {
    const p = project(point)
    return { x: p.x + offset, y: p.y }
  })
  const frame = () => (
    <SpaceContext.Provider value={store}>
      <DataContext.Provider value={data}>
        <Overlay project={camera} width={1060} height={800} />
      </DataContext.Provider>
    </SpaceContext.Provider>
  )
  const { container, rerender } = render(frame())
  const count = routes.reduce((n, route) => n + route.geometry.coordinates.length, 2)
  for (const shift of [0, 29]) {
    if (shift) {
      offset = shift
      camera.mockClear()
      rerender(frame())
    }
    expect(camera).toHaveBeenCalledTimes(count)
    for (const route of routes) {
      const group = container.querySelector(`[data-route-id="${route.id}"]`)!
      const pixels = route.geometry.coordinates.map((coord) => {
        const p = project(coord)
        return (p.x + shift).toFixed(1) + ',' + p.y.toFixed(1)
      })
      const paths = Array.from(group.querySelectorAll('path'))
      expect(paths[0]).toHaveAttribute('d', 'M' + pixels.join('L'))
      const starts = route.segments.flatMap((s, i, list) =>
        s.state === list[i - 1]?.state ? [] : [i],
      )
      const runs = paths.slice(3)
      expect(runs).toHaveLength(starts.length)
      starts.forEach((start, i) => {
        const end = starts[i + 1] ?? route.segments.length
        expect(runs[i]).toHaveAttribute('d', 'M' + pixels.slice(start, end + 1).join('L'))
        expect(runs[i]).toHaveAttribute(
          'stroke',
          route.segments[start]!.state === 'sun' ? '#fff2ac' : '#192b52',
        )
      })
    }
    expect(container.querySelectorAll('svg text')).toHaveLength(2)
  }
  fireEvent.click(screen.getByRole('button', { name: /A\. Select new origin/ }))
  expect(store.getState().picking).toBe('origin')
})

it('skips route projection and endpoint controls when walks are hidden', () => {
  const store = makeSpace(area)
  const state = store.getState()
  state.set({ layers: { ...state.layers, routes: false } })
  const camera = vi.fn(project)
  const { container } = render(
    <SpaceContext.Provider value={store}>
      <DataContext.Provider value={data}>
        <Overlay project={camera} width={1060} height={800} />
      </DataContext.Provider>
    </SpaceContext.Provider>,
  )
  expect(camera).not.toHaveBeenCalled()
  expect(screen.queryByRole('button')).toBeNull()
  expect(container.querySelector('path')).toBeNull()
})

it('keeps thermal inspection interactive and disables edits for a frozen scene', () => {
  const store = makeSpace(area)
  const places = fixture<{ places: PublicSpace[] }>('discover')
  const thermal = { ...data, page: 'thermal', discovery: { data: places } } as Queries
  const frame = (space: typeof store) => (
    <SpaceContext.Provider value={space}>
      <DataContext.Provider value={thermal}>
        <Overlay project={project} width={1060} height={800} />
      </DataContext.Provider>
    </SpaceContext.Provider>
  )
  const { rerender, container } = render(frame(store))
  const pin = screen.getAllByRole('button', { name: /Inspect/ })[0]!
  fireEvent.click(pin)
  expect(store.getState().space?.name).toBe(pin.title)
  const point = project(store.getState().point)
  expect(container.querySelector('svg g:last-child:has(circle)')).toHaveAttribute(
    'transform',
    `translate(${point.x} ${point.y})`,
  )
  const frozen = makeSpace(area)
  frozen.getState().set({ frozen: snapshot })
  rerender(frame(frozen))
  expect(screen.queryByRole('button', { name: /Inspect/ })).toBeNull()
  expect(screen.getByRole('button', { name: /A\. Select new origin/ })).toBeDisabled()
  expect(screen.getByRole('button', { name: /B\. Select new destination/ })).toBeDisabled()
})
