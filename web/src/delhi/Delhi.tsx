import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { ArrowLeftRight, Check, Footprints, MapPin, Search } from 'lucide-react'
import { calculate, message, read, readArea } from '../api'
import { Nearby } from '../components/Places'
import type { DelhiIndex, DelhiRoute, Place } from '../contracts'
import { matching, useOnline } from '../data'
import { distance, identicalPoint } from '../format'
import { useSpace } from '../state'
import { IconButton, Loading, Modal, Warning } from '../ui'
import {
  areaCode,
  checkIndex,
  checkRoute,
  makeIndex,
  pinName,
  walkingTime,
  type Spot,
} from './model'
import type { View } from './projection'
import DelhiMap from './DelhiMap'
import './delhi.css'

type Mode = 'areas' | 'walk' | 'nearby'
const modes = { areas: 'Neighbourhoods', walk: 'City walk', nearby: 'Nearby' } as const

function Overview({ route, speed }: { route: DelhiRoute; speed: number }) {
  return (
    <div role="status" className="delhi-overview">
      <p>Estimated distance and time</p>
      <div>
        <Footprints size={19} />
        <strong>{distance(route.distanceM)}</strong>about {walkingTime(route.durationSeconds)}
      </div>
      <p>
        At {(speed * 3.6).toFixed(1)} km/h on mapped paths. The path starts{' '}
        {distance(route.originSnapM)} from A and ends {distance(route.destinationSnapM)} from B.
      </p>
      <p className="delhi-caution">
        Sidewalks and bridge access may be unmapped. Check conditions before walking.
      </p>
      <p>Sunlight comparisons are local only.</p>
    </div>
  )
}

function Discovery({ index, walking }: { index: DelhiIndex; walking: boolean }) {
  const area = useSpace((s) => s.area)
  const switchArea = useSpace((s) => s.switchArea)
  const speed = useSpace((s) => s.walk.speedMps)
  const changed = useSpace((s) => Boolean(s.walk.edits.length || s.lens || s.frozen))
  const navigate = useNavigate()
  const catalog = useMemo(() => makeIndex(index.places), [index])
  const [term, setTerm] = useState('')
  const [count, showMore] = useState(12)
  const [origin, from] = useState<Spot>({ name: area.name, point: area.center })
  const [destination, to] = useState<Spot>()
  const [endpoint, changeEndpoint] = useState<'origin' | 'destination'>('destination')
  const [view, move] = useState<View>()
  const [route, draw] = useState<DelhiRoute>()
  const [error, fail] = useState('')
  const [busy, wait] = useState(false)
  const active = useRef<AbortController | null>(null)
  const search = useRef<HTMLInputElement>(null)
  const results = useMemo(() => catalog.search(term), [term, catalog])
  const pins = useMemo(
    () => (destination ? [origin, destination] : [origin]),
    [origin, destination],
  )
  const querying = Boolean(term.trim())
  const same = destination && identicalPoint(origin.point, destination.point)
  useLayoutEffect(() => () => active.current?.abort(), [])
  function clear() {
    active.current?.abort()
    active.current = null
    wait(false)
    draw(undefined)
    fail('')
  }
  function choose(spot: Spot, list = false) {
    clear()
    const selected = list ? spot : { ...spot, name: pinName(catalog.sorted, spot.point) }
    if (walking && endpoint === 'destination') to(selected)
    else {
      from(selected)
      if (!destination) changeEndpoint('destination')
    }
    if (list) {
      if (walking) move(undefined)
      else move({ center: spot.point, scale: 2 })
    }
    setTerm('')
    showMore(12)
    search.current?.blur()
  }
  function chooseResult(place: Place) {
    choose(place, true)
  }
  async function submit() {
    if (active.current) return
    const request = new AbortController()
    active.current = request
    fail('')
    wait(true)
    try {
      if (walking) {
        if (!destination || same) return
        const walk = { origin: origin.point, destination: destination.point, speedMps: speed }
        const { data } = await matching(
          calculate('routes/delhi', walk, request.signal),
          index.version,
        )
        if (request.signal.aborted) return
        draw(checkRoute(data))
        move(undefined)
      } else {
        const next = await readArea(areaCode(origin.point), request.signal)
        if (request.signal.aborted) return
        switchArea(next)
        navigate('/explore')
      }
    } catch (err) {
      if (!request.signal.aborted) fail(message(err))
    } finally {
      if (!request.signal.aborted) {
        active.current = null
        wait(false)
      }
    }
  }
  const target = endpoint === 'origin' ? 'start' : 'destination'
  return (
    <div className={'delhi-grid' + (querying ? ' searching' : '')}>
      <div className="delhi-input">
        {walking && (
          <div className="delhi-endpoints">
            <button
              type="button"
              aria-pressed={endpoint === 'origin'}
              onClick={() => {
                changeEndpoint('origin')
                search.current?.focus()
              }}
            >
              <span>A</span> <span className="truncate">{origin.name}</span>
              <span className="sr-only">Change city walk start</span>
            </button>
            <button
              type="button"
              aria-pressed={endpoint === 'destination'}
              onClick={() => {
                changeEndpoint('destination')
                search.current?.focus()
              }}
            >
              <span>B</span>{' '}
              <span className="truncate">{destination?.name ?? 'Choose destination'}</span>
              <span className="sr-only">Change city walk destination</span>
            </button>
            <IconButton
              icon={ArrowLeftRight}
              label="Swap city walk endpoints"
              disabled={!destination}
              onClick={() => {
                if (!destination) return
                clear()
                from(destination)
                to(origin)
              }}
            />
          </div>
        )}
        <label className="input-with-icon">
          <Search size={18} />
          <input
            type="search"
            ref={search}
            autoComplete="off"
            maxLength={120}
            aria-label={walking ? 'Search Delhi for a ' + target : 'Search all of Delhi'}
            placeholder={walking ? 'Search for a ' + target : 'Search all of Delhi'}
            value={term}
            onChange={(e) => {
              setTerm(e.currentTarget.value)
              showMore(12)
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.nativeEvent.isComposing && querying && results[0]) {
                e.preventDefault()
                chooseResult(results[0])
              }
            }}
          />
        </label>
      </div>
      <div className="delhi-list" key={term}>
        <p role="status">
          {querying
            ? results.length
              ? results.length + (results.length === 1 ? ' result' : ' results')
              : 'No matching places. Try a shorter name or drop a pin on the map.'
            : results.length
              ? 'Popular areas'
              : 'Choose any point inside the Delhi boundary.'}
        </p>
        {results.slice(0, count).map((p) => {
          const current = walking && endpoint === 'destination' ? destination : origin
          return (
            <button
              key={p.id}
              onClick={() => chooseResult(p)}
              aria-current={
                current && identicalPoint(current.point, p.point) ? 'location' : undefined
              }
            >
              <MapPin size={16} />
              <span>{p.name}</span> <small>{p.kind.replaceAll('_', ' ')}</small>
              {current && identicalPoint(current.point, p.point) && <Check size={15} />}
            </button>
          )
        })}
        {results.length > count && (
          <button className="link" onClick={() => showMore(count + 24)}>
            Show more places
          </button>
        )}
      </div>
      <DelhiMap
        index={index}
        places={catalog.sorted}
        walking={walking}
        route={route}
        pins={pins}
        view={view}
        move={move}
        choose={(spot) => choose(spot, 'id' in spot)}
        reject={() => fail('Choose a point inside the Delhi NCT boundary.')}
      />
      <div className="delhi-action">
        {walking ? (
          route ? (
            <Overview route={route} speed={speed} />
          ) : (
            <p>
              {same
                ? 'Choose two different points.'
                : 'Choose a ' + target + ' by name or on the map.'}{' '}
              City walks estimate time and distance only.
            </p>
          )
        ) : (
          <>
            <div role="status" className="delhi-selection">
              <MapPin size={17} />
              <strong>{origin.name}</strong>
            </div>
            <p>
              {changed
                ? 'Opening a neighbourhood starts a new study. Save any edits first.'
                : 'Choose a place or drop a pin for a local sunlight study.'}
            </p>
          </>
        )}
        {error && <Warning error={error} />}
        {!route && (
          <button
            className="primary"
            disabled={busy || (walking ? !destination || same : origin.point === area.center)}
            onClick={() => void submit()}
          >
            {busy ? (
              <Loading>{walking ? 'Finding a walk…' : 'Opening area…'}</Loading>
            ) : walking ? (
              'Find city walk'
            ) : (
              'Open neighbourhood'
            )}
          </button>
        )}
      </div>
    </div>
  )
}

export default function Delhi({ close, startWalk }: { close: () => void; startWalk: boolean }) {
  const online = useOnline()
  const area = useSpace((s) => s.area)
  const [mode, setMode] = useState<Mode>(!online ? 'nearby' : startWalk ? 'walk' : 'areas')
  const index = useQuery({
    queryKey: ['delhi-index'],
    staleTime: Infinity,
    enabled: mode !== 'nearby' && online,
    queryFn: async ({ signal }) => {
      const { data, meta } = await read('geography/delhi', signal)
      return checkIndex(data, meta.datasetVersion)
    },
  })
  return (
    <Modal title="Explore Delhi" close={close} wide={mode !== 'nearby'}>
      <div className="delhi-modes" role="group" aria-label="Search scope">
        {(Object.keys(modes) as Mode[]).map((key) => (
          <button type="button" key={key} aria-pressed={key === mode} onClick={() => setMode(key)}>
            {modes[key]}
          </button>
        ))}
      </div>
      {mode === 'nearby' ? (
        <>
          <p className="delhi-local">Places in {area.name}</p>
          <Nearby close={close} />
        </>
      ) : !online ? (
        <Warning error="Reconnect to explore Delhi. Nearby places are still available." />
      ) : index.error ? (
        <Warning error={index.error} action={() => void index.refetch()} />
      ) : index.data ? (
        <Discovery key={mode} index={index.data} walking={mode === 'walk'} />
      ) : (
        <Loading>Loading the Delhi map…</Loading>
      )}
    </Modal>
  )
}
