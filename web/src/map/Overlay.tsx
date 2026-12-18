import type { Coord, Route } from '../contracts'
import { useData } from '../data'
import { colors, minutes, names, placeName } from '../format'
import { useSpace } from '../state'
import { useLocked } from '../data'
import { clamp, visibleRoutes, type Pixel, type Project } from './geometry'

function pathD(points: number[][], project: Project) {
  return points
    .map((v, i) => {
      const p = project(v as Coord)
      return (i ? 'L' : 'M') + p.x.toFixed(1) + ',' + p.y.toFixed(1)
    })
    .join('')
}
const stroke: Record<Route['preference'], string | undefined> = {
  fastest: '9 6',
  sunniest: undefined,
  shaded: '2 6',
  balanced: '12 5 2 5',
}
const distance = (a: Pixel, b: Pixel) => Math.hypot(a.x - b.x, a.y - b.y)

function labelPositions(routes: Route[], project: Project, w: number, h: number) {
  if (w < 460 || h < 345) return []
  const points = routes.map((route) => route.geometry.coordinates.map((c) => project(c as Coord)))
  const positions: Pixel[] = []
  const occupied: Pixel[] = []
  for (const route of points) {
    if (!route.length) continue
    const others = points
      .filter((line) => line !== route)
      .flat()
      .filter((_, i) => i % 3 === 0)
    let best = -Infinity,
      choice: Pixel | undefined
    for (let i = 1; i < route.length - 1; i += Math.max(1, Math.floor(route.length / 80))) {
      const p = route[i]!
      const d = Math.min(distance(p, route[0]!), distance(p, route.at(-1)!))
      if (d < 75 || p.y < 60 || p.y > h - 102 || p.x < 65 || p.x > w - 117) continue
      const gap = others.length ? Math.min(...others.map((q) => distance(p, q))) : d
      const label = { x: clamp(p.x, 87, w - 123), y: p.y - 33 }
      if (
        occupied.some(
          (other) => Math.abs(other.x - label.x) < 163 && Math.abs(other.y - label.y) < 48,
        )
      )
        continue
      const score =
        Math.min(gap, 150) +
        Math.min(d, 180) * 0.3 -
        Math.abs(p.x - label.x) -
        (p.x < 300 && p.y < 135 ? 120 : 0)
      if (score > best) {
        best = score
        choice = p
      }
    }
    positions.push(choice ?? { x: -200, y: -200 })
    if (choice) occupied.push({ x: choice.x, y: choice.y - 33 })
  }
  return positions
}
export default function Overlay({
  project,
  width,
  height,
}: {
  project: Project
  width: number
  height: number
}) {
  const { walk, comparison, page, discovery } = useData()
  const area = useSpace((s) => s.area)
  const layers = useSpace((s) => s.layers)
  const frozen = useLocked()
  const set = useSpace((s) => s.set)
  const point = useSpace((s) => s.point)
  const routes = layers.routes ? visibleRoutes(comparison) : []
  const tags = layers.labels ? labelPositions(routes, project, width, height) : []
  const occupied: Pixel[] = []
  const endpoints = (['origin', 'destination'] as const).map((key, i) => {
    const p = project(walk[key])
    if (p.x < 15 || p.x > width - 15 || p.y < 25 || p.y > height + 4) return null
    if (layers.routes) occupied.push({ x: p.x, y: p.y - 20 })
    return (
      <button
        key={key}
        type="button"
        aria-label={`${i ? 'B' : 'A'}. Select new ${key} on map. Currently ${placeName(area.places, walk[key])}`}
        title={placeName(area.places, walk[key])}
        disabled={Boolean(frozen)}
        className={'map-pin ' + key}
        style={{ left: p.x, top: p.y }}
        onClick={() => set({ picking: key, panel: 'peek' })}
      >
        <span>{i === 0 ? 'A' : 'B'}</span>
      </button>
    )
  })
  const pin = project(point)
  return (
    <div className="map-overlay">
      <svg width={width} height={height} aria-hidden="true">
        {routes.map((r) => {
          const d = pathD(r.geometry.coordinates, project)
          const color = colors[r.preference]
          return (
            <g
              key={r.preference}
              strokeLinecap="round"
              strokeLinejoin="round"
              fill="none"
              data-route-id={r.id}
            >
              <path d={d} stroke={color} opacity=".21" strokeWidth="15" />
              <path d={d} stroke="#091425" strokeWidth="9" />
              <path d={d} stroke={color} strokeWidth="5.5" strokeDasharray={stroke[r.preference]} />
              {layers.exposure &&
                r.segments.map((s, i) => (
                  <path
                    key={i}
                    d={pathD([s.from, s.to], project)}
                    stroke={
                      s.state === 'sun' ? '#fff2ac' : s.state === 'shade' ? '#192b52' : '#afbac9'
                    }
                    strokeWidth="2.6"
                  />
                ))}
            </g>
          )
        })}
        {tags.map(({ x, y }, i) => {
          const r = routes[i]!
          const text = names[r.preference] + '  ' + minutes(r.durationSeconds)
          const size = 26 + text.length * 6.8
          return (
            <g
              key={r.preference}
              transform={`translate(${clamp(x, size / 2 + 2, width - size / 2 - 45)} ${y - 33})`}
            >
              <path
                d="M-5 13L0 20L5 13"
                fill="#101827"
                stroke={colors[r.preference]}
                strokeWidth="1.4"
              />
              <rect
                x={-size / 2}
                y="-15"
                width={size}
                height="30"
                rx="8"
                fill="#101827"
                stroke={colors[r.preference]}
                strokeWidth="1.4"
              />
              <text
                y="4"
                fill={colors[r.preference]}
                textAnchor="middle"
                fontSize="12"
                fontWeight="700"
                style={{ whiteSpace: 'pre' }}
              >
                {text}
              </text>
            </g>
          )
        })}
        {['thermal', 'twin', 'explore'].includes(page) && (
          <g transform={`translate(${pin.x} ${pin.y})`}>
            <circle r="10" fill="#101827" stroke="#f8fafc" strokeWidth="2" />
            <circle r="4" fill="#ffb547" />
          </g>
        )}
      </svg>
      {layers.routes && endpoints}
      {page === 'thermal' &&
        !frozen &&
        discovery.data?.data.places.slice(0, 10).map((space, i) => {
          const p = project(space.point)
          if (
            p.x < 19 ||
            p.x > width - 78 ||
            p.y < 75 ||
            p.y > height - 145 ||
            occupied.some((q) => distance(p, q) < 43) ||
            tags.some((q) => Math.abs(p.x - q.x) < 90 && Math.abs(p.y - q.y + 33) < 38)
          )
            return null
          occupied.push(p)
          return (
            <button
              key={space.id}
              className="space-pin"
              aria-label={i + 1 + '. Inspect ' + space.name}
              title={space.name}
              style={{ left: p.x, top: p.y }}
              onClick={() => set({ space, point: space.point, panel: 'normal' })}
            >
              {i + 1}
            </button>
          )
        })}
    </div>
  )
}
