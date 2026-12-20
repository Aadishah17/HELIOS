import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router'
import {
  ArrowUpRight,
  Camera,
  Compass,
  Footprints,
  Snowflake,
  Sun,
  TreePine,
  TriangleAlert,
} from 'lucide-react'
import { useData, useOnline } from '../data'
import { type Control, useSpace } from '../state'
import { localDay, wallTime } from '../format'
import { Modal } from '../ui'
import Offline from './Offline'

const toggles: Record<Control, string> = {
  routes: 'Walks and endpoints',
  paths: 'Walking paths',
  buildings: 'Buildings',
  shadows: 'Ground shadows',
  labels: 'Street and route names',
  exposure: 'Sun and shade segments',
}
export default function Options() {
  const dialog = useSpace((s) => s.dialog)
  const online = useOnline()
  const set = useSpace((s) => s.set)
  const area = useSpace((s) => s.area)
  const layers = useSpace((s) => s.layers)
  const lowPower = useSpace((s) => s.lowPower)
  const frozen = useSpace((s) => s.frozen)
  const change = useSpace((s) => s.change)
  const { walk, result, shadows, network, paths, page, study, grid, report } = useData()
  const winter = useSpace((s) => s.study === 'winterverse')
  const nav = useNavigate()
  const [clock, tick] = useState(Date.now())
  useEffect(() => {
    if (dialog !== 'diagnostics') return
    const interval = window.setInterval(() => tick(Date.now()), 1000)
    return () => window.clearInterval(interval)
  }, [dialog])
  function close() {
    set({ dialog: null })
  }
  if (dialog === 'settings')
    return (
      <Modal title="Walk settings" close={close}>
        <div className="form">
          <label htmlFor="speed">
            Walking speed <output>{walk.speedMps.toFixed(2)} m/s</output>
          </label>
          <input
            id="speed"
            type="range"
            disabled={Boolean(frozen) || !online}
            min=".6"
            max="2.5"
            step=".05"
            value={walk.speedMps}
            onChange={(e) => change({ speedMps: +e.currentTarget.value })}
          />
          <div className="caption">
            <span>Slow</span>
            <span>Brisk</span>
          </div>
          <label htmlFor="spacing">
            Distance between samples <output>{walk.spacingM} m</output>
          </label>
          <input
            id="spacing"
            type="range"
            disabled={Boolean(frozen) || !online}
            min="2"
            max="20"
            value={walk.spacingM}
            onChange={(e) => change({ spacingM: +e.currentTarget.value })}
          />
          <p>Closer spacing samples more points along the walk and takes longer to calculate.</p>
          <label className="check">
            <input
              type="checkbox"
              checked={lowPower}
              onChange={(e) => set({ lowPower: e.currentTarget.checked })}
            />
            Reduce map detail
          </label>
          <p>
            Hide roof outlines and reduce rendering resolution. Route calculations stay the same.
          </p>
        </div>
        <Offline />
        <button className="primary" onClick={close}>
          Done
        </button>
      </Modal>
    )
  if (dialog === 'layers')
    return (
      <Modal title="Map layers" close={close}>
        <div className="layers-form">
          {(Object.keys(toggles) as Control[]).map((k) => (
            <label className="check" key={k}>
              <input
                type="checkbox"
                checked={layers[k]}
                onChange={(e) => set({ layers: { ...layers, [k]: e.currentTarget.checked } })}
              />
              {toggles[k]}
            </label>
          ))}
        </div>
        <p className="note">
          These switches affect the view only. The route always uses the full analytical model.
        </p>
        <button className="primary" onClick={close}>
          Done
        </button>
      </Modal>
    )
  if (dialog === 'help')
    return (
      <Modal title="Find a sunnier walk" close={close}>
        <ul className="guide">
          <li>
            <Compass />
            <div>
              <strong>Explore Delhi</strong>
              <p>
                Use the header search to open a neighbourhood, choose a point on the Delhi map or
                find nearby places. City walk estimates distance and time across neighbourhoods.
                Launch Demo returns to Connaught Place.
              </p>
            </div>
          </li>
          <li>
            <Footprints />
            <div>
              <strong>Route</strong>
              <p>
                Choose two places, set an extra walking allowance and compare time in direct sun. A
                dashed line marks the fastest path.
              </p>
            </div>
          </li>
          <li>
            <Sun />
            <div>
              <strong>Twin</strong>
              <p>
                Move the clock or place a virtual tower. Tap a building for its height source and an
                outdoor estimate nearby.
              </p>
            </div>
          </li>
          <li>
            <Snowflake />
            <div>
              <strong>Winterverse</strong>
              <p>
                In Twin, simulate a cold wave and compare 24 hours of heating, electricity, shelter
                use and vehicle delays. Adjust assumptions or try a 50-storey building.
              </p>
            </div>
          </li>
          <li>
            <Camera />
            <div>
              <strong>Lens</strong>
              <p>
                Use physical measurements or calibrate a photo locally. Only measurements go to the
                server.
              </p>
            </div>
          </li>
          <li>
            <TreePine />
            <div>
              <strong>Thermal</strong>
              <p>
                Find public places with the most sunshine in the next 30 minutes. Check conditions
                on site.
              </p>
            </div>
          </li>
          <li>
            <Compass />
            <div>
              <strong>Map controls</strong>
              <p>
                Drag to pan. Right-drag or use two fingers to orbit. On the focused map, use arrow
                keys to pan, + and − to zoom. Use Shift and arrows to tilt or turn in 3D.
              </p>
            </div>
          </li>
        </ul>
        <div className="note">
          <TriangleAlert size={17} />
          Modelled daylight on level ground. {area.estimatedPct.toFixed(1)}% of building heights are
          estimated. Trees, temporary barriers and street safety may differ. Verify crossings and
          access in person.
        </div>
        <button
          className="primary"
          onClick={() => {
            nav('/route')
            close()
          }}
        >
          Plan a walk <ArrowUpRight size={17} />
        </button>
      </Modal>
    )
  if (dialog === 'diagnostics') {
    const active = page === 'twin' && winter ? study : page === 'thermal' ? grid : paths
    const meta =
      frozen?.meta ?? active.data?.meta ?? result ?? shadows.data?.meta ?? network.data?.meta
    return (
      <Modal title="Calculation details" close={close}>
        {meta && (
          <>
            <dl className="metrics">
              <dt>Source</dt>
              <dd>
                {meta.source === 'aws' ? 'AWS Lambda' : 'Local API'}
                {meta.cacheHit ? ' (cached)' : ''}
              </dd>
              <dt>Operation</dt>
              <dd>
                {frozen
                  ? 'Snapshot'
                  : active === study && study.data
                    ? 'Winterverse simulation'
                    : active === grid && grid.data
                      ? 'Thermal grid'
                      : result
                        ? 'Walk comparison'
                        : shadows.data
                          ? 'Shadows'
                          : 'Street network'}
              </dd>
              {report && (
                <>
                  <dt>Simulation model</dt>
                  <dd>{report.modelVersion}</dd>
                </>
              )}
              <dt>Calculated</dt>
              <dd>
                {localDay(meta.generatedAt)} {wallTime(meta.generatedAt, true)} IST
              </dd>
              <dt>Age</dt>
              <dd>
                {Math.max(0, Math.round((clock - new Date(meta.generatedAt).getTime()) / 1000))} s
              </dd>
              <dt>Dataset</dt>
              <dd>{meta.datasetVersion}</dd>
              <dt>Model</dt>
              <dd>{meta.modelVersion}</dd>
              <dt>Schema</dt>
              <dd>{meta.schemaVersion}</dd>
              <dt>Zone</dt>
              <dd>{meta.zone}</dd>
            </dl>
            <p className="note">
              Calculation ID <code className="break-all">{meta.calculationId}</code>
            </p>
            {meta.warnings.map((w) => (
              <p className="note" key={w}>
                {w}
              </p>
            ))}
          </>
        )}
        <p className="note">
          Building heights estimated for {area.estimatedPct.toFixed(1)}% of footprints. Occlusion
          outside the mapped buffer may be missing at low sun angles.
        </p>
        <a
          className="link"
          href="https://www.openstreetmap.org/copyright"
          target="_blank"
          rel="noreferrer"
        >
          {area.attribution}
        </a>
        {import.meta.env.PROD && (
          <a className="link" href="/NOTICES.txt" target="_blank" rel="noreferrer">
            Font and software licences
          </a>
        )}
        {online && !frozen && (
          <button
            className="primary"
            disabled={active.isFetching}
            onClick={() => {
              void active.refetch()
              close()
            }}
          >
            Refresh {active === study ? 'simulation' : active === grid ? 'grid' : 'comparison'}
          </button>
        )}
      </Modal>
    )
  }
  return null
}
