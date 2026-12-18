import { ArrowRight, Check, CloudFog, Sun } from 'lucide-react'
import { Link } from 'react-router'
import type { Route } from '../contracts'
import { useData, useLocked } from '../data'
import { colors, duration, wallTime } from '../format'
import { visibleRoutes } from '../map/geometry'
import { useSpace } from '../state'
import { Loading, Warning } from '../ui'
import '../styles/winter-walk.css'

function WalkCard({ route, recommended }: { route: Route; recommended: boolean }) {
  const name = route.preference === 'fastest' ? 'Fastest' : 'Sunnier'
  const exposure = [
    ['Sun', route.sunSeconds],
    ['Shade', route.shadeSeconds],
    ['Unknown', route.unknownSeconds],
    ['Night', route.nightSeconds],
  ] as const
  return (
    <article
      className="ww-card"
      aria-label={name}
      data-route-id={route.id}
      data-recommended={recommended}
      style={{ '--tone': colors[route.preference] } as React.CSSProperties}
    >
      <h3>
        <span className={'line-sample ' + route.preference} />
        {name}
      </h3>
      <strong>{duration(route.durationSeconds)}</strong>
      <span className="ww-pick">
        {recommended && (
          <>
            <Check size={14} /> Recommended
          </>
        )}
      </span>
      <div className="ww-bar" aria-hidden="true">
        {exposure.map(([label, seconds]) => (
          <span key={label} data-exposure={label} style={{ flexGrow: seconds }} />
        ))}
      </div>
      <dl>
        {exposure.map(
          ([label, seconds]) =>
            (label !== 'Night' || seconds > 0) && (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{duration(seconds)}</dd>
              </div>
            ),
        )}
      </dl>
    </article>
  )
}

function delta(value: number) {
  if (value > 0 && value < 0.5) return '<1 s'
  return (value > 0 ? '+' : '') + duration(value)
}

export default function WinterWalkPanel() {
  const { walk, displayComparison: display, moving, paths, result, page } = useData()
  const change = useSpace((s) => s.change)
  const locked = useLocked()
  const frozen = useSpace((s) => s.frozen)
  const scenario = walk.winterWalk?.weatherScenario
  const decision = display?.winterWalk
  const routes = visibleRoutes(display)
  const sunny = routes.find((route) => route.preference === 'sunniest')
  const pending = !frozen && (moving || paths.isFetching || paths.isPlaceholderData)
  const offline = !frozen && paths.fetchStatus === 'paused'
  const error = !frozen && paths.error
  return (
    <section className="winter-walk" aria-label="Winter Walk comparison">
      <div className="ww-top">
        <strong>{page === 'twin' ? 'Winter Walk' : 'Detour limit'}</strong>
        <span>Up to 3 min</span>
      </div>
      <fieldset disabled={locked} className="ww-toggle">
        <legend className="sr-only">Winter Walk weather scenario</legend>
        {(['clear', 'fog'] as const).map((weatherScenario) => (
          <button
            key={weatherScenario}
            aria-pressed={scenario === weatherScenario}
            onClick={() => change({ winterWalk: { weatherScenario } })}
          >
            {weatherScenario === 'clear' ? (
              <>
                <Sun size={17} /> Clear
              </>
            ) : (
              <>
                <CloudFog size={18} /> Fog
              </>
            )}
          </button>
        ))}
      </fieldset>
      <p className="ww-caption">Simulated fog · not live weather</p>
      {error ? (
        <Warning error={error} action={() => void paths.refetch()} />
      ) : offline ? (
        <Warning error="Offline. Reconnect to compare these walks." />
      ) : !decision || !routes.length ? (
        <Loading>Comparing winter walks…</Loading>
      ) : (
        <div aria-busy={pending}>
          {pending && (
            <p role="status" className="ww-updating">
              Updating · showing previous comparison
            </p>
          )}
          <div className={pending ? 'ww-stale' : undefined}>
            {sunny && (
              <div className="ww-deltas">
                <div>
                  <strong>{delta(sunny.addedSeconds)}</strong>Extra walking
                </div>
                <div>
                  <strong>{delta(sunny.gainedSunSeconds)}</strong>Extra modelled sun
                </div>
              </div>
            )}
            <p className="ww-reason" aria-live="polite">
              {decision.reason}
            </p>
            {decision.coverageWarnings.map((warning) => (
              <p className="ww-caution" key={warning}>
                {warning}
              </p>
            ))}
            <div className="ww-cards">
              {routes.map((route) => (
                <WalkCard
                  key={route.id}
                  route={route}
                  recommended={route.id === decision.recommendedRouteId}
                />
              ))}
            </div>
            <p className="ww-caption">
              Modelled clear-sky exposure
              {result && (
                <>
                  {' '}
                  · {wallTime(result.instantUtc)} IST · {result.source === 'aws' ? 'AWS' : 'Local'}
                </>
              )}
            </p>
            <details className="walk-notes">
              <summary>How this was estimated</summary>
              <p>
                {display?.candidateCount} candidate walks. Shadows are sampled as you arrive along
                each street. Most building heights are estimated. Extra sunlight includes time spent
                walking farther.
              </p>
              <p>
                Fog changes the advice only. Both walks keep their clear-sky exposure and travel
                time. Winterverse runs its own simulated weather.
              </p>
              <p>{display?.explanation}</p>
            </details>
          </div>
        </div>
      )}
      {page === 'route' && (
        <Link to="/twin" className="ww-twin">
          Change time or skyline in Twin <ArrowRight size={16} />
        </Link>
      )}
    </section>
  )
}
