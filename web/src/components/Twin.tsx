import { useNavigate } from 'react-router'
import { Snowflake } from 'lucide-react'
import Winterverse from '../winter/Winterverse'
import { TowerPreset } from '../winter/Controls'
import { presets as winterWeather } from '../winter/model'
import '../winter/study.css'
import {
  Building2,
  ChevronRight,
  Compass,
  Crosshair,
  Footprints,
  Move,
  Plus,
  Redo2,
  RotateCcw,
  Trash2,
  Undo2,
} from 'lucide-react'
import { useSpace } from '../state'
import { useData, useLocked } from '../data'
import { datePart, duration, minutes, pointString, selected, setMinute, wallTime } from '../format'
import type { Edit, Weather as Conditions } from '../contracts'
import { IconButton, Loading, Warning } from '../ui'
import PointView from './PointView'
import WinterWalkPanel from './WinterWalkPanel'
import Weather from './Weather'
import { inside, shifted } from '../map/geometry'

const presets: Record<string, [string | undefined, number, Partial<Conditions>]> = {
  'Winter morning': ['12-17', 480, {}],
  'Winter afternoon': ['12-17', 900, { airC: 18 }],
  'Dense fog': [undefined, 510, { fogPct: 80, humidityPct: 92, cloudPct: 65 }],
  'Cold wave': [undefined, 480, winterWeather.wave],
  'Clear day': [undefined, 720, { cloudPct: 0, fogPct: 0 }],
  'Summer afternoon': ['06-21', 885, { airC: 36, windMps: 3, humidityPct: 45 }],
  Nighttime: [undefined, 1250, {}],
}
function Presets() {
  const { walk } = useData()
  const area = useSpace((s) => s.area)
  const change = useSpace((s) => s.change)
  const frozen = useLocked()
  const set = useSpace((s) => s.set)
  return (
    <label className="field">
      Scene preset
      <select
        disabled={Boolean(frozen)}
        value=""
        onChange={(e) => {
          const preset = presets[e.currentTarget.value]
          if (!preset) return
          const [season, time, weather] = preset
          const date = season ? walk.departure.slice(0, 5) + season : datePart(walk.departure)
          set({ playing: false })
          change({
            departure: setMinute(date, time),
            weather: { ...area.demo.weather, ...weather },
          })
        }}
      >
        <option value="" disabled>
          Change season or weather
        </option>
        {Object.keys(presets).map((k) => (
          <option key={k}>{k}</option>
        ))}
      </select>
    </label>
  )
}
function BuildingInfo() {
  const building = useSpace((s) => s.building)
  const area = useSpace((s) => s.area)
  const { exact } = useData()
  if (!building)
    return (
      <p className="note">
        Select a building for its height, source and shadow length. {area.estimatedPct.toFixed(1)}%
        of mapped heights are estimates.
      </p>
    )
  const source = {
    recorded: 'Recorded height',
    levels: 'Estimated from floors',
    category: 'Estimated from category',
    fallback: 'Default estimate',
  }
  return (
    <section className="panel-section">
      <h3>{building.name || 'Mapped building'}</h3>
      <dl className="metrics">
        <dt>Height</dt>
        <dd>{building.heightM.toFixed(1)} m</dd>
        <dt>Levels</dt>
        <dd>{building.levels ?? 'Unknown'}</dd>
        <dt>Source</dt>
        <dd>{source[building.source]}</dd>
        <dt>Shadow length</dt>
        <dd>
          {exact?.lengthMultiplier
            ? (exact.lengthMultiplier * building.heightM).toFixed(1) + ' m'
            : '—'}
        </dd>
        <dt>Shadow bearing</dt>
        <dd>{exact?.shadowBearingDeg?.toFixed(1) ?? '—'}°</dd>
      </dl>
      <p className="note">
        Outdoor point near the longest wall. No measured windows or interior geometry, so the
        estimate applies only to the ground.
      </p>
    </section>
  )
}
const dimensions = {
  heightM: ['Height', 1, 200, 'm'],
  widthM: ['Width', 3, 80, 'm'],
  lengthM: ['Length', 3, 80, 'm'],
  rotationDeg: ['Rotation', 0, 360, '°'],
} as const
function Editor() {
  const { walk } = useData()
  const { edits } = walk
  const set = useSpace((s) => s.set)
  const area = useSpace((s) => s.area)
  const undo = useSpace((s) => s.undo)
  const redo = useSpace((s) => s.redo)
  const canUndo = useSpace((s) => s.before.length > 0)
  const canRedo = useSpace((s) => s.after.length > 0)
  const frozen = useLocked()
  const active = useSpace((s) => s.activeEdit)
  const edit = useSpace((s) => s.edit)
  const tower = edits.find((e) => e.id === active) ?? edits[0]
  const update = (patch: Partial<Edit>) => {
    if (tower)
      edit(
        edits.map((e) => (e.id === tower.id ? { ...e, ...patch } : e)),
        tower.id,
      )
  }
  const nudge = (x: number, y: number) => {
    if (tower) update({ center: shifted(tower.center, x, y) })
  }
  const demo = edits.some((e) => e.id === area.parcel.id)
  return (
    <fieldset disabled={Boolean(frozen)} className="editor">
      <div className="panel-heading">
        <h3>Virtual buildings</h3>
        <div className="actions">
          <IconButton label="Undo" icon={Undo2} disabled={!canUndo} onClick={undo} />
          <IconButton label="Redo" icon={Redo2} disabled={!canRedo} onClick={redo} />
          <IconButton
            label="Reset skyline"
            disabled={!edits.length}
            icon={RotateCcw}
            onClick={() => edit([])}
          />
        </div>
      </div>
      {edits.length < 3 && (
        <div className="action-row">
          {!demo && (
            <button
              className="primary"
              onClick={() => {
                edit([...edits, area.parcel], area.parcel.id)
                set({ point: area.inspection, building: null, command: { type: 'fit' } })
              }}
            >
              <Plus size={17} />
              Add demo tower
            </button>
          )}
          <button className="secondary" onClick={() => set({ picking: 'add', panel: 'peek' })}>
            <Crosshair size={16} />
            Place on map
          </button>
        </div>
      )}
      <TowerPreset highOnly />
      {tower && (
        <>
          <div className="actions mt-3">
            {edits.map((t, i) => (
              <button
                className="chip"
                key={t.id}
                aria-pressed={t.id === tower.id}
                onClick={() =>
                  set({ activeEdit: t.id, command: { type: 'focus', point: t.center } })
                }
              >
                Tower {i + 1}
              </button>
            ))}
            <IconButton
              className="ml-auto"
              label="Move building on map"
              icon={Move}
              onClick={() => set({ picking: 'move', panel: 'peek' })}
            />
            <IconButton
              label="Remove building"
              icon={Trash2}
              onClick={() => edit(edits.filter((e) => e.id !== tower.id))}
            />
          </div>
          <div className="form">
            {(Object.keys(dimensions) as Array<keyof typeof dimensions>).map((k) => {
              const [label, min, max, unit] = dimensions[k]
              return (
                <div key={k}>
                  <label htmlFor={k}>
                    {label}
                    <output>
                      {tower[k]}
                      {unit === 'm' ? ' m' : '°'}
                    </output>
                  </label>
                  <input
                    type="range"
                    min={min}
                    max={max}
                    id={k}
                    value={tower[k]}
                    onChange={(e) => update({ [k]: Number(e.currentTarget.value) })}
                  />
                </div>
              )
            })}
          </div>
          <details className="walk-notes">
            <summary>Fine-tune position</summary>
            <p>{pointString(tower.center)} · Move one metre</p>
            <div className="actions">
              <button className="chip" onClick={() => nudge(0, 1)}>
                North
              </button>
              <button className="chip" onClick={() => nudge(1, 0)}>
                East
              </button>
              <button className="chip" onClick={() => nudge(0, -1)}>
                South
              </button>
              <button className="chip" onClick={() => nudge(-1, 0)}>
                West
              </button>
            </div>
          </details>
        </>
      )}
      <p className="note">
        Shadow study only. The walking network stays unchanged. Avoid existing buildings and paths.
      </p>
    </fieldset>
  )
}

function Impact() {
  const { change } = useData()
  const undo = useSpace((s) => s.undo)
  const study = change.data?.data
  if (change.error) return <Warning error={change.error} action={undo} actionLabel="Undo change" />
  if (!study) return <Loading>Comparing the original skyline…</Loading>
  const first = selected(study.before.comparison)
  const second = selected(study.after.comparison)
  const delta = study.fixedAfter.sunSeconds - study.fixedBefore.sunSeconds
  return (
    <section className="panel-section">
      <h3>Skyline impact</h3>
      <p className="note">
        Same date, time and walk settings. Fixed path uses the original recommendation.
      </p>
      <table className="impact">
        <thead>
          <tr>
            <th>Measure</th>
            <th>Before</th>
            <th>After</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th>Shade (m²)</th>
            <td>{Math.round(study.before.shadedAreaM2).toLocaleString('en-IN')}</td>
            <td>{Math.round(study.after.shadedAreaM2).toLocaleString('en-IN')}</td>
          </tr>
          <tr>
            <th>Point sun today</th>
            <td>{minutes(study.before.point.dailySunMinutes * 60)}</td>
            <td>{minutes(study.after.point.dailySunMinutes * 60)}</td>
          </tr>
          <tr>
            <th>Point comfort</th>
            <td>{study.before.point.comfort.toFixed(1)}/100</td>
            <td>{study.after.point.comfort.toFixed(1)}/100</td>
          </tr>
          <tr>
            <th>Fixed walk sun</th>
            <td>{duration(study.fixedBefore.sunSeconds)}</td>
            <td>{duration(study.fixedAfter.sunSeconds)}</td>
          </tr>
          {first && second && (
            <tr>
              <th>Best walk sun</th>
              <td>{duration(first.sunSeconds)}</td>
              <td>{duration(second.sunSeconds)}</td>
            </tr>
          )}
        </tbody>
      </table>
      <p className="note">
        {Math.abs(delta) < 0.5
          ? 'No change on the fixed path.'
          : duration(Math.abs(delta)) +
            (delta < 0 ? ' less' : ' more') +
            ' direct sun on the fixed path.'}{' '}
        {first?.id === second?.id
          ? 'The recommended path is unchanged.'
          : 'The recommended path changed.'}
      </p>
      <details className="walk-notes">
        <summary>Changed segments</summary>
        <ol className="segments">
          {study.fixedBefore.segments.map((s, i) => {
            const next = study.fixedAfter.segments[i]
            return next && next.state !== s.state ? (
              <li key={i}>
                <span>
                  {i + 1}. {s.street || 'Path'}
                </span>
                <span>
                  {s.state} → {next.state}
                </span>
              </li>
            ) : null
          })}
        </ol>
        {Math.abs(delta) < 0.5 && <p>No material sunlight change.</p>}
      </details>
    </section>
  )
}

function Reconstruction() {
  const lens = useSpace((s) => s.lens)
  const area = useSpace((s) => s.area)
  if (!lens) return null
  const c = lens.candidate
  const outside = !inside(lens.input.location, area.bounds)
  return (
    <section className="panel-section">
      <h3>{outside ? 'Reference scene outside this map' : 'Reconstructed shadow'}</h3>
      <svg
        viewBox="0 0 180 128"
        className="reference-diagram"
        role="img"
        aria-label={
          'Reconstructed shadow at ' + c.shadowBearingDeg.toFixed(1) + ' degrees from true north'
        }
      >
        <circle cx="90" cy="64" r="49" stroke="#527bce" fill="#101827" />
        <text x="90" y="12" fill="#f8fafc" textAnchor="middle" fontSize="12">
          N
        </text>
        <g transform={`rotate(${c.shadowBearingDeg} 90 64)`}>
          <path d="M84 64L87 20H93L96 64Z" fill="#527bce" />
          <circle cx="90" cy="106" r="5" fill="#ffd580" />
        </g>
        <circle cx="90" cy="64" r="5" fill="#f8fafc" />
      </svg>
      <p className="note">
        {wallTime(c.time, true)} IST. Shadow {c.shadowBearingDeg.toFixed(1)}° from true north. Solar
        elevation {c.elevationDeg.toFixed(1)}°. Window {wallTime(c.start, true)} to{' '}
        {wallTime(c.end, true)}.
      </p>
      {outside && (
        <p className="note">
          The diagram uses the measured location. The neighbourhood map remains in {area.name} at
          the same local time.
        </p>
      )}
    </section>
  )
}

export default function Twin({ explore }: { explore: boolean }) {
  const { walk, exact } = useData()
  const area = useSpace((s) => s.area)
  const frozen = useSpace((s) => s.frozen)
  const nav = useNavigate()
  const study = useSpace((s) => s.study)
  const set = useSpace((s) => s.set)
  const canRoute = area.routingAvailable !== false
  const winter = !explore && canRoute && study === 'winterverse'
  return (
    <>
      <h1>{explore ? area.name : 'City Twin'}</h1>
      {explore ? (
        <p className="intro">{area.city} · Select a street or building to inspect its sunlight.</p>
      ) : canRoute ? (
        <div className="action-row study-tabs">
          <button
            className="secondary"
            aria-pressed={!winter}
            onClick={() => set({ study: 'skyline' })}
          >
            <Building2 size={17} />
            Skyline
          </button>
          <button
            className="secondary"
            aria-pressed={winter}
            onClick={() => set({ study: 'winterverse' })}
          >
            <Snowflake size={17} />
            Winterverse
          </button>
        </div>
      ) : null}
      <Reconstruction />
      {!explore && canRoute && walk.winterWalk && <WinterWalkPanel />}
      {winter ? (
        <Winterverse />
      ) : (
        <>
          {!explore && (
            <>
              <Editor />
              {canRoute && walk.edits.length > 0 && !frozen && <Impact />}
            </>
          )}
          <Presets />
          <Weather />
        </>
      )}
      {exact && (
        <section className="panel-section">
          <h3>
            <Compass size={17} /> Sun position
          </h3>
          <dl className="metrics">
            <dt>Azimuth</dt>
            <dd>{exact.azimuthDeg.toFixed(1)}°</dd>
            <dt>Elevation</dt>
            <dd>{exact.elevationDeg.toFixed(1)}°</dd>
            <dt>Solar noon</dt>
            <dd>{wallTime(exact.solarNoon)}</dd>
            <dt>Daylight</dt>
            <dd>
              {Math.floor(exact.daylightSeconds / 3600)} h{' '}
              {Math.floor((exact.daylightSeconds % 3600) / 60)} min
            </dd>
          </dl>
        </section>
      )}
      <BuildingInfo />
      <PointView />
      <div className="action-row">
        <button className="secondary" onClick={() => nav('/route')}>
          <Footprints size={17} />
          Route
          <ChevronRight size={16} />
        </button>
        {(explore || winter) && (
          <button
            className="secondary"
            onClick={() => {
              set({ study: 'skyline' })
              nav('/twin')
            }}
          >
            <Building2 size={17} />
            Edit skyline
          </button>
        )}
        {canRoute && !explore && !winter && (
          <button className="secondary" onClick={() => set({ study: 'winterverse' })}>
            <Snowflake size={17} />
            Study effects
          </button>
        )}
      </div>
    </>
  )
}
