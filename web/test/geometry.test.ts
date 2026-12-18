import { describe, expect, it } from 'vitest'
import { area, fixture, walks } from './fixtures'
import {
  cellTiles,
  colorAt,
  editBuildings,
  editFootprint,
  fittedCamera,
  flatProjector,
  inside,
  layerInfo,
  metreAt,
  outdoorPoint,
  projectWorld,
  routeBounds,
  shifted,
  unprojectWorld,
  visibleRoutes,
} from '../src/map/geometry'
import { cityStyle, parkLabels } from '../src/map/style'
import type { Buildings, Grid, Network } from '../src/contracts'
import { thermalLayers } from '../src/state'
import {
  datePart,
  dayMinute,
  distance,
  duration,
  indiaNow,
  interpolate,
  isDemo,
  localDay,
  minutes,
  placeName,
  pointString,
  same,
  sceneOf,
  selected,
  setMinute,
  wallTime,
} from '../src/format'

const { demo, center, parcel } = area
describe('map projection and navigation', () => {
  it('round-trips the local map projection and panning operation', () => {
    expect(same(center, unprojectWorld(projectWorld(center)))).toBe(true)
    const [east, north] = shifted(center, 100, 200)
    expect(east).toBeGreaterThan(center[0])
    expect(north).toBeGreaterThan(center[1])
    expect(inside(center, area.bounds)).toBe(true)
    expect(inside([0, 0], area.bounds)).toBe(false)
    expect(metreAt(0)).toBeLessThan(metreAt(30))
    for (const [width, height] of [
      [390, 423],
      [1440, 830],
      [317, 222],
    ] as const) {
      const flat = fittedCamera(area, demo, width, height, walks.data, false)
      const projection = flatProjector(flat, width, height)
      expect(flat.pitch).toBe(0)
      for (const p of [demo.origin, demo.destination]) {
        const point = projection.project(p)
        expect(same(projection.unproject(point), p)).toBe(true)
        expect(point.x).toBeGreaterThan(10)
        expect(point.x).toBeLessThan(width - 10)
        expect(point.y).toBeGreaterThan(0)
        expect(point.y).toBeLessThan(height)
      }
    }
  })
  it('keeps clockwise changes metric and gives a selectable exterior', () => {
    const ring = editFootprint({ ...parcel, rotationDeg: 0 })
    const vertical = editFootprint({ ...parcel, rotationDeg: 90 })
    expect(ring[0]).toEqual(ring[4])
    expect(ring[0]![0]).toBeLessThan(ring[1]![0])
    expect(vertical[0]![1]).toBeGreaterThan(vertical[1]![1])
    const objects = editBuildings([parcel])
    expect(objects.features[0]?.properties.kind).toBe('virtual')
    const selected = outdoorPoint(objects.features[0]!.properties, objects, area.inspection)
    expect(same(selected, parcel.center)).toBe(false)
    expect(inside(selected, area.bounds)).toBe(true)
    expect(
      outdoorPoint(objects.features[0]!.properties, editBuildings([]), area.inspection),
    ).toEqual(area.inspection)
    const box = routeBounds({ ...demo, edits: [parcel] }, walks.data)
    expect(inside(parcel.center, box)).toBe(true)
    const estimate = fittedCamera(area, demo, 854, 417, walks.data)
    expect(estimate.pitch).toBeGreaterThan(0)
    expect(estimate.bearing).toBeLessThan(0)
  })
  it('deduplicates identical walks and preserves chosen preferences', () => {
    expect(visibleRoutes().length).toBe(0)
    const chosen = selected(walks.data)!
    const fastest = walks.data.routes[0]!
    expect(chosen.addedSeconds).toBeLessThanOrEqual(180)
    expect(visibleRoutes(walks.data)).toEqual([fastest, chosen])
    expect(visibleRoutes({ ...walks.data, recommended: 'fastest' })).toEqual([chosen, fastest])
    expect(visibleRoutes({ ...walks.data, routes: [fastest] })).toEqual([fastest])
    expect(
      visibleRoutes({ ...walks.data, routes: [fastest, { ...chosen, id: fastest.id }] }),
    ).toHaveLength(1)
  })
  it('maps outdoor grid centres to bounded tiles with the correct range and a separate unknown color', () => {
    const grid = fixture<Grid>('thermal').data
    const middle = grid.cells[0]!
    for (const layer of thermalLayers) {
      const info = layerInfo[layer]
      const tiles = cellTiles({ ...grid, cells: [middle, { ...middle, state: 'unknown' }] }, layer)
      const [tile, unknown] = tiles.features
      expect(tile!.properties.color).toEqual(colorAt(info.value(middle) / info.range))
      expect(unknown!.properties.color).toBe('#788598')
      expect(tile!.geometry.coordinates[0]).toHaveLength(5)
    }
    expect(colorAt(-1)).toEqual(colorAt(0))
    expect(colorAt(10)).toEqual(colorAt(1))
    expect(colorAt(0.5)).not.toEqual(colorAt(0))
  })
  it('uses one label per park and only local map data', () => {
    const network = fixture<Network>('network').data
    const buildings = fixture<Buildings>('buildings').data
    const labels = parkLabels(network)
    expect(labels.features.map((f) => f.properties.name)).toContain('Palika Park')
    expect(labels.features.every((f) => f.geometry.coordinates.every(Number.isFinite))).toBe(true)
    const style = cityStyle(network, buildings)
    expect(Object.values(style.sources).every((s) => s.type === 'geojson')).toBe(true)
    expect(style.layers.map((l) => l.id)).toEqual(
      expect.arrayContaining([
        'park-names',
        'roads',
        'crossings',
        'paths',
        'shadow',
        'thermal',
        'footprints',
      ]),
    )
  })
})

describe('time zone, units and visual preview', () => {
  it('uses the local calendar including midnight and never wraps the time scrubber', () => {
    expect(indiaNow(new Date('2026-12-16T18:31:22Z'))).toBe('2026-12-17T00:01:00+05:30')
    expect(datePart(demo.departure)).toBe('2026-12-17')
    expect(dayMinute(demo.departure)).toBe(480)
    expect(setMinute(demo.departure, -30)).toContain('T00:00:00+05:30')
    expect(setMinute(demo.departure, 1500)).toContain('T23:59:00+05:30')
    expect(localDay(demo.departure)).toContain('Dec')
    expect(wallTime(demo.departure)).toMatch(/8:00/)
    expect(wallTime(demo.departure, true)).toMatch(/8:00:00/)
  })
  it('interpolates across north for visual playback only', () => {
    const pair = [
      { time: setMinute(demo.departure, 475), azimuthDeg: 359, elevationDeg: 17 },
      { time: setMinute(demo.departure, 485), azimuthDeg: 1, elevationDeg: 23 },
    ]
    expect(interpolate(pair, demo.departure)).toMatchObject({ azimuthDeg: 0, elevationDeg: 20 })
    expect(interpolate(pair, pair[0]!.time)).toEqual(pair[0])
    expect(interpolate(pair, setMinute(demo.departure, 500))).toBeUndefined()
    expect(interpolate([], demo.departure)).toBeUndefined()
  })
  it('formats values without affecting raw results and labels arbitrary map picks', () => {
    expect(duration(-61.66)).toBe('−1 min 2 s')
    expect(duration(0)).toBe('0 s')
    expect(minutes(360)).toBe('6 min')
    expect(distance(1000)).toBe('1.00 km')
    expect(distance(33.8)).toBe('34 m')
    expect(pointString(center)).toBe('28.63280, 77.21945')
    expect(placeName(area.places, demo.destination)).toBe('Palika Park')
    expect(placeName([], center)).toBe(pointString(center))
    expect(isDemo(area, demo)).toBe(true)
    expect(isDemo(area, { ...demo, origin: demo.destination, destination: demo.origin })).toBe(true)
    expect(isDemo(area, { ...demo, destination: center })).toBe(false)
    expect(sceneOf(demo)).not.toHaveProperty('origin')
  })
})
