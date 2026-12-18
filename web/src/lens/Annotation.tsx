import { useRef, useState, type PointerEvent } from 'react'
import { Check, Hand, LocateFixed, Minus, Plus, RotateCcw, RotateCw } from 'lucide-react'
import type { Calibration, Pair } from '../contracts'
import { IconButton, Modal, Warning } from '../ui'
import { clamp } from '../map/geometry'
import {
  control,
  draftOf,
  label,
  mark,
  markers,
  rectangle,
  validate,
  annotate,
  type Mark,
} from './calibration'
import type { LocalImage } from './image'
import './annotation.css'

type Props = {
  photo: LocalImage
  initial?: Calibration | undefined
  close: () => void
  apply: (value: Calibration) => void
}
type Drag = { key: Mark | null; id: number; origin: Pair; start: Pair }
function coordinate(svg: SVGGraphicsElement, x: number, y: number): Pair {
  const p = new DOMPoint(x, y).matrixTransform(svg.getScreenCTM()!.inverse())
  return [p.x, p.y]
}

type Entry = {
  label: string
  value: number | undefined
  min: number
  max: number
  onChange: (value: number) => void
}
function Entry({ label, value, min, max, onChange }: Entry) {
  const [typed, change] = useState<string>()
  return (
    <label className="field">
      {label}
      <input
        type="number"
        required
        min={min}
        max={max}
        step="any"
        value={typed ?? (value === undefined ? '' : Number(value.toFixed(3)))}
        onBlur={() => change(undefined)}
        onChange={(e) => {
          const text = e.currentTarget.value
          change(text)
          if (text && e.currentTarget.validity.valid) onChange(Number(text))
        }}
      />
    </label>
  )
}
function Fields({
  value,
  update,
  extent,
}: {
  value: Pair | undefined
  update: (next: Pair) => void
  extent?: Pair
}) {
  return (
    <div className="pair">
      {(['X', 'Y'] as const).map((axis, i) => (
        <Entry
          key={axis}
          label={(extent ? 'Pixel ' : 'Ground ') + axis + (extent ? ' (px)' : ' (m)')}
          min={extent ? 0 : -5000}
          max={extent?.[i] ?? 5000}
          value={value?.[i]}
          onChange={(n) => update(i === 0 ? [n, value?.[1] ?? 0] : [value?.[0] ?? 0, n])}
        />
      ))}
    </div>
  )
}

export default function Annotation({ photo, initial, close, apply }: Props) {
  const { width, height, url } = photo
  const [draft, setDraft] = useState(() => draftOf(initial))
  const [current, select] = useState<Mark>('base')
  const [angle, rotate] = useState(0)
  const [zoom, setZoom] = useState(1)
  const [pan, move] = useState<Pair>([0, 0])
  const [panning, hand] = useState(false)
  const [mat, widths] = useState<Pair>([2, 1])
  const root = useRef<SVGGElement>(null)
  const drag = useRef<Drag>(null)
  const keys = markers(draft)
  const index = Number(current.slice(1)) - 1
  const point = draft.pixels[current]
  const ground = current === 'check' ? draft.check : draft.ground[index]
  const error = validate(draft)
  const bounds: Pair = angle % 180 ? [height, width] : [width, height]
  const radius = (Math.max(...bounds) * 0.019) / zoom
  const viewBox = [-bounds[0] / 2, -bounds[1] / 2, ...bounds].join(' ')
  const reset = () => {
    setZoom(1)
    rotate(0)
    move([0, 0])
    hand(false)
  }
  function place(e: PointerEvent<SVGSVGElement>, key: Mark) {
    const [x, y] = coordinate(root.current!, e.clientX, e.clientY)
    setDraft((d) => mark(d, key, [clamp(x, 0, width), clamp(y, 0, height)]))
  }
  function begin(e: PointerEvent<SVGSVGElement>) {
    if (drag.current) return
    const key =
      keys.find(
        (k) => k === (e.target as Element).closest('[data-mark]')?.getAttribute('data-mark'),
      ) ?? current
    e.currentTarget.setPointerCapture(e.pointerId)
    drag.current = {
      key: panning ? null : key,
      id: e.pointerId,
      start: coordinate(e.currentTarget, e.clientX, e.clientY),
      origin: pan,
    }
    if (!panning) {
      select(key)
      place(e, key)
    }
  }
  function update(e: PointerEvent<SVGSVGElement>) {
    const active = drag.current
    if (!active || active.id !== e.pointerId) return
    if (active.key) {
      place(e, active.key)
      return
    }
    const [x, y] = coordinate(e.currentTarget, e.clientX, e.clientY)
    const shift = (v: number, i: 0 | 1) =>
      clamp(active.origin[i] + v - active.start[i], -bounds[i] * zoom * 0.5, bounds[i] * zoom * 0.5)
    move([shift(x, 0), shift(y, 1)])
  }
  function end(e: PointerEvent<SVGSVGElement>) {
    const active = drag.current
    if (!active || active.id !== e.pointerId) return
    drag.current = null
    if (active.key) {
      const next = keys.find((k) => k !== active.key && !draft.pixels[k])
      if (next) select(next)
    }
  }
  function reduce() {
    const count = draft.ground.length
    const pixels = { ...draft.pixels }
    delete pixels[control(count - 1)]
    setDraft({ ...draft, ground: draft.ground.slice(0, -1), pixels })
    select(control(count - 2))
  }
  return (
    <Modal wide title="Calibrate ground plane" close={close}>
      <div className="annotation">
        <div className="annotate-photo">
          <div className="bar">
            <IconButton
              label="Rotate left"
              icon={RotateCcw}
              onClick={() => {
                rotate((angle + 270) % 360)
                move([0, 0])
              }}
            />
            <IconButton
              label="Rotate right"
              icon={RotateCw}
              onClick={() => {
                rotate((angle + 90) % 360)
                move([0, 0])
              }}
            />
            <IconButton
              label="Zoom out of photo"
              icon={Minus}
              disabled={zoom <= 1}
              onClick={() => {
                if (zoom === 1.5) move([0, 0])
                setZoom(zoom - 0.5)
              }}
            />
            <output>{zoom}×</output>
            <IconButton
              label="Zoom into photo"
              icon={Plus}
              disabled={zoom >= 8}
              onClick={() => setZoom(zoom + 0.5)}
            />
            <IconButton label="Reset photo view" icon={LocateFixed} onClick={reset} />
            <button className="chip" aria-pressed={panning} onClick={() => hand(!panning)}>
              <Hand size={16} />
              Pan
            </button>
          </div>
          <svg
            role="img"
            aria-label="Photo with annotated image coordinates"
            viewBox={viewBox}
            className={'stage' + (panning ? ' pan' : '')}
            onPointerDown={begin}
            onPointerMove={update}
            onPointerUp={end}
            onPointerCancel={() => {
              drag.current = null
            }}
          >
            <g
              ref={root}
              transform={`translate(${pan[0]} ${pan[1]}) scale(${zoom}) rotate(${angle}) translate(${-width / 2} ${-height / 2})`}
            >
              <image href={url} width={width} height={height} />
              {draft.pixels.base &&
                (['top', 'tip'] as const).map((k) => {
                  const end = draft.pixels[k]
                  return end ? (
                    <line
                      key={k}
                      x1={draft.pixels.base![0]}
                      y1={draft.pixels.base![1]}
                      x2={end[0]}
                      y2={end[1]}
                      stroke={k === 'tip' ? '#ffbd52' : '#ffffff'}
                      strokeWidth={radius * 0.23}
                      strokeDasharray={radius * 0.6}
                    />
                  ) : null
                })}
              {keys.map((k) => {
                const p = draft.pixels[k]
                if (!p) return null
                const color = k === current ? '#ffb547' : k.startsWith('c') ? '#6fe2f4' : '#f8fafc'
                return (
                  <g
                    key={k}
                    data-mark={k}
                    transform={`translate(${p[0]} ${p[1]}) rotate(${-angle})`}
                  >
                    <circle
                      r={radius * 0.8}
                      stroke="#101827"
                      strokeWidth={radius * 0.33}
                      fill="none"
                    />
                    <circle
                      r={radius * 0.84}
                      stroke={color}
                      strokeWidth={radius * 0.16}
                      fill="transparent"
                    />
                    <circle
                      r={radius * 0.2}
                      fill={color}
                      stroke="#070b14"
                      strokeWidth={radius * 0.08}
                    />
                    <text
                      x={radius}
                      y={-radius}
                      stroke="#101827"
                      paintOrder="stroke"
                      strokeWidth={radius * 0.26}
                      fill={color}
                      fontSize={radius * 1.16}
                      fontWeight="650"
                    >
                      {k === 'base'
                        ? 'B'
                        : k === 'top'
                          ? 'T'
                          : k === 'tip'
                            ? 'S'
                            : k === 'check'
                              ? '✓'
                              : k.slice(1)}
                    </text>
                  </g>
                )
              })}
            </g>
          </svg>
          <p className="note">
            {photo.synthetic ? 'Rendered reference' : 'On-device photo'} · {width} × {height} px.{' '}
            {panning
              ? 'Drag to move the image. Turn off Pan to mark a point.'
              : 'Tap to mark ' +
                label(current).toLowerCase() +
                '. Drag any marker to adjust it.'}{' '}
            Rotation and zoom leave the original pixels unchanged.
          </p>
        </div>
        <div className="annotation-fields">
          <h3>Image markers</h3>
          <p className="note">
            Mark the object's base, top and shadow tip. Only ground points set the scale. Spread at
            least four around the shadow.
          </p>
          <div className="actions">
            {keys.map((k) => (
              <button
                className="chip"
                key={k}
                aria-pressed={current === k}
                onClick={() => {
                  hand(false)
                  select(k)
                }}
              >
                {draft.pixels[k] && <Check aria-hidden="true" size={13} />}
                {label(k)}
              </button>
            ))}
          </div>
          <h3 className="mt-4">{label(current)}</h3>
          <Fields
            key={current}
            extent={[width, height]}
            value={point}
            update={(p) => setDraft(mark(draft, current, p))}
          />
          {ground && (
            <Fields
              key={'ground-' + current}
              value={ground}
              update={(p) =>
                setDraft(
                  current === 'check'
                    ? { ...draft, check: p }
                    : { ...draft, ground: draft.ground.map((q, i) => (i === index ? p : q)) },
                )
              }
            />
          )}
          <details className="walk-notes">
            <summary>Use rectangular mat dimensions</summary>
            <p>
              Points 1–4 start at the top left and go clockwise in the mat's frame. The ground
              origin is its centre. Positive Y points to the top.
            </p>
            <div className="pair">
              <Entry
                label="Width (m)"
                value={mat[0]}
                min={0.01}
                max={1000}
                onChange={(n) => widths([n, mat[1]])}
              />
              <Entry
                label="Depth (m)"
                value={mat[1]}
                min={0.01}
                max={1000}
                onChange={(n) => widths([mat[0], n])}
              />
            </div>
            <button
              className="link"
              onClick={() =>
                setDraft({ ...draft, ground: [...rectangle(...mat), ...draft.ground.slice(4)] })
              }
            >
              Set first four coordinates
            </button>
          </details>
          <div className="actions mt-2">
            <button
              className="link"
              disabled={draft.ground.length >= 12}
              onClick={() => {
                setDraft({ ...draft, ground: [...draft.ground, [0, 0]] })
                select(control(draft.ground.length))
              }}
            >
              Add reference
            </button>
            {draft.ground.length > 4 && (
              <button className="link" onClick={reduce}>
                Remove last
              </button>
            )}
          </div>
          <label className="check">
            <input
              type="checkbox"
              checked={Boolean(draft.check)}
              onChange={(e) => {
                setDraft({ ...draft, check: e.currentTarget.checked ? [0, 0] : null })
                select(e.currentTarget.checked ? 'check' : 'base')
              }}
            />
            Independent ground check
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={draft.northDeg !== null}
              onChange={(e) => setDraft({ ...draft, northDeg: e.currentTarget.checked ? 0 : null })}
            />
            Known true bearing of +Y
          </label>
          {draft.northDeg !== null && (
            <Entry
              label="Clockwise from true north (°)"
              value={draft.northDeg}
              min={0}
              max={360}
              onChange={(northDeg) => setDraft({ ...draft, northDeg })}
            />
          )}
          <p className="note">
            Positive X points to the right of positive Y. With unknown north, the estimate only uses
            length.
          </p>
          {error && <Warning error={error} />}
          <button
            className="primary"
            disabled={Boolean(error)}
            onClick={() => apply(annotate(draft))}
          >
            Use calibration
          </button>
          <button
            className="link mt-2"
            onClick={() => {
              setDraft(draftOf(initial))
              reset()
              select('base')
            }}
          >
            Reset annotations
          </button>
        </div>
      </div>
    </Modal>
  )
}
