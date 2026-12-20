import { ArrowUpRight, MapPin, ScanLine } from 'lucide-react'
import { useNavigate } from 'react-router'
import { useData, useLocked } from '../data'
import type { Coord, PointResult } from '../contracts'
import { minutes, pointString, states, wallTime } from '../format'
import { useSpace } from '../state'
import { Loading, Warning } from '../ui'

export function ToPoint({ point, label = 'Walk here' }: { point: Coord; label?: string }) {
  const locked = useLocked()
  const change = useSpace((s) => s.change)
  const navigate = useNavigate()
  const set = useSpace((s) => s.set)
  const available = useSpace((s) => s.area.routingAvailable !== false)
  if (!available) return null
  return (
    <button
      className="link"
      disabled={locked}
      onClick={() => {
        change({ destination: point })
        set({ panel: 'normal' })
        navigate('/route')
      }}
    >
      {label}
      <ArrowUpRight size={16} />
    </button>
  )
}
export function PointMetrics({ point }: { point: PointResult }) {
  return (
    <>
      <dl className="metrics">
        <dt>Now</dt>
        <dd>{states[point.state]}</dd>
        <dt>Sun today</dt>
        <dd>{minutes(point.dailySunMinutes * 60)}</dd>
        <dt>Sun in next 30 min</dt>
        <dd>{minutes(point.nextSunMinutes * 60)}</dd>
        <dt>With cloud attenuation</dt>
        <dd>{minutes(point.cloudAdjustedMinutes * 60)}</dd>
        <dt>Shade in next 30 min</dt>
        <dd>{point.shadePct.toFixed(1)}%</dd>
        <dt>Next transition</dt>
        <dd>{point.nextTransition ? wallTime(point.nextTransition) : 'None today'}</dd>
        <dt>Relative comfort</dt>
        <dd>{point.comfort.toFixed(0)}/100</dd>
      </dl>
      <div
        className="day-profile"
        role="img"
        aria-label={'Sun and shade today, ' + point.dailySunMinutes + ' minutes in direct sun'}
      >
        {point.timeline.map((v) => (
          <span
            key={v.time}
            className={v.state}
            title={wallTime(v.time) + ' · ' + states[v.state]}
          />
        ))}
      </div>
      {Boolean(point.timeline.length) && (
        <div className="caption">
          <span>{wallTime(point.timeline[0]!.time)}</span>
          <span>Daily sunlight</span>
          <span>{wallTime(point.timeline.at(-1)!.time)}</span>
        </div>
      )}
      <details className="walk-notes">
        <summary>Daily conditions by time</summary>
        <ol className="segments">
          {point.timeline.map((v) => (
            <li key={v.time}>
              {wallTime(v.time)} <span>{states[v.state]}</span>
            </li>
          ))}
        </ol>
      </details>
      {point.nearby && (
        <p className="note">
          Nearby at {pointString(point.nearby.point)}, the model finds{' '}
          {minutes(point.nearby.dailySunMinutes * 60)} of direct sun today.
        </p>
      )}
    </>
  )
}
export default function PointView() {
  const { ground, change, walk, page } = useData()
  const frozen = useSpace((s) => s.frozen)
  const set = useSpace((s) => s.set)
  const point = useSpace((s) => s.point)
  const inspect = useSpace((s) => s.inspect)
  const area = useSpace((s) => s.area)
  const locked = useLocked()
  const compare =
    page === 'twin' && walk.edits.length > 0 && !frozen && area.routingAvailable !== false
  const current = compare ? change : ground
  const result = compare ? change.data?.data.after.point : ground.data?.data
  return (
    <section className="point-view">
      <div className="panel-heading">
        <h3>Outdoor point</h3>
        <button
          className="link"
          disabled={locked}
          onClick={() => set({ picking: 'inspect', panel: 'peek' })}
        >
          <ScanLine size={15} />
          Pick on map
        </button>
      </div>
      <div className="compact-info">
        <span>
          <MapPin size={14} />
          {pointString(point)}
        </span>
        <ToPoint point={point} />
      </div>
      {current.error ? (
        <Warning
          error={current.error}
          action={frozen ? () => void current.refetch() : () => inspect(area.inspection)}
          actionLabel={frozen ? 'Retry' : 'Use demo point'}
        />
      ) : result ? (
        <PointMetrics point={result} />
      ) : (
        <Loading>Checking daily exposure…</Loading>
      )}
    </section>
  )
}
