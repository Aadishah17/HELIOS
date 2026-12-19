import { useState } from 'react'
import { ChartSpline, CloudFog, Flame, Home, Zap } from 'lucide-react'
import { useData, useOnline } from '../data'
import { localDay, wallTime } from '../format'
import { useSpace } from '../state'
import { Loading, Warning } from '../ui'
import Weather from '../components/Weather'
import Controls from './Controls'
import Chart, { type ChartSelection } from './Chart'
import Report, { UrbanEffects } from './Report'
import { presentTotal } from './model'

function Status() {
  const { study, report, paths, moving } = useData()
  const online = useOnline()
  const frozen = useSpace((s) => s.frozen)
  const area = useSpace((s) => s.area)
  const inspect = useSpace((s) => s.inspect)
  const info = frozen?.meta ?? study.data?.meta
  if (report && info) {
    const at = frozen?.data.createdAt ?? info.generatedAt
    return (
      <p className="source-note">
        {!online ? 'Offline copy · ' : ''}
        {frozen ? 'Saved snapshot' : info.cacheHit ? 'Cached simulation' : 'Simulated'} ·{' '}
        {info.source === 'local' ? 'Local API' : 'AWS'} · {localDay(at)} {wallTime(at, true)} IST ·{' '}
        {report.modelVersion}
      </p>
    )
  }
  if (frozen)
    return (
      <p className="note">
        This snapshot has no recorded hourly study. Recalculate with current conditions to start
        one.
      </p>
    )
  if (!online) return <Warning error="Offline. Reconnect to run this simulation." />
  if (paths.error) return <Warning error={paths.error} action={() => void paths.refetch()} />
  if (study.error)
    return (
      <>
        <Warning error={study.error} action={() => void study.refetch()} />
        <button className="link" onClick={() => inspect(area.inspection)}>
          Use demo point
        </button>
      </>
    )
  return <Loading>{moving ? 'Previewing time…' : 'Simulating 24 hours…'}</Loading>
}

export default function Winterverse() {
  const { report } = useData()
  const [detail, open] = useState(false)
  const [selection, select] = useState<ChartSelection>({
    hour: 0,
    metric: 'heatDemandKwh',
    view: 'runs',
  })
  const totals = report?.scenario.totals
  return (
    <section aria-label="Winterverse simulation" className="winter-study">
      <div className="panel-heading">
        <h3>Winterverse</h3>
        <span className="simulation-label">Simulated</span>
      </div>
      <Controls />
      <Weather />
      {report && totals && (
        <>
          <div className="panel-heading">
            <h3>24-hour simulation</h3>
          </div>
          <dl className="winter-summary">
            <dt>
              <Flame size={16} />
              Heat demand
            </dt>
            <dd>{presentTotal('heatDemandKwh', totals.heatDemandKwh)} kWh heat</dd>
            <dt>
              <Zap size={16} />
              Electricity used
            </dt>
            <dd>{presentTotal('electricityKwh', totals.electricityKwh)} kWh</dd>
            <dt>
              <Home size={16} />
              Peak occupants
            </dt>
            <dd>
              {totals.peakOccupancy >= 1 && !Number.isInteger(totals.peakOccupancy) ? '≈ ' : ''}
              {presentTotal('peakOccupancy', totals.peakOccupancy)} /{' '}
              {report.settings.shelterCapacity}
            </dd>
            <dt>
              <CloudFog size={16} />
              Max vehicle delay
            </dt>
            <dd>{presentTotal('maxDelayMinutes', totals.maxDelayMinutes)} min</dd>
          </dl>
          <button className="primary" onClick={() => open(true)}>
            <ChartSpline size={17} />
            Explore hourly effects
          </button>
        </>
      )}
      <Status />
      {report && (
        <>
          <Chart report={report} selection={selection} select={select} compact />
          <details className="walk-notes">
            <summary>How the effects are linked</summary>
            <p>{report.explanation}</p>
            <ul className="assumptions">
              {report.assumptions.map((v, i) => (
                <li key={i}>{v}</li>
              ))}
            </ul>
          </details>
          <UrbanEffects report={report} />
          {detail && (
            <Report
              report={report}
              selection={selection}
              select={select}
              close={() => open(false)}
            />
          )}
        </>
      )}
      <p className="note">
        Illustrative model. No live weather, energy, shelter availability or traffic observations
        are used.
      </p>
    </section>
  )
}
