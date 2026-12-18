import { ArrowUpRight, MapPin, Sun } from 'lucide-react'
import { useData } from '../data'
import { minutes, states } from '../format'
import { useSpace, thermalLayers } from '../state'
import { useLocked } from '../data'
import { layerInfo } from '../map/geometry'
import { Loading, Warning } from '../ui'
import PointView, { ToPoint } from './PointView'
import Weather from './Weather'
import WeatherLink from './WeatherLink'

export default function Thermal() {
  const { discovery, grid } = useData()
  const set = useSpace((s) => s.set)
  const frozen = useLocked()
  const thermal = useSpace((s) => s.thermal)
  const sort = useSpace((s) => s.sort)
  const space = useSpace((s) => s.space)
  const info = layerInfo[thermal]
  const places = discovery.data?.data.places
  return (
    <>
      <h1>Sunlit places</h1>
      <p className="intro">Find an outdoor spot with sunshine in the next 30 minutes.</p>
      <label className="field">
        Heatmap layer
        <select
          value={thermal}
          onChange={(e) =>
            set({ thermal: thermalLayers.find((key) => key === e.currentTarget.value) ?? 'winter' })
          }
        >
          {thermalLayers.map((key) => (
            <option key={key} value={key}>
              {layerInfo[key].name}
            </option>
          ))}
        </select>
      </label>
      <div className="heat-bar" />
      <div className="caption">
        <span>{info.min}</span>
        <span>{info.max}</span>
      </div>
      <p className="note">
        {thermal === 'direct'
          ? 'Instantaneous geometric exposure.'
          : thermal === 'daily'
            ? 'Modelled direct sun between sunrise and sunset.'
            : thermal === 'comfort'
              ? 'Simulated relative comfort from weather and exposure. No measured temperature or health guidance.'
              : 'Modelled over the next 30 minutes.'}{' '}
        Buildings and open ground use OpenStreetMap geometry. Gray areas may lack coverage.
      </p>
      {grid.error ? (
        <Warning error={grid.error} action={() => void grid.refetch()} />
      ) : (
        grid.isFetching && <Loading>Calculating grid…</Loading>
      )}
      <div className="panel-heading mt-5">
        <h3>Public spaces</h3>
        <select
          aria-label="Rank public spaces"
          className="compact"
          value={sort}
          onChange={(e) => set({ sort: e.currentTarget.value === 'next' ? 'next' : 'daily' })}
        >
          <option value="next">Next 30 min</option>
          <option value="daily">Longest daily sun</option>
        </select>
      </div>
      {discovery.error ? (
        <Warning error={discovery.error} action={() => void discovery.refetch()} />
      ) : !places ? (
        <Loading>Checking public spaces…</Loading>
      ) : places.length === 0 ? (
        <p className="note">No suitable public places found for this time. Try a different hour.</p>
      ) : (
        <ol className="space-list">
          {places.slice(0, 10).map((p, i) => (
            <li key={p.id} className={space?.id === p.id ? 'selected' : ''}>
              <button
                onClick={() =>
                  set({
                    space: p,
                    ...(!frozen && { point: p.point }),
                    command: { type: 'focus', point: p.point },
                    panel: 'normal',
                  })
                }
              >
                <span className="badge">{i + 1}</span>
                <span className="grow">
                  <strong>{p.name}</strong>
                  <small>{states[p.state]}</small>
                </span>
                <span className="space-time">
                  <Sun size={14} />
                  {minutes((sort === 'next' ? p.nextSunMinutes : p.dailySunMinutes) * 60)}
                </span>
                {space?.id === p.id ? <MapPin size={15} /> : <ArrowUpRight size={15} />}
              </button>
              {(space?.id === p.id || (i === 0 && !space)) && (
                <ToPoint point={p.point} label="Walk to this spot" />
              )}
            </li>
          ))}
        </ol>
      )}
      <Weather />
      <WeatherLink />
      <PointView />
      {grid.data && (
        <details className="panel-section">
          <summary>Grid readings ({grid.data.data.cells.length})</summary>
          <ol className="segments">
            {grid.data.data.cells.map((c) => (
              <li key={c.point.join(',')}>
                <button
                  className="link"
                  onClick={() =>
                    set({
                      ...(!frozen && { point: c.point }),
                      command: { type: 'focus', point: c.point },
                    })
                  }
                >
                  {c.point[1].toFixed(4)}, {c.point[0].toFixed(4)}
                </button>
                <span>
                  {thermal === 'direct' ? states[c.state] : info.value(c).toFixed(1) + info.unit}
                </span>
              </li>
            ))}
          </ol>
        </details>
      )}
    </>
  )
}
