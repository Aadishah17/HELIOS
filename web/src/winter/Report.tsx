import { useLayoutEffect, useRef, useState } from 'react'
import { ArrowUpRight, CloudFog, Flame, Home, Sun, Zap } from 'lucide-react'
import { useNavigate } from 'react-router'
import type { WinterReport, WinterTotals } from '../contracts'
import { duration, localDay, selected, wallTime } from '../format'
import { Modal } from '../ui'
import { watchOverflow } from '../scroll'
import { useData } from '../data'
import { useSpace } from '../state'
import {
  difference,
  hourly,
  lineNames,
  present,
  presentTotal,
  series,
  totals,
  type HourMetric,
} from './model'
import Chart, { type ChartSelection } from './Chart'

function Chain({ report, hour }: { report: WinterReport; hour: number }) {
  const h = report.scenario.hours[hour]!
  const settings = report.settings
  return (
    <section className="effects">
      <h3>{wallTime(h.time)} · Linked effects</h3>
      <ol>
        <li>
          <Sun />
          <div>
            <strong>{present(h.airC)} °C outside</strong>
            <p>
              {present(h.facadeSunPct)}% of sampled façades in sun. {present(h.solarGainKwh)} kWh of
              solar heat gain.
            </p>
          </div>
        </li>
        <li>
          <Flame />
          <div>
            <strong>{present(h.heatDemandKwh)} kWh heat needed</strong>
            <p>
              {present(h.deliveredHeatKwh)} delivered and {present(h.unmetHeatKwh)} unmet. Indoor
              target {settings.setpointC} °C.
            </p>
          </div>
        </li>
        <li>
          <Zap />
          <div>
            <strong>{present(h.electricityKwh)} kWh electricity</strong>
            <p>
              {present(h.baseElectricityKwh)} base + {present(h.heatingElectricityKwh)} heating.{' '}
              {present(h.shortfallKwh)} kWh shortfall against {present(settings.gridLimitKw)} kW
              supply. {h.capacityHit ? 'Grid constrained.' : 'No grid constraint.'}
            </p>
          </div>
        </li>
        <li>
          <CloudFog />
          <div>
            <strong>{present(h.delayMinutes)} min extra per vehicle</strong>
            <p>
              Fog proxy {present(h.fogPct)}%. {present(h.inTransit)} people in transit. Vehicle
              delays can defer shelter arrivals. Walking time stays independent.
            </p>
          </div>
        </li>
        <li>
          <Home />
          <div>
            <strong>
              About {present(Math.round(h.occupancy))} of {present(settings.shelterCapacity)}{' '}
              shelter places
            </strong>
            <p>
              {present(h.requests)} requests, {present(h.arrivals)} arrivals and{' '}
              {present(h.departures)} departures. {present(h.waiting)} waiting.{' '}
              {h.occupancy >= settings.shelterCapacity
                ? 'Simulated shelter full.'
                : 'Below simulated capacity.'}
            </p>
          </div>
        </li>
      </ol>
      <p className="note">
        Unmet heat can increase requests in the next hour. Each hour carries forward remaining
        occupants, waiting people and delayed arrivals. All counts are simulated expectations.
      </p>
    </section>
  )
}

function ResultsTable({ report, selection }: { report: WinterReport; selection: ChartSelection }) {
  const [view, setView] = useState<'total' | 'chosen' | 'day'>('total')
  const scroller = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => watchOverflow(scroller.current!), [])
  const { metric, hour } = selection
  const row = (
    key: string,
    name: string,
    unit: string,
    [base = 0, weather = 0, edited = 0]: number[],
    total?: keyof WinterTotals,
  ) => (
    <tr key={key}>
      <th scope="row">
        {name}
        <small>{unit}</small>
      </th>
      <td>{total ? presentTotal(total, base) : present(base)}</td>
      <td>{total ? presentTotal(total, weather) : present(weather)}</td>
      <td>{total ? presentTotal(total, edited) : present(edited)}</td>
      <td>{difference(base, weather)}</td>
      <td>{difference(weather, edited)}</td>
    </tr>
  )
  return (
    <section className="winter-table">
      <div className="actions">
        <button className="chip" aria-pressed={view === 'total'} onClick={() => setView('total')}>
          24 h totals
        </button>
        <button className="chip" aria-pressed={view === 'chosen'} onClick={() => setView('chosen')}>
          Hour {hour + 1}
        </button>
        <button className="chip" aria-pressed={view === 'day'} onClick={() => setView('day')}>
          All hours
        </button>
      </div>
      <div
        className="table-scroll"
        ref={scroller}
        role="region"
        aria-label="Simulation values by run"
        tabIndex={0}
      >
        <table>
          <caption>
            {view === 'day'
              ? hourly[metric][0] + ' · all times IST'
              : view === 'total'
                ? '24-hour totals and peaks'
                : wallTime(report.scenario.hours[hour]!.time) + ' IST · hourly values'}
          </caption>
          <thead>
            <tr>
              <th scope="col">{view === 'day' ? 'Local time' : 'Measure'}</th>
              {series.map((s) => (
                <th scope="col" key={s}>
                  {lineNames[s]}
                </th>
              ))}
              <th scope="col">Weather Δ</th>
              <th scope="col">Skyline Δ</th>
            </tr>
          </thead>
          <tbody>
            {view === 'day'
              ? report.scenario.hours.map((h, i) =>
                  row(
                    h.time,
                    wallTime(h.time),
                    hourly[metric][1],
                    series.map((s) => report[s].hours[i]![metric]),
                  ),
                )
              : view === 'chosen'
                ? (Object.keys(hourly) as HourMetric[]).map((k) =>
                    row(
                      k,
                      ...hourly[k],
                      series.map((s) => report[s].hours[hour]![k]),
                    ),
                  )
                : (Object.keys(totals) as (keyof WinterTotals)[]).map((k) =>
                    row(
                      k,
                      ...totals[k],
                      series.map((s) => report[s].totals[k]),
                      k,
                    ),
                  )}
          </tbody>
        </table>
      </div>
      <p className="note">
        Weather Δ holds the skyline fixed. Skyline Δ holds the weather fixed. Changes use unrounded
        values. Differences between percentages are in percentage points.
      </p>
    </section>
  )
}

export function UrbanEffects({ report }: { report: WinterReport }) {
  const { comparison } = useData()
  const active = selected(comparison)
  const set = useSpace((s) => s.set)
  const nav = useNavigate()
  return (
    <section className="urban-effects">
      <h3>Neighbourhood impact</h3>
      <p className="note">
        Same weather, before and after skyline edits. Estimates use {report.facadeCount} exterior
        samples and {report.parkCount} public parks.
      </p>
      <table className="impact">
        <caption>Simulated park sun · minutes</caption>
        <thead>
          <tr>
            <th scope="col">Park</th>
            <th scope="col">Before</th>
            <th scope="col">After</th>
          </tr>
        </thead>
        <tbody>
          {report.parkChanges.map((park) => (
            <tr key={park.name}>
              <th scope="row">
                {park.name}
                <small>{park.sampleCount} outdoor points</small>
              </th>
              <td>{present(park.beforeMinutes)}</td>
              <td>{present(park.afterMinutes)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <dl className="metrics">
        <dt>Mean park sun</dt>
        <dd>
          {present(report.parkSunMinutesBefore)} → {present(report.parkSunMinutesAfter)} min
        </dd>
        <dt>Solar heat gain</dt>
        <dd>
          {difference(report.weatherOnly.totals.solarGainKwh, report.scenario.totals.solarGainKwh)}{' '}
          kWh heat
        </dd>
        <dt>Heating demand</dt>
        <dd>
          {difference(
            report.weatherOnly.totals.heatDemandKwh,
            report.scenario.totals.heatDemandKwh,
          )}{' '}
          kWh heat
        </dd>
        <dt>Point comfort</dt>
        <dd>{present(report.pointComfort)}/100</dd>
        <dt>Walk comfort</dt>
        <dd>{present(report.routeComfort)}/100</dd>
        {active?.id === report.routeId && (
          <>
            <dt>Direct sun on walk</dt>
            <dd>{duration(active.sunSeconds)}</dd>
          </>
        )}
        <dt>With cloud attenuation</dt>
        <dd>{duration(report.routeAdjustedSunSeconds)}</dd>
      </dl>
      <p className="note">
        Comfort is a relative index. Park sun uses five-minute samples on a 12 m grid. First-storey
        exterior probes approximate sunlight without measured indoor window geometry.
      </p>
      <div className="action-row">
        <button
          className="secondary"
          onClick={() => {
            set({ thermal: 'comfort' })
            nav('/thermal')
          }}
        >
          Comfort map <ArrowUpRight size={16} />
        </button>
        <button className="secondary" onClick={() => nav('/route')}>
          Walks <ArrowUpRight size={16} />
        </button>
      </div>
    </section>
  )
}

type DetailProps = {
  report: WinterReport
  selection: ChartSelection
  select: (next: ChartSelection) => void
  close: () => void
}
export default function Report({ report, selection, select, close }: DetailProps) {
  const { walk } = useData()
  const { durationHours } = report.settings
  return (
    <Modal title="Winterverse · Simulated" wide close={close}>
      <div className="study-caption">
        <strong>
          24 h from {localDay(walk.departure)}, {wallTime(walk.departure)} IST
        </strong>
        <span>
          {durationHours} h event ·{' '}
          {durationHours <= 21
            ? '3 h recovery'
            : durationHours === 24
              ? 'recovery after day one'
              : 'partial recovery shown'}{' '}
          · model {report.modelVersion}
        </span>
      </div>
      <p className="note">
        Clear reference at {report.settings.baselineC} °C, 1 m/s wind and 45% humidity.{' '}
        {walk.edits.length === 0
          ? 'No skyline edits. The two weather runs match.'
          : `The same weather applies before and after ${walk.edits.length} skyline ${walk.edits.length === 1 ? 'edit' : 'edits'}.`}
      </p>
      <div className="study-body">
        <Chart report={report} selection={selection} select={select} />
        <Chain report={report} hour={selection.hour} />
      </div>
      <ResultsTable report={report} selection={selection} />
      <UrbanEffects report={report} />
      <details className="panel-section">
        <summary>Model assumptions and limits</summary>
        <p className="note">{report.explanation}</p>
        <ul className="assumptions">
          {report.assumptions.map((v, i) => (
            <li key={i}>{v}</li>
          ))}
        </ul>
      </details>
      <button className="secondary wide-action" onClick={close}>
        Back to Twin
      </button>
    </Modal>
  )
}
