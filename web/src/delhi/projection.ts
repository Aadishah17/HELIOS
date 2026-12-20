import type { Coord, DelhiIndex, Place } from '../contracts'
import {
  clamp,
  flatProjector,
  metreAt,
  projectWorld,
  unprojectWorld,
  type Pixel,
  type Project,
} from '../map/geometry'

export type View = { center: Coord; scale: number }
type Size = { width: number; height: number }
export const maxScale = 64

// Match the study map's projection. Scale 1 fits the entire NCT at any viewport size.
export function locator(
  bounds: DelhiIndex['bounds'],
  { width, height }: Size,
  view?: View,
  line?: Coord[],
) {
  const [west, south, east, north] = bounds
  const [w, n] = projectWorld([west, north])
  const [e, s] = projectWorld([east, south])
  const fit = Math.min((width - 56) / (e - w), (height - 48) / (s - n))
  const home: View = { center: unprojectWorld([(w + e) / 2, (n + s) / 2]), scale: 1 }
  function constrain(center: Coord, scale: number): View {
    const [x, y] = projectWorld(center)
    const zoom = clamp(scale, 1, maxScale)
    return { center: unprojectWorld([clamp(x, w, e), clamp(y, n, s)]), scale: zoom }
  }
  function fitLine(points: Coord[]) {
    let l = Infinity,
      t = Infinity,
      r = -Infinity,
      b = -Infinity
    for (const point of points) {
      const [x, y] = projectWorld(point)
      l = Math.min(x, l)
      r = Math.max(x, r)
      t = Math.min(y, t)
      b = Math.max(y, b)
    }
    return constrain(
      unprojectWorld([(l + r) / 2, (t + b) / 2]),
      (0.78 *
        Math.min((width - 84) / Math.max(r - l, 1e-9), (height - 66) / Math.max(b - t, 1e-9))) /
        fit,
    )
  }
  const { center, scale } = view ?? (line?.length ? fitLine(line) : home)
  const pixels = fit * scale
  const { project, unproject } = flatProjector(
    {
      center,
      zoom: Math.log2(pixels / 512),
      pitch: 0,
      bearing: 0,
    },
    width,
    height,
  )
  const middle = { x: width / 2, y: height / 2 }
  const pixelsPerM = pixels * metreAt(center[1])
  const stepM =
    [10000, 5000, 2000, 1000, 500, 200, 100, 50, 20, 10].find((m) => pixelsPerM * m <= 86) ?? 10
  return {
    project,
    unproject,
    home,
    scale,
    center,
    stepM,
    stepPixels: stepM * pixelsPerM,
    pan: (dx: number, dy: number) =>
      constrain(unproject({ x: middle.x + dx, y: middle.y + dy }), scale),
    zoom: (factor: number, anchor: Pixel = middle) => {
      const next = clamp(scale * factor, 1, maxScale)
      if (next === 1) return home
      const ratio = 1 - scale / next
      return constrain(
        unproject({
          x: middle.x + (anchor.x - middle.x) * ratio,
          y: middle.y + (anchor.y - middle.y) * ratio,
        }),
        next,
      )
    },
  }
}

export function polyline(points: Coord[], project: Project) {
  return points
    .map((point) => {
      const { x, y } = project(point)
      return x.toFixed(1) + ',' + y.toFixed(1)
    })
    .join(' ')
}

type Label = Pixel & { place: Place; halfWidth: number; text: string }
export function landmarks(
  places: Place[],
  project: Project,
  { width, height }: Size,
  pins: Pixel[],
  route?: Coord[],
) {
  const labels: Label[] = []
  const path = route?.map(project)
  const cells = new Set<number>()
  let dots = ''
  const small = width < 420 || height < 320
  for (const place of places) {
    const { x, y } = project(place.point)
    if (x < 0 || y < 0 || x > width || y > height) continue
    // One dot per cell is enough to show density without thousands of SVG nodes.
    const cell = Math.floor(x / 6) + 10000 * Math.floor(y / 6)
    if (!cells.has(cell)) {
      cells.add(cell)
      dots += 'M' + x.toFixed(1) + ' ' + y.toFixed(1) + 'h.1'
    }
    if (labels.length >= (small ? 8 : 20)) continue
    const name = place.name
    const text = name.length > 21 ? name.slice(0, 20).trimEnd() + '…' : name
    const halfWidth = Math.min(94, Math.max(24, text.length * 3.9 + 7))
    if (
      x < halfWidth + 6 ||
      x > width - halfWidth - 6 ||
      y < 15 ||
      y > height - 47 ||
      (x + halfWidth > width - 56 && y < 155) ||
      (x - halfWidth < 42 && y < 50) ||
      path?.some((p, i) => {
        const previous = path[i - 1] ?? p
        return (
          Math.max(p.x, previous.x) >= x - halfWidth &&
          Math.min(p.x, previous.x) <= x + halfWidth &&
          Math.max(p.y, previous.y) >= y - 7 &&
          Math.min(p.y, previous.y) <= y + 24
        )
      }) ||
      pins.some((p) => Math.abs(x - p.x) < halfWidth + 21 && Math.abs(y - p.y + 8) < 30) ||
      labels.some((l) => Math.abs(l.x - x) < halfWidth + l.halfWidth + 5 && Math.abs(l.y - y) < 36)
    )
      continue
    labels.push({ place, x, y, halfWidth, text })
  }
  return { labels, dots }
}
