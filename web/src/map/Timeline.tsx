import { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight, Clock3, Pause, Play, Sunrise, Sunset } from 'lucide-react'
import { useData } from '../data'
import { datePart, dayMinute, indiaNow, setMinute, wallTime } from '../format'
import { useSpace } from '../state'
import { useLocked } from '../data'
import { IconButton } from '../ui'

export default function Timeline() {
  const { walk, exact, profile } = useData()
  const frozen = useLocked()
  const playing = useSpace((s) => s.playing)
  const speed = useSpace((s) => s.speed)
  const set = useSpace((s) => s.set)
  const change = useSpace((s) => s.change)
  const instant = walk.departure
  const now = dayMinute(instant)
  const [prev, setPrev] = useState(exact)
  useEffect(() => {
    if (exact) setPrev(exact)
  }, [exact])
  const events = exact ?? (prev && datePart(prev.sunrise) === datePart(instant) ? prev : null)
  const samples = profile.data?.data.samples ?? []
  const scale = Math.max(1, ...samples.map((p) => p.elevationDeg))
  const curve = samples
    .filter((s) => s.elevationDeg > 0)
    .map((s) => [dayMinute(s.time) / 14.4, 1 - (100 * s.elevationDeg) / scale / 100])
  const path = curve.length ? 'M' + curve.map(([x, y]) => x + ',' + (y! * 30 + 3)).join('L') : ''
  const x = (now / 1439) * 100
  const start = events ? dayMinute(events.sunrise) / 14.4 : curve[0]?.[0]
  const end = events ? dayMinute(events.sunset) / 14.4 : curve.at(-1)?.[0]
  function go(value: number) {
    set({ playing: false })
    change({ departure: setMinute(instant, value) })
  }
  useEffect(() => {
    if (!playing || frozen) return
    const timer = window.setTimeout(() => {
      const target = Math.min(1439, now + speed * 2)
      change({ departure: setMinute(instant, target) })
      if (target === 1439) set({ playing: false })
    }, 110)
    return () => window.clearTimeout(timer)
  }, [playing, speed, now, instant, set, change, frozen])
  return (
    <section className="timeline float" aria-label="Sunlight timeline">
      <div className="player">
        <IconButton
          label="Previous hour"
          disabled={Boolean(frozen) || now === 0}
          icon={ChevronLeft}
          onClick={() => go(now - 60)}
        />
        <IconButton
          label={playing ? 'Pause playback' : 'Play sunlight'}
          disabled={Boolean(frozen)}
          className="play"
          icon={playing ? Pause : Play}
          onClick={() => {
            if (now === 1439) change({ departure: setMinute(instant, 0) })
            set({ playing: !playing })
          }}
        />
        <IconButton
          label="Next hour"
          disabled={Boolean(frozen) || now === 1439}
          icon={ChevronRight}
          onClick={() => go(now + 60)}
        />
        <select
          aria-label="Playback speed"
          className="speed"
          value={speed}
          onChange={(e) => set({ speed: Number(e.currentTarget.value) })}
        >
          {[0.5, 1, 2, 5].map((n) => (
            <option key={n} value={n}>
              {n}×
            </option>
          ))}
        </select>
      </div>
      <div className="time-strip">
        <div className="sun-times">
          <span>
            <Sunrise size={15} /> <span>Sunrise</span> {events ? wallTime(events.sunrise) : '—'}
          </span>
          <strong>{wallTime(instant)}</strong>
          <span>
            <span>Sunset</span> {events ? wallTime(events.sunset) : '—'} <Sunset size={15} />
          </span>
        </div>
        <div
          className="solar-track"
          style={
            {
              '--progress': x + '%',
              '--from': (start ?? 0) + '%',
              '--to': (end ?? 0) + '%',
            } as React.CSSProperties
          }
        >
          <svg viewBox="0 0 100 37" preserveAspectRatio="none" aria-hidden="true">
            <defs>
              <linearGradient id="solar-tint" x1="0" y1="0" x2="0" y2="1">
                <stop stopColor="#ffb547" stopOpacity=".36" />
                <stop offset="1" stopColor="#ffb547" stopOpacity=".04" />
              </linearGradient>
            </defs>
            {path && (
              <>
                <path d={path + ' V35 H' + curve[0]![0] + ' Z'} fill="url(#solar-tint)" />
                <path
                  d={path}
                  stroke="#ffbf63"
                  strokeOpacity=".85"
                  strokeWidth="1.5"
                  vectorEffect="non-scaling-stroke"
                  fill="none"
                />
              </>
            )}
          </svg>
          <div className="scrub-bg" />
          <input
            type="range"
            aria-label="Local time"
            aria-valuetext={wallTime(instant)}
            disabled={Boolean(frozen)}
            min={0}
            max={1439}
            value={now}
            step={1}
            onChange={(e) => go(Number(e.currentTarget.value))}
          />
        </div>
        <div className="hour-labels" aria-hidden="true">
          {['00', '03', '06', '09', '12', '15', '18', '21', '24'].map((n) => (
            <span key={n}>{n}</span>
          ))}
        </div>
      </div>
      <button
        type="button"
        title="Reset to now in India"
        disabled={Boolean(frozen)}
        className="now"
        onClick={() => {
          set({ playing: false })
          change({ departure: indiaNow() })
        }}
      >
        <Clock3 size={15} />
        Now
      </button>
    </section>
  )
}
