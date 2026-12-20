import { useEffect, useId, useMemo, useRef, useState, type PointerEvent } from 'react'
import { Focus, Minus, Plus } from 'lucide-react'
import type { DelhiIndex, DelhiRoute, Place } from '../contracts'
import type { Pixel } from '../map/geometry'
import { IconButton } from '../ui'
import { inDelhi, type Spot } from './model'
import { landmarks, locator, maxScale, polyline, type View } from './projection'

type Props = {
  index: DelhiIndex
  places: Place[]
  pins: Spot[]
  walking: boolean
  route: DelhiRoute | undefined
  view: View | undefined
  move: (view: View) => void
  choose: (point: Spot) => void
  reject: () => void
}

function local(target: Element, clientX: number, clientY: number) {
  const rect = target.getBoundingClientRect()
  return { x: clientX - rect.left, y: clientY - rect.top }
}

export default function DelhiMap({
  index,
  places,
  pins,
  walking,
  route,
  view,
  move,
  choose,
  reject,
}: Props) {
  const target = useRef<HTMLButtonElement>(null)
  const instructions = useId()
  const grid = useId()
  const [size, resize] = useState({ width: 480, height: 440 })
  const { width, height } = size
  const frame = useMemo(
    () => locator(index.bounds, size, view, route && [...route.line, ...pins.map((p) => p.point)]),
    [index.bounds, size, view, route, pins],
  )
  const { project, unproject } = frame
  const markers = pins.map((p) => project(p.point))
  const { labels, dots } = landmarks(places, project, size, markers, route?.line)
  const fingers = useRef(new Map<number, Pixel>())
  const moved = useRef(false)
  useEffect(() => {
    const el = target.current!
    const observer = new ResizeObserver(([entry]) => {
      if (!entry) return
      const { width, height } = entry.contentRect
      if (width > 100 && height > 100) resize({ width, height })
    })
    observer.observe(el)
    return () => observer.disconnect()
  }, [])
  useEffect(() => {
    const el = target.current!
    const wheel = (e: WheelEvent) => {
      if (e.ctrlKey || e.metaKey) return
      e.preventDefault()
      move(frame.zoom(2 ** (-e.deltaY / 400), local(el, e.clientX, e.clientY)))
    }
    el.addEventListener('wheel', wheel, { passive: false })
    return () => el.removeEventListener('wheel', wheel)
  }, [move, frame])

  function pick(point: Pixel, snap = true) {
    const label =
      snap &&
      labels.find(
        (p) => Math.abs(p.x - point.x) <= p.halfWidth && Math.abs(p.y + 8 - point.y) <= 14,
      )
    if (label) return choose(label.place)
    const coordinate = unproject(point)
    if (!inDelhi(index, coordinate)) return reject()
    choose({ name: 'Dropped pin', point: coordinate })
  }
  function drag(e: PointerEvent<HTMLButtonElement>) {
    const prev = fingers.current.get(e.pointerId)
    if (!prev) return
    const current = local(e.currentTarget, e.clientX, e.clientY)
    const other = [...fingers.current.entries()].find(([key]) => key !== e.pointerId)?.[1]
    const dx = prev.x - current.x,
      dy = prev.y - current.y
    if (other) {
      const a = Math.hypot(other.x - prev.x, other.y - prev.y)
      const b = Math.hypot(other.x - current.x, other.y - current.y)
      if (a > 5 && b > 5)
        move(frame.zoom(b / a, { x: (current.x + other.x) / 2, y: (current.y + other.y) / 2 }))
    } else if (moved.current || Math.hypot(dx, dy) > 4) {
      moved.current = true
      move(frame.pan(dx, dy))
    } else return
    fingers.current.set(e.pointerId, current)
  }
  return (
    <div className="delhi-map">
      <span className="sr-only" id={instructions}>
        Drag or use the arrows to pan. Zoom with plus and minus. Press Enter to select the centre or
        Home to show all of Delhi. You can also search by name.
      </span>
      <button
        type="button"
        className="delhi-surface"
        ref={target}
        aria-describedby={instructions}
        onKeyDown={(e) => {
          const steps: Record<string, Pixel> = {
            ArrowLeft: { x: -1, y: 0 },
            ArrowRight: { x: 1, y: 0 },
            ArrowUp: { x: 0, y: -1 },
            ArrowDown: { x: 0, y: 1 },
          }
          const step = steps[e.key]
          if (step) {
            const pixels = e.shiftKey ? 4 : 38
            move(frame.pan(step.x * pixels, step.y * pixels))
          } else if (e.key === '+' || e.key === '=') move(frame.zoom(2))
          else if (e.key === '-' || e.key === '_') move(frame.zoom(0.5))
          else if (e.key === 'Home') move(frame.home)
          else return
          e.preventDefault()
        }}
        onPointerDown={(e) => {
          if (e.button !== 0) return
          e.currentTarget.setPointerCapture(e.pointerId)
          fingers.current.set(e.pointerId, local(e.currentTarget, e.clientX, e.clientY))
          moved.current = fingers.current.size > 1
        }}
        onPointerMove={drag}
        onPointerUp={(e) => {
          if (!fingers.current.delete(e.pointerId) || moved.current || fingers.current.size) return
          pick(local(e.currentTarget, e.clientX, e.clientY))
        }}
        onPointerCancel={(e) => {
          fingers.current.delete(e.pointerId)
          moved.current = true
        }}
        onClick={(e) => {
          if (e.detail === 0) pick({ x: width / 2, y: height / 2 }, false)
        }}
      >
        <span className="sr-only">Pick a point on the Delhi map</span>
        <svg
          aria-hidden="true"
          width={width}
          height={height}
          viewBox={'0 0 ' + width + ' ' + height}
        >
          <defs>
            <pattern
              id={grid}
              width={frame.stepPixels}
              height={frame.stepPixels}
              patternUnits="userSpaceOnUse"
              x={project(frame.home.center).x}
              y={project(frame.home.center).y}
            >
              <path
                d={'M0 ' + frame.stepPixels + 'V0H' + frame.stepPixels}
                fill="none"
                stroke="#455e7b"
                strokeWidth=".8"
              />
            </pattern>
          </defs>
          {index.boundary.map((ring, i) => (
            <polygon
              key={i}
              points={polyline(ring, project)}
              stroke="#79a5da"
              strokeWidth="1.5"
              strokeLinejoin="round"
              fill="#101f30"
            />
          ))}
          <rect width={width} height={height} fill={'url(#' + grid + ')'} opacity=".6" />
          <path d={dots} stroke="#659ac6" strokeWidth="2.4" strokeLinecap="round" opacity=".72" />
          {route && (
            <g fill="none" strokeLinecap="round" strokeLinejoin="round">
              <polyline points={polyline(route.line, project)} stroke="#04080d" strokeWidth="7" />
              <polyline
                className="city-line"
                points={polyline(route.line, project)}
                stroke="var(--gold)"
                strokeWidth="4"
              />
            </g>
          )}
          {labels.map(({ x, y, text, place }) => (
            <g
              key={place.id}
              transform={'translate(' + x + ' ' + y + ')'}
              className="delhi-landmark"
            >
              <circle r="3" fill="#a5cfff" stroke="#080a0d" strokeWidth="1.5" />
              <text y="17">{text}</text>
            </g>
          ))}
          {markers.map(({ x, y }, i) => (
            <g key={i} transform={'translate(' + x + ' ' + y + ')'} className="delhi-marker">
              <circle r="19" fill="var(--gold)" opacity=".18" />
              <circle
                r={walking ? 12 : 8}
                fill={walking && !i ? '#93cbff' : 'var(--gold)'}
                stroke="#05070c"
                strokeWidth="2.5"
              />
              {walking ? <text y="4">{i ? 'B' : 'A'}</text> : <circle r="3" fill="#05070c" />}
            </g>
          ))}
          <g transform="translate(22 19)" className="delhi-north">
            <text>N</text>
            <path d="M0 5L-6 21L0 17L6 21Z" fill="currentColor" />
          </g>
          <g
            className="delhi-reticle"
            transform={'translate(' + width / 2 + ' ' + height / 2 + ')'}
          >
            <path d="M-14 0H14M0 -14V14" stroke="black" strokeWidth="4" />
            <path d="M-14 0H14M0 -14V14" stroke="white" strokeWidth="2" />
          </g>
        </svg>
      </button>
      <div className="delhi-map-tools">
        <IconButton
          label="Zoom in on Delhi"
          icon={Plus}
          disabled={frame.scale >= maxScale}
          onClick={() => move(frame.zoom(2))}
        />
        <IconButton
          label="Zoom out of Delhi"
          icon={Minus}
          disabled={frame.scale <= 1}
          onClick={() => move(frame.zoom(0.5))}
        />
        <IconButton label="Show all of Delhi" icon={Focus} onClick={() => move(frame.home)} />
      </div>
      <span className="delhi-scale" aria-hidden="true">
        {frame.stepM >= 1000 ? frame.stepM / 1000 + ' km' : frame.stepM + ' m'}
        <i style={{ width: frame.stepPixels }} />
      </span>
      <a
        className="delhi-credit"
        href="https://www.openstreetmap.org/copyright"
        target="_blank"
        rel="noreferrer"
      >
        © OpenStreetMap contributors
      </a>
    </div>
  )
}
