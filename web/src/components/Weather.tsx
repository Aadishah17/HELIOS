import { type Weather as Conditions } from '../contracts'
import { useSpace } from '../state'
import { useLocked } from '../data'

const controls: Record<keyof Conditions, [string, string, number, number]> = {
  cloudPct: ['Cloud cover', '%', 0, 100],
  windMps: ['Wind', ' m/s', 0, 40],
  humidityPct: ['Humidity', '%', 0, 100],
  airC: ['Air temperature', ' °C', -20, 60],
  fogPct: ['Fog', '%', 0, 100],
}
export default function Weather() {
  const change = useSpace((s) => s.change)
  const current = useSpace((s) => s.walk.weather)
  const frozen = useLocked()
  return (
    <details className="panel-section">
      <summary>Simulated weather</summary>
      <fieldset disabled={Boolean(frozen)} className="form">
        {(Object.keys(controls) as Array<keyof Conditions>).map((key) => {
          const [name, unit, min, max] = controls[key]
          return (
            <div key={key}>
              <label htmlFor={key}>
                {name}
                <output>
                  {current[key]}
                  {unit}
                </output>
              </label>
              <input
                type="range"
                id={key}
                min={min}
                max={max}
                step={key === 'airC' || key === 'windMps' ? 0.1 : 1}
                value={current[key]}
                onChange={(e) =>
                  change({ weather: { ...current, [key]: Number(e.currentTarget.value) } })
                }
              />
            </div>
          )
        })}
        <p>
          Fog changes visibility. Clouds attenuate direct sunlight. Wind, humidity and air
          temperature affect relative comfort. No weather input rotates shadows.
        </p>
      </fieldset>
    </details>
  )
}
