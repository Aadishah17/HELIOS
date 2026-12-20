import { describe, expect, it, vi, afterEach } from 'vitest'
import { readArea, read } from '../src/api'
import type { Coord, DelhiIndex, DelhiRoute, LensInput, LensResult } from '../src/contracts'
import {
  areaCode,
  checkIndex,
  checkRoute,
  inDelhi,
  makeIndex,
  pinName,
  walkingTime,
} from '../src/delhi/model'
import { landmarks, locator, maxScale, polyline } from '../src/delhi/projection'
import { makeSpace } from '../src/state'
import { area, areas, snapshot, fixture } from './fixtures'
import reference from '../src/lens/reference.json'
import { city, dwarka, cityRoute } from './delhiFixtures'

afterEach(() => vi.unstubAllGlobals())

describe('Delhi city index', () => {
  it('checks every exterior ring and rejects the empty spaces between them', () => {
    const shape: DelhiIndex = {
      ...city,
      boundary: [
        [
          [77, 28.5],
          [77.1, 28.5],
          [77.1, 28.8],
          [77, 28.7],
          [77, 28.5],
        ],
        [
          [77.2, 28.5],
          [77.3, 28.5],
          [77.3, 28.7],
          [77.2, 28.5],
        ],
      ],
    }
    expect(inDelhi(shape, [77.05, 28.57])).toBe(true)
    expect(inDelhi(shape, [77.29, 28.51])).toBe(true)
    expect(inDelhi(shape, [77.2, 28.5])).toBe(true)
    expect(inDelhi(shape, [77.15, 28.5])).toBe(false)
    expect(inDelhi(shape, [77.25, 28.68])).toBe(false)
    expect(inDelhi(shape, [78, 28.52])).toBe(false)
  })

  it('uses real index entries for suggestions and matches multi-word and native-script names', () => {
    const index = makeIndex(city.places)
    expect(index.popular[0]?.name).toBe('Dwarka')
    expect(index.search('DWARKA')[0]?.name).toBe('Dwarka')
    expect(index.search('gate   dwarka')[0]?.name).toBe('Dwarka Gate')
    expect(index.search('झील')[0]?.name).toBe('झील')
    expect(index.search('market')[0]?.name).toBe('Khan Market')
    expect(index.search('  unknown ')).toHaveLength(0)
    expect(index.search('')).toEqual(index.popular)
    expect(pinName(index.sorted, dwarka.center)).toBe('Pin near Dwarka')
    expect(pinName(index.sorted, [76.91, 28.44])).toBe('Dropped pin')
    expect(areaCode([77.0703009, 28.591678])).toBe('delhi-77070-28592')
  })

  it('refuses mismatched versions, invalid points, empty boundary data and malformed routes', () => {
    expect(checkIndex(city, city.version)).toBe(city)
    expect(() => checkIndex(city, 'other')).toThrow('out of date')
    expect(() => checkIndex({ ...city, boundary: [] }, city.version)).toThrow()
    expect(() =>
      checkIndex({ ...city, places: [{ ...city.places[0]!, point: [NaN, 28.8] }] }, city.version),
    ).toThrow()
    expect(checkRoute(cityRoute)).toBe(cityRoute)
    for (const wrong of [
      { line: [] },
      { distanceM: -1 },
      {
        line: [
          [0, 0],
          [1, 1],
        ],
      },
    ]) {
      expect(() => checkRoute({ ...cityRoute, ...wrong } as DelhiRoute)).toThrow('incomplete')
    }
    expect(walkingTime(10)).toBe('1 min')
    expect(walkingTime(3610)).toBe('1 h')
    expect(walkingTime(4200)).toBe('1 h 10 min')
  })

  it.each([
    { width: 286, height: 216 },
    { width: 620, height: 556 },
  ])('keeps map picks, city routes and labels inside $width pixels', (size) => {
    const frame = locator(city.bounds, size)
    const p = frame.project(dwarka.center)
    const zoom = locator(city.bounds, size, frame.zoom(2, p))
    const q = zoom.unproject(p)
    expect(q[0]).toBeCloseTo(dwarka.center[0], 7)
    expect(q[1]).toBeCloseTo(dwarka.center[1], 7)
    expect(zoom.pan(20, 0).center[0]).toBeGreaterThan(zoom.center[0])
    expect(zoom.zoom(999).scale).toBe(maxScale)
    expect(zoom.zoom(0.2)).toEqual(frame.home)
    const route = locator(city.bounds, size, undefined, cityRoute.line)
    for (const point of cityRoute.line) {
      const { x, y } = route.project(point)
      expect(x).toBeGreaterThan(14)
      expect(x).toBeLessThan(size.width - 14)
      expect(y).toBeGreaterThan(14)
      expect(y).toBeLessThan(size.height - 14)
    }
    const points = polyline(cityRoute.line, route.project)
    expect(points.split(' ')).toHaveLength(cityRoute.line.length)
    expect(points).not.toContain('NaN')
    const labels = landmarks(city.places, frame.project, size, [p])
    expect(labels.dots).not.toBe('')
    expect(labels.labels.map((l) => l.place.name)).not.toContain('Dwarka')
  })

  it('never adds a selection to a CP query or accepts a fallback for a requested area', async () => {
    const send = vi.fn<typeof fetch>().mockImplementation(async () => Response.json(areas))
    vi.stubGlobal('fetch', send)
    await read('locations', undefined, area.areaId)
    expect((send.mock.calls[0]?.[0] as URL).search).toBe('')
    const signal = new AbortController().signal
    await expect(readArea(dwarka.areaId, signal)).rejects.toThrow('different neighbourhood')
    await expect(readArea('delhi-77070-28592&extra=bad', signal)).rejects.toThrow('within Delhi')
    expect(send).toHaveBeenCalledTimes(2)
  })
})

describe('neighbourhood isolation', () => {
  it('scopes edits, camera, Lens and snapshot validation to the selected area while retaining tab settings', () => {
    const store = makeSpace(area)
    const state = store.getState
    state().edit([area.parcel])
    state().set({ lowPower: true })
    state().switchArea(dwarka)
    expect(state().before).toEqual([])
    expect(state().camera.center).toEqual(dwarka.center)
    expect(state().point).toEqual(dwarka.inspection)
    expect(state().lowPower).toBe(true)
    expect(state().walk.areaId).toBe(dwarka.areaId)
    expect(() => state().open(snapshot)).toThrow('different map')
    state().edit([dwarka.parcel])
    state().undo()
    expect(state().activeEdit).toBe(dwarka.parcel.id)
    state().redo()
    expect(state().walk.edits).toEqual([dwarka.parcel])
    const point: Coord = [77.0701, 28.592]
    state().select({
      input: { ...reference, location: point } as LensInput,
      candidate: fixture<LensResult>('lens').data.candidates[0]!,
    })
    expect(state().point).toEqual(point)
    expect(state().privateLensFocus).toBe(true)
    state().open(snapshot, area)
    expect(state().area).toBe(area)
    state().switchArea(dwarka)
    expect(state().frozen).toBeNull()
    state().reset()
    expect(state().area).toEqual(area)
    expect(state().walk).toEqual(area.demo)
    expect(state().lens).toBeNull()
  })
})
