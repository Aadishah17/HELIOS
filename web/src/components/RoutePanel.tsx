import { useState } from 'react'
import {
  Bookmark,
  ChevronRight,
  Clock3,
  Footprints,
  Minus,
  Plus,
  Route as RouteIcon,
  Scale,
  Share2,
  SlidersHorizontal,
  Sun,
  SunMedium,
  TreePine,
  Zap,
} from 'lucide-react'
import { useSpace } from '../state'
import { useLocked } from '../data'
import { useData } from '../data'
import type { Pref, Route } from '../contracts'
import { colors, distance, duration, minutes, names, selected, states, wallTime } from '../format'
import { clamp, visibleRoutes } from '../map/geometry'
import { IconButton, Loading, Modal, Warning } from '../ui'
import { Endpoints } from './Places'
import WeatherLink from './WeatherLink'

const preferences = { fastest: Zap, sunniest: Sun, shaded: TreePine, balanced: Scale }

function Preference() {
  const { walk } = useData()
  const change = useSpace((s) => s.change)
  const frozen = useLocked()
  const { unit, value } = walk.detour
  const max = unit === 'minutes' ? 15 : 100
  const step = unit === 'minutes' ? 1 : 5
  const update = (n: number) => change({ detour: { unit, value: clamp(n, 0, max) } })
  return (
    <fieldset disabled={Boolean(frozen)}>
      <legend className="sr-only">Walk preference</legend>
      <div className="pref-row">
        {(Object.keys(preferences) as Pref[]).map((k) => {
          const Icon = preferences[k]
          return (
            <button
              key={k}
              aria-pressed={walk.preference === k}
              style={{ '--tone': colors[k] } as React.CSSProperties}
              onClick={() => change({ preference: k })}
            >
              <Icon size={17} />
              {names[k]}
            </button>
          )
        })}
      </div>
      <div className="detour">
        <div>
          <label htmlFor="detour-value">Extra walking time</label>
          <button
            className="link"
            onClick={() =>
              change({
                detour:
                  unit === 'minutes'
                    ? { unit: 'percent', value: 25 }
                    : { unit: 'minutes', value: 3 },
              })
            }
          >
            {unit === 'minutes' ? 'Use 25% instead' : 'Use 3 min instead'}
          </button>
        </div>
        <div className="stepper">
          <IconButton
            icon={Minus}
            label="Less detour"
            disabled={value <= 0}
            onClick={() => update(value - step)}
          />
          <span>
            <input
              type="number"
              id="detour-value"
              value={value}
              min={0}
              max={max}
              step={1}
              onChange={(e) => update(Number(e.currentTarget.value))}
            />
            {unit === 'minutes' ? 'min' : '%'}
          </span>
          <IconButton
            icon={Plus}
            label="More detour"
            disabled={value >= max}
            onClick={() => update(value + step)}
          />
        </div>
      </div>
    </fieldset>
  )
}

function WalkRow({ route, open }: { route: Route; open: () => void }) {
  return (
    <button
      className="walk-row"
      style={{ '--tone': colors[route.preference] } as React.CSSProperties}
      onClick={open}
      title={'View ' + names[route.preference] + ' route details'}
    >
      <div className="walk-line">
        <strong>
          <span className={'line-sample ' + route.preference} />
          {names[route.preference]}
        </strong>
        <span className="mono">{minutes(route.durationSeconds)}</span>
      </div>
      <div className="row-metrics">
        <span>{distance(route.distanceM)}</span>
        <span>
          <SunMedium size={15} />
          {minutes(route.sunSeconds)} sun
        </span>
        <span>{Math.round(route.sunPct)}%</span>
      </div>
      <span className="exposure-progress" aria-hidden="true">
        <span style={{ width: route.sunPct + '%' }} />
        <i style={{ width: (route.unknownSeconds / route.durationSeconds) * 100 + '%' }} />
        <b style={{ width: ((route.nightSeconds ?? 0) / route.durationSeconds) * 100 + '%' }} />
      </span>
      {route.nightSeconds > 0 && <small>{duration(route.nightSeconds)} after dark</small>}
      <ChevronRight className="open-detail" size={17} />
    </button>
  )
}

export function WalkSummary({ inline = false }: { inline?: boolean }) {
  const { comparison, paths, moving } = useData()
  const set = useSpace((s) => s.set)
  const fastest = comparison?.routes[0]
  const best = selected(comparison)
  const layers = useSpace((s) => s.layers)
  const [detail, setDetail] = useState<Pref>()
  const chosen = comparison?.routes.find((r) => r.preference === detail)
  if (paths.fetchStatus === 'paused' && !comparison)
    return <Warning error="Offline. Reconnect to calculate this walk." />
  if (paths.error && !comparison)
    return <Warning error={paths.error} action={() => void paths.refetch()} />
  if (!comparison || !fastest || !best)
    return <Loading>{moving ? 'Previewing time…' : 'Comparing walks…'}</Loading>
  const gain = best.gainedSunSeconds
  const same = best.id === fastest.id
  const summary = !comparison.daylight
    ? 'No daylight. Showing the fastest walk.'
    : best.preference === 'fastest'
      ? 'The quickest walk takes ' + duration(best.durationSeconds) + '.'
      : same
        ? 'The fastest walk also wins for this preference.'
        : Math.abs(gain) < 0.5
          ? 'Same time in sunlight.'
          : (gain > 0 ? '+' : '−') +
            duration(Math.abs(gain)) +
            (gain > 0 ? ' more sun' : ' less sun')
  return (
    <div className={'walk-summary' + (inline ? ' inline' : '')}>
      <div className="gain" role="status">
        <Sun size={inline ? 18 : 22} aria-hidden="true" />
        <div>
          <strong>{summary}</strong>
          {comparison.daylight && best.preference !== 'fastest' && (
            <span>
              {same
                ? 'No extra walking time.'
                : best.addedSeconds < 0.5
                  ? 'No extra walking time'
                  : duration(best.addedSeconds) + ' extra walking'}
            </span>
          )}
        </div>
      </div>
      {!inline && (
        <>
          <div className="results-header">
            <span>Best found</span>
            <button
              className="link"
              onClick={() =>
                set({ layers: { ...layers, exposure: !layers.exposure, routes: true } })
              }
              aria-pressed={layers.exposure}
            >
              {layers.exposure ? 'Hide segments' : 'Show sun & shade'}
            </button>
          </div>
          <div className="walk-rows">
            {visibleRoutes(comparison).map((r) => (
              <WalkRow key={r.preference} route={r} open={() => setDetail(r.preference)} />
            ))}
          </div>
          <details className="walk-notes">
            <summary>How this was estimated</summary>
            <p>{comparison.explanation}</p>
            <p>
              {comparison.candidateCount} candidate walks. Sun percentage uses the whole walk,
              including unknown time. Blue represents shade and the hatched part is uncertain.
            </p>
          </details>
          {chosen && (
            <Modal title={names[chosen.preference] + ' walk'} close={() => setDetail(undefined)}>
              <dl className="metrics">
                <dt>Walking time</dt>
                <dd>{duration(chosen.durationSeconds)}</dd>
                <dt>Distance</dt>
                <dd>{distance(chosen.distanceM)}</dd>
                <dt>Direct sun</dt>
                <dd>{duration(chosen.sunSeconds)}</dd>
                <dt>Shade</dt>
                <dd>{duration(chosen.shadeSeconds)}</dd>
                <dt>Unknown</dt>
                <dd>{duration(chosen.unknownSeconds)}</dd>
                <dt>Night</dt>
                <dd>{duration(chosen.nightSeconds ?? 0)}</dd>
                <dt>Direct sun / total time</dt>
                <dd>{chosen.sunPct.toFixed(1)}%</dd>
                <dt>Added time</dt>
                <dd>{duration(chosen.addedSeconds)}</dd>
                <dt>Change in sun</dt>
                <dd>{duration(chosen.gainedSunSeconds)}</dd>
                <dt>Route ID</dt>
                <dd>{chosen.id}</dd>
              </dl>
              <h3>Walk segments</h3>
              <ol className="segments">
                {chosen.segments.map((s, i) => (
                  <li key={i}>
                    <span>
                      {i + 1}. {s.street || 'Path'}
                      <small>{states[s.state]}</small>
                    </span>
                    <span>
                      {distance(s.distanceM)}
                      <small>{duration(s.durationSeconds)}</small>
                    </span>
                  </li>
                ))}
              </ol>
            </Modal>
          )}
        </>
      )}
    </div>
  )
}

export default function RoutePanel() {
  const { walk, paths, moving, comparison } = useData()
  const set = useSpace((s) => s.set)
  const layers = useSpace((s) => s.layers)
  const frozen = useLocked()
  return (
    <>
      <div className="panel-heading">
        <h1>Plan your walk</h1>
        <IconButton
          icon={SlidersHorizontal}
          label="Walking settings"
          onClick={() => set({ dialog: 'settings' })}
        />
      </div>
      <div className="compact-info">
        <span>
          <Clock3 size={14} />
          {wallTime(walk.departure)} IST
        </span>
        <span>
          <Footprints size={14} />
          {(walk.speedMps * 3.6).toFixed(1)} km/h
        </span>
      </div>
      <Endpoints />
      <Preference />
      {!frozen && (
        <button
          type="button"
          className="primary compare"
          disabled={moving || paths.isFetching}
          onClick={() => {
            set({ command: { type: 'fit' }, layers: { ...layers, routes: true } })
            void paths.refetch()
          }}
        >
          <RouteIcon size={18} />
          {paths.isFetching ? 'Comparing…' : 'Compare walks'}
        </button>
      )}
      <button className="secondary mobile-editor" onClick={() => set({ panel: 'expanded' })}>
        <SlidersHorizontal size={16} />
        Adjust walk
      </button>
      <WalkSummary />
      {!frozen && (
        <div className="action-row">
          <button
            className="secondary"
            disabled={!comparison}
            onClick={() => set({ dialog: 'save' })}
          >
            <Bookmark size={17} />
            Save
          </button>
          <button
            className="secondary"
            disabled={!comparison}
            onClick={() => set({ dialog: 'share' })}
          >
            <Share2 size={17} />
            Share walk
          </button>
        </div>
      )}
      <WeatherLink />
    </>
  )
}
