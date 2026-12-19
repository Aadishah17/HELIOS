import { useId } from 'react'
import type { WinterReport } from '../contracts'
import { localDay, wallTime } from '../format'
import { clamp } from '../map/geometry'
import {
  delta,
  difference,
  hourly,
  hourName,
  lineColors,
  lineNames,
  present,
  series,
  type HourMetric,
} from './model'

export type ChartSelection = { hour: number; metric: HourMetric; view: 'runs' | 'skyline' }
type Props = {
  report: WinterReport
  selection: ChartSelection
  select: (next: ChartSelection) => void
  compact?: boolean
}

export default function Chart({ report, selection, select, compact = false }: Props) {
  const { hour, metric, view } = selection
  const [name, unit] = hourly[metric]
  const skyline = view === 'skyline'
  const changeUnit = unit === '%' ? 'percentage points' : unit
  const displayUnit = skyline ? changeUnit : unit
  const id = useId()
  const samples = report.scenario.hours
  const count = samples.length
  // Isolate the skyline at each hour before rounding any of the displayed values.
  const changes = samples.map((h, i) => delta(report.weatherOnly.hours[i]![metric], h[metric]))
  const values = skyline ? changes : series.flatMap((s) => report[s].hours.map((h) => h[metric]))
  const max = Math.max(...values, 0)
  const min = Math.min(...values, 0)
  const unchanged = skyline && max === min
  const top = max === min ? 1 : max
  const bottom = unchanged ? -1 : min
  const width = compact ? 300 : 550
  const height = compact ? 95 : 145
  const now = samples[hour]!
  const reading = skyline ? difference(0, changes[hour]!) : present(now[metric])
  const measure = skyline ? 'Skyline change in ' + name.toLowerCase() : name
  const format = (value: number) => (skyline ? difference(0, value) : present(value))
  const interval = width / count
  const x = (i: number) => (skyline ? (i + 0.5) * interval : (i * width) / (count - 1))
  const y = (n: number) => (height * (top - n)) / (top - bottom)
  const shape = (run: (typeof series)[number]) =>
    report[run].hours
      .map((h, i) => (i ? 'L' : 'M') + x(i).toFixed(2) + ' ' + y(h[metric]).toFixed(2))
      .join(' ')
  return (
    <section className="winter-chart" aria-label={'Hourly simulation of ' + name}>
      <div className="chart-heading">
        <select
          aria-label="Hourly measure"
          value={metric}
          onChange={(e) => select({ ...selection, metric: e.currentTarget.value as HourMetric })}
        >
          {(Object.keys(hourly) as HourMetric[]).map((key) => (
            <option key={key} value={key}>
              {hourly[key][0]} ({hourly[key][1]})
            </option>
          ))}
        </select>
        <div role="group" aria-label="Chart view" className="chart-view">
          <button
            className="chip"
            aria-pressed={!skyline}
            onClick={() => select({ ...selection, view: 'runs' })}
          >
            All runs
          </button>
          <button
            className="chip"
            aria-pressed={skyline}
            onClick={() => select({ ...selection, view: 'skyline' })}
          >
            <span aria-hidden="true">Δ</span> Skyline change
          </button>
        </div>
      </div>
      {skyline ? (
        <p className="series-key">
          {unchanged ? 'No skyline change over 24 hours.' : 'With edits minus weather only'}
        </p>
      ) : (
        <div className="series-key">
          {series.map((key) => (
            <span key={key}>
              <i className={key} style={{ borderColor: lineColors[key] }} />
              {lineNames[key]}
            </span>
          ))}
        </div>
      )}
      <div
        className="graph"
        onPointerDown={(e) => {
          const r = e.currentTarget.getBoundingClientRect()
          if (r.width <= 0) return
          const position = (e.clientX - r.left) / r.width
          select({
            ...selection,
            hour: clamp(
              skyline ? Math.floor(position * count) : Math.round(position * (count - 1)),
              0,
              count - 1,
            ),
          })
        }}
      >
        <svg
          role="img"
          aria-label={
            unchanged
              ? name + ' has no skyline change over 24 hours.'
              : measure +
                ' from ' +
                format(min) +
                ' to ' +
                format(max) +
                ' ' +
                displayUnit +
                '. Use simulation hour to read each value.'
          }
          viewBox={`0 0 ${width} ${height}`}
          preserveAspectRatio="none"
        >
          <defs>
            <linearGradient id={id} x1="0" x2="0" y1="0" y2="1">
              <stop stopColor="#ffb547" stopOpacity=".22" />
              <stop offset="1" stopColor="#ffb547" stopOpacity=".02" />
            </linearGradient>
          </defs>
          {[0, 0.25, 0.5, 0.75, 1].map((f) => (
            <path
              key={f}
              d={'M0 ' + height * f + 'h' + width}
              stroke="#52637b"
              strokeOpacity={0.43}
            />
          ))}
          {skyline ? (
            <>
              <path
                d={'M0 ' + y(0) + 'h' + width}
                stroke="#b2bfd0"
                vectorEffect="non-scaling-stroke"
              />
              {changes.map((change, i) => (
                <rect
                  key={i}
                  x={x(i) - interval * 0.36}
                  width={interval * 0.72}
                  y={Math.min(y(0), y(change))}
                  height={Math.abs(y(0) - y(change))}
                  fill={change < 0 ? lineColors.baseline : lineColors.scenario}
                  opacity={i === hour ? 1 : 0.75}
                />
              ))}
            </>
          ) : (
            <>
              <path
                d={shape('scenario') + 'L' + width + ' ' + height + 'H0Z'}
                fill={'url(#' + id + ')'}
              />
              {[...series].reverse().map((key, i) => (
                <path
                  key={key}
                  d={shape(key)}
                  fill="none"
                  stroke={lineColors[key]}
                  strokeWidth={i === 0 ? 3.2 : 2}
                  strokeDasharray={i === 0 ? undefined : i === 1 ? '7 6' : '2 7'}
                  strokeLinejoin="round"
                  strokeLinecap="round"
                  vectorEffect="non-scaling-stroke"
                />
              ))}
            </>
          )}
          <path d={'M' + x(hour) + ' 0V' + height} stroke="#cbd7e8" strokeDasharray="3 4" />
          <circle
            cx={x(hour)}
            cy={y(skyline ? changes[hour]! : now[metric])}
            r={5}
            stroke="#172135"
            strokeWidth={2}
            fill={skyline ? '#fff' : '#ffcf78'}
          />
        </svg>
        {skyline ? (
          <span className="graph-ceiling">
            {unchanged ? '0' : format(min) + ' to ' + format(max)} {displayUnit}
          </span>
        ) : (
          <>
            <span className="graph-ceiling">
              {present(top)} {unit}
            </span>
            <span className="graph-floor">{present(min)}</span>
          </>
        )}
      </div>
      <div className="graph-times" aria-hidden="true">
        {[0, 6, 12, 18, 23].map((i) => (
          <span key={i}>{hourName(samples[i]!.time)}</span>
        ))}
      </div>
      <label htmlFor={id + '-hour'}>
        Simulation hour{' '}
        <strong>
          {hour + 1} / {count}
        </strong>
      </label>
      <input
        id={id + '-hour'}
        type="range"
        min="0"
        max={count - 1}
        value={hour}
        aria-valuetext={
          localDay(now.time) +
          ' ' +
          wallTime(now.time) +
          ' IST, ' +
          (skyline ? 'skyline change ' : '') +
          reading +
          ' ' +
          displayUnit
        }
        onChange={(e) => select({ ...selection, hour: e.currentTarget.valueAsNumber })}
      />
      <div className="hour-result">
        <span>
          {localDay(now.time)} · {wallTime(now.time)} IST
        </span>
        <strong>
          {reading} {displayUnit}
        </strong>
      </div>
      <div className="series-values">
        {series.map((key) => (
          <div key={key}>
            <span>{lineNames[key]}</span>
            <strong style={{ color: lineColors[key] }}>
              {present(report[key].hours[hour]![metric])}
            </strong>
          </div>
        ))}
      </div>
      {!compact && (
        <p className="note">
          Weather change{' '}
          {difference(
            report.baseline.hours[hour]![metric],
            report.weatherOnly.hours[hour]![metric],
          )}{' '}
          {changeUnit} · Skyline change {difference(0, changes[hour]!)} {changeUnit}.
        </p>
      )}
    </section>
  )
}
