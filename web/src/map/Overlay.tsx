import type { Edit, Route, State } from '../contracts'
import { useData, useLocked } from '../data'
import { colors, duration, names, placeName } from '../format'
import { useSpace } from '../state'
import { clamp, visibleRoutes, type Pixel, type Project } from './geometry'
import { spacePins } from './spacePins'

const exposureColor: Record<State, string> = {
  sun: '#fff2ac',
  shade: '#192b52',
  unknown: '#afbac9',
  night: '#afbac9',
}

function exposurePaths(route: Route, pixels: string[]) {
  // The wire geometry is the first segment's start followed by every segment end.
  // Keep all bends and share the transition point between adjacent runs.
  const paths = []
  for (let start = 0; start < route.segments.length;) {
    const state = route.segments[start]!.state
    let end = start + 1
    while (end < route.segments.length && route.segments[end]!.state === state) end++
    paths.push(
      <path
        key={start}
        d={'M' + pixels.slice(start, end + 1).join('L')}
        stroke={exposureColor[state]}
        strokeWidth="2.6"
      />,
    )
    start = end
  }
  return paths
}
const stroke: Record<Route['preference'], string | undefined> = {
  fastest: '9 6',
  sunniest: undefined,
  shaded: '2 6',
  balanced: '12 5 2 5',
}
const squared = (a: Pixel, b: Pixel) => (a.x - b.x) ** 2 + (a.y - b.y) ** 2
const pinStyle = (p: Pixel) => ({ left: 0, top: 0, translate: `${p.x}px ${p.y}px` })

function labelPositions(points: Pixel[][], w: number, h: number) {
  if (w < 460 || h < 345) return []
  const positions: Pixel[] = []
  const occupied: Pixel[] = []
  for (const route of points) {
    if (!route.length) continue
    // visibleRoutes returns the selected walk and at most one alternative.
    const other = points.find((line) => line !== route)
    let best = -Infinity,
      choice: Pixel | undefined
    for (let i = 1; i < route.length - 1; i += Math.max(1, Math.floor(route.length / 80))) {
      const p = route[i]!
      const d = Math.sqrt(Math.min(squared(p, route[0]!), squared(p, route.at(-1)!)))
      if (d < 75 || p.y < 60 || p.y > h - 102 || p.x < 65 || p.x > w - 117) continue
      const label = { x: clamp(p.x, 87, w - 123), y: p.y - 33 }
      if (
        occupied.some(
          (other) => Math.abs(other.x - label.x) < 192 && Math.abs(other.y - label.y) < 48,
        )
      )
        continue
      let gapSquared = other?.length ? 150 ** 2 : Math.min(d, 150) ** 2
      if (other) {
        for (let j = 0; j < other.length; j += 3)
          gapSquared = Math.min(gapSquared, squared(p, other[j]!))
      }
      const score =
        Math.sqrt(gapSquared) +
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
  projectRoof,
  width,
  height,
}: {
  project: Project
  projectRoof?: (edit: Edit, width: number, height: number) => Pixel | undefined
  width: number
  height: number
}) {
  const { walk, displayComparison, comparison: current, page, discovery } = useData()
  const comparison = displayComparison ?? current
  const area = useSpace((s) => s.area)
  const layers = useSpace((s) => s.layers)
  const frozen = useLocked()
  const set = useSpace((s) => s.set)
  const point = useSpace((s) => s.point)
  const selectedId = useSpace((s) => s.space?.id)
  const activeEdit = useSpace((s) => s.activeEdit)
  const tower =
    page === 'twin' && layers.labels && layers.buildings
      ? (walk.edits.find((edit) => edit.id === activeEdit) ?? walk.edits[0])
      : undefined
  const roof = tower && projectRoof?.(tower, width, height)
  const routes = layers.routes ? visibleRoutes(comparison) : []
  // Project once per vertex per frame. MapLibre mutates its camera behind a stable projector.
  const projected = routes.map((route) => route.geometry.coordinates.map((coord) => project(coord)))
  const tags = layers.labels
    ? labelPositions(projected, width, height).map(({ x, y }, i) => {
        const r = routes[i]!
        const name =
          comparison?.winterWalk && r.preference === 'sunniest' ? 'Sunnier' : names[r.preference]
        const text = name + '  ' + duration(r.durationSeconds)
        const size = 24 + text.length * 6.6
        return {
          x: clamp(x, size / 2 + 4, width - size / 2 - 78),
          y: y - 33,
          text,
          width: size,
          preference: r.preference,
        }
      })
    : []
  const occupied: Pixel[] = []
  const endpoints =
    layers.routes &&
    area.routingAvailable !== false &&
    (['origin', 'destination'] as const).map((key, i) => {
      const p = project(walk[key])
      if (p.x < 15 || p.x > width - 15 || p.y < 25 || p.y > height + 4) return null
      occupied.push({ x: p.x, y: p.y - 20 })
      const name = placeName(area.places, walk[key])
      return (
        <button
          key={key}
          type="button"
          aria-label={`${i ? 'B' : 'A'}. Select new ${key} on map. Currently ${name}`}
          title={name}
          disabled={Boolean(frozen)}
          className={'map-pin ' + key}
          style={pinStyle(p)}
          onClick={() => set({ picking: key, panel: 'peek' })}
        >
          <span>{i === 0 ? 'A' : 'B'}</span>
        </button>
      )
    })
  const pin = ['thermal', 'twin', 'explore'].includes(page) ? project(point) : null
  const spaces =
    page === 'thermal' && !frozen && discovery.data
      ? spacePins(discovery.data.data.places, selectedId, project, width, height, occupied, tags)
      : []
  return (
    <div className="map-overlay">
      <svg width={width} height={height} aria-hidden="true">
        {routes.map((r, index) => {
          const pixels = projected[index]!.map((p) => p.x.toFixed(1) + ',' + p.y.toFixed(1))
          const d = 'M' + pixels.join('L')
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
              <path d={d} stroke="#080a0d" strokeWidth="9" />
              <path d={d} stroke={color} strokeWidth="5.5" strokeDasharray={stroke[r.preference]} />
              {layers.exposure && exposurePaths(r, pixels)}
            </g>
          )
        })}
        {spaces.map(
          ({ place, x, y, anchor }) =>
            (x !== anchor.x || y !== anchor.y) && (
              <g key={place.id} className="space-leader">
                <line x1={anchor.x} y1={anchor.y} x2={x} y2={y} />
                <circle cx={anchor.x} cy={anchor.y} r="2.5" />
              </g>
            ),
        )}
        {tags.map(({ x, y, text, width: size, preference }) => (
          <g key={preference} transform={`translate(${x} ${y})`}>
            <path
              d="M-5 13L0 20L5 13"
              fill="#080a0d"
              stroke={colors[preference]}
              strokeWidth="1.4"
            />
            <rect
              x={-size / 2}
              y="-15"
              width={size}
              height="30"
              rx="8"
              fill="#080a0d"
              stroke={colors[preference]}
              strokeWidth="1.4"
            />
            <text
              y="4"
              fill={colors[preference]}
              textAnchor="middle"
              fontSize="12"
              fontWeight="700"
              style={{ whiteSpace: 'pre' }}
            >
              {text}
            </text>
          </g>
        ))}
        {pin && (
          <g transform={`translate(${pin.x} ${pin.y})`}>
            <circle r="10" fill="#080a0d" stroke="#f8fafc" strokeWidth="2" />
            <circle r="4" fill="#ffb547" />
          </g>
        )}
      </svg>
      {endpoints}
      {tower &&
        roof &&
        roof.x > 40 &&
        roof.x < width - 85 &&
        roof.y > 105 &&
        roof.y < height - 108 &&
        !tags.some(
          (tag) =>
            Math.abs(tag.x - roof.x) < tag.width / 2 + 36 && Math.abs(tag.y - roof.y + 41) < 34,
        ) && (
          <span className="tower-label" style={pinStyle(roof)}>
            {tower.heightM} m
          </span>
        )}
      {spaces.map(({ place: space, rank, x, y, nearby }) => (
        <button
          key={space.id}
          className="space-pin"
          type="button"
          aria-current={selectedId === space.id ? 'location' : undefined}
          aria-label={
            rank +
            '. Inspect ' +
            space.name +
            (nearby ? '. ' + nearby + ' more nearby in the list' : '')
          }
          title={space.name}
          style={pinStyle({ x, y })}
          onClick={() => set({ space, point: space.point, panel: 'normal' })}
        >
          {rank}
          {nearby > 0 && <span>+{nearby}</span>}
        </button>
      ))}
    </div>
  )
}
