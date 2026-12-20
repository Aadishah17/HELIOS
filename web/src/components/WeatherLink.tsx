import { CloudSun, ChevronRight } from 'lucide-react'
import { useNavigate } from 'react-router'
import { useSpace } from '../state'
import { useData } from '../data'
import { duration, selected } from '../format'

export default function WeatherLink() {
  const { report, walk, comparison, page } = useData()
  const set = useSpace((s) => s.set)
  const nav = useNavigate()
  const available = useSpace((s) => s.area.routingAvailable !== false)
  if (!available) return null
  const { airC, fogPct, cloudPct } = walk.weather
  const route = selected(comparison)
  const matched = route && report?.routeId === route.id
  return (
    <button
      className="weather-link"
      onClick={() => {
        set({ study: 'winterverse', panel: 'normal' })
        nav('/twin')
      }}
    >
      <CloudSun size={19} className="gold" />
      <span>
        Winterverse · Simulated
        <small>
          {airC} °C · {cloudPct}% cloud · {fogPct}% fog
        </small>
        {matched && (
          <small>
            {page === 'thermal'
              ? 'Point comfort ' + report.pointComfort.toFixed(0) + '/100'
              : 'Walk comfort ' +
                report.routeComfort.toFixed(0) +
                '/100 · ' +
                duration(report.routeAdjustedSunSeconds) +
                ' with cloud'}
          </small>
        )}
      </span>
      <ChevronRight size={17} />
    </button>
  )
}
