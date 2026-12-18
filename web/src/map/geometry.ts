import { bbox } from '@turf/bbox'
import { lineString } from '@turf/helpers'
import type { Position } from 'geojson'
import type {
  Area,
  Building,
  Buildings,
  Camera,
  Cell,
  Comparison,
  Coord,
  Edit,
  Grid,
  Layer,
  Route,
  Walk,
} from '../contracts'
import { selected } from '../format'

export type Pixel = { x: number; y: number }
export type Project = (point: Coord) => Pixel
export type Box = [number, number, number, number]
export const clamp = (n: number, min: number, max: number) => Math.max(min, Math.min(max, n))
const rad = Math.PI / 180

// Match MapLibre's spherical Mercator projection. Geometry is interchange-only.
export const projectWorld = ([lon, lat]: Position): Coord => [
  (lon! + 180) / 360,
  (1 - Math.asinh(Math.tan(lat! * rad)) / Math.PI) / 2,
]
export const unprojectWorld = ([x, y]: Coord): Coord => [
  x * 360 - 180,
  Math.atan(Math.sinh((1 - 2 * y) * Math.PI)) / rad,
]
export const metreAt = (lat: number) => 1 / (2 * Math.PI * 6371008.8 * Math.cos(lat * rad))

export function editFootprint(edit: Edit): Coord[] {
  const [x, y] = projectWorld(edit.center)
  const m = metreAt(edit.center[1])
  const w = (edit.widthM / 2) * m,
    l = (edit.lengthM / 2) * m,
    a = edit.rotationDeg * rad
  const corners: Coord[] = [
    [-w, -l],
    [w, -l],
    [w, l],
    [-w, l],
    [-w, -l],
  ]
  return corners.map(([east, north]) =>
    unprojectWorld([
      x + east * Math.cos(a) + north * Math.sin(a),
      y + east * Math.sin(a) - north * Math.cos(a),
    ]),
  )
}
export function editBuildings(edits: Edit[]): Buildings {
  return {
    type: 'FeatureCollection',
    features: edits.map((e) => ({
      type: 'Feature',
      properties: {
        id: e.id,
        name: 'Virtual building',
        kind: 'virtual',
        source: 'fallback',
        heightM: e.heightM,
        levels: null,
      },
      geometry: { type: 'Polygon', coordinates: [editFootprint(e)] },
    })),
  }
}
export function shifted(p: Coord, east: number, north: number): Coord {
  const [x, y] = projectWorld(p)
  const m = metreAt(p[1])
  return unprojectWorld([x + east * m, y - north * m])
}
export function inside([lng, lat]: Coord, [w, s, e, n]: Box) {
  return lng >= w && lng <= e && lat >= s && lat <= n
}
export function outdoorPoint(building: Building, buildings: Buildings, inspection: Coord): Coord {
  const ring = buildings.features.find((b) => b.properties.id === building.id)?.geometry
    .coordinates[0]
  if (!ring || ring.length < 3) return inspection
  let best = 0
  let index = 1
  let area = 0
  for (let i = 1; i < ring.length; i++) {
    const [x1, y1] = projectWorld(ring[i - 1]!)
    const [x2, y2] = projectWorld(ring[i]!)
    const distance = Math.hypot(x2 - x1, y2 - y1)
    if (distance > best) {
      best = distance
      index = i
    }
    area += x1 * y2 - x2 * y1
  }
  const [x1, y1] = projectWorld(ring[index - 1]!)
  const [x2, y2] = projectWorld(ring[index]!)
  const mid = unprojectWorld([(x1 + x2) * 0.5, (y1 + y2) * 0.5])
  const d = area > 0 ? 2.5 : -2.5
  return shifted(mid, (d * (y2 - y1)) / best, (d * (x2 - x1)) / best)
}

export function visibleRoutes(comparison?: Comparison): Route[] {
  if (!comparison?.routes.length) return []
  const fastest = comparison.routes[0]!
  if (comparison.winterWalk) {
    const sunny = comparison.routes.find(
      (route) =>
        route.preference === 'sunniest' && route.id === comparison.winterWalk?.sunnierRouteId,
    )
    return sunny ? [fastest, sunny] : [fastest]
  }
  const choice = selected(comparison)!
  if (choice.preference === 'fastest') {
    const alt = comparison.routes.find((r) => r.id !== fastest.id && r.preference === 'sunniest')
    return alt ? [alt, choice] : [choice]
  }
  return fastest.id === choice.id ? [choice] : [fastest, choice]
}
export function routeBounds(walk: Walk, comparison?: Comparison): Box {
  const points: Position[] = [walk.origin, walk.destination]
  for (const edit of walk.edits) points.push(...editFootprint(edit))
  for (const r of visibleRoutes(comparison)) points.push(...r.geometry.coordinates)
  return bbox(lineString(points)) as Box
}

export function fittedCamera(
  area: Area,
  walk: Walk,
  width: number,
  height: number,
  comparison?: Comparison,
  angle = true,
): Camera {
  const [w, s, e, n] = routeBounds(walk, comparison)
  const [l, t] = projectWorld([w, n])
  const [r, b] = projectWorld([e, s])
  const bearing = angle ? -23 : 0
  const a = Math.abs(bearing * rad)
  const x = (r - l) * Math.cos(a) + (b - t) * Math.sin(a)
  const y = ((b - t) * Math.cos(a) + (r - l) * Math.sin(a)) * (angle ? 0.87 : 1)
  const fit = Math.min(
    Math.max(90, width - 165) / Math.max(x, 1e-8),
    Math.max(65, height - (height < 410 ? 126 : 205)) / Math.max(y, 1e-8),
  )
  const center: Coord = [(w + e) / 2, (n + s) / 2]
  const mid = inside(center, area.bounds) ? center : area.center
  const zoom = clamp(Math.log2(fit / 512), 13, 17.65)
  // Leave a little more room south of the route for perspective and the timeline.
  return {
    center: shifted(mid, 0, -(angle ? 43 : 20) / (512 * 2 ** zoom * metreAt(mid[1]))),
    zoom,
    pitch: angle ? 49 : 0,
    bearing,
  }
}

export function flatProjector(camera: Camera, width: number, height: number) {
  const [x, y] = projectWorld(camera.center),
    scale = 512 * 2 ** camera.zoom
  const project: Project = (point) => {
    const [px, py] = projectWorld(point)
    return { x: (px - x) * scale + width / 2, y: (py - y) * scale + height / 2 }
  }
  const unproject = ({ x: px, y: py }: Pixel) =>
    unprojectWorld([(px - width / 2) / scale + x, (py - height / 2) / scale + y])
  return { project, unproject }
}

export const layerInfo: Record<
  Layer,
  {
    name: string
    min: string
    max: string
    value: (cell: Cell) => number
    unit: string
    range: number
  }
> = {
  direct: {
    name: 'Direct sun now',
    min: 'Shade',
    max: 'Sun',
    value: (c) => (c.state === 'sun' ? 1 : 0),
    unit: '',
    range: 1,
  },
  shade: {
    name: 'Shade fraction',
    min: '0%',
    max: '100%',
    value: (c) => c.shadePct,
    unit: '%',
    range: 100,
  },
  daily: {
    name: 'Daily sunshine',
    min: '0 min',
    max: '720+ min',
    value: (c) => c.dailySunMinutes,
    unit: 'min',
    range: 720,
  },
  comfort: {
    name: 'Relative comfort',
    min: '0',
    max: '100',
    value: (c) => c.comfort,
    unit: '/100',
    range: 100,
  },
  winter: {
    name: 'Winter sun',
    min: '0 min',
    max: '30 min',
    value: (c) => c.nextSunMinutes,
    unit: 'min',
    range: 30,
  },
  summer: {
    name: 'Summer shade',
    min: '0%',
    max: '100%',
    value: (c) => c.shadePct,
    unit: '%',
    range: 100,
  },
}
export function colorAt(fraction: number) {
  const t = clamp(fraction, 0, 1)
  const stops = [
    [38, 127, 255],
    [63, 209, 230],
    [250, 207, 86],
    [255, 103, 51],
  ]
  const i = Math.min(2, Math.floor(t * 3))
  return (
    'rgb(' +
    stops[i]!.map((v, j) => Math.round(v + (stops[i + 1]![j]! - v) * (t * 3 - i))).join(',') +
    ')'
  )
}

export function cellTiles(grid: Grid, layer: Layer) {
  const info = layerInfo[layer],
    [w, s, e, n] = grid.bounds
  const dx = (e - w) / grid.resolution / 2,
    dy = (n - s) / grid.resolution / 2
  const features = grid.cells.map((c) => {
    const [x, y] = c.point
    const coords: Coord[] = [
      [x - dx, y - dy],
      [x + dx, y - dy],
      [x + dx, y + dy],
      [x - dx, y + dy],
      [x - dx, y - dy],
    ]
    const color = c.state === 'unknown' ? '#788598' : colorAt(info.value(c) / info.range)
    return {
      type: 'Feature' as const,
      properties: { color },
      geometry: { type: 'Polygon' as const, coordinates: [coords] },
    }
  })
  return { type: 'FeatureCollection' as const, features }
}
