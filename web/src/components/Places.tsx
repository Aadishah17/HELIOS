import { useMemo, useState } from 'react'
import { ArrowLeftRight, ArrowRight, Crosshair, MapPin, Search } from 'lucide-react'
import { useNavigate } from 'react-router'
import { useSpace } from '../state'
import { useLocked } from '../data'
import { placeName } from '../format'
import type { Place } from '../contracts'
import { Modal } from '../ui'

type Endpoint = 'origin' | 'destination'
export function PlacePicker({ endpoint, close }: { endpoint?: Endpoint; close: () => void }) {
  const area = useSpace((s) => s.area)
  return (
    <Modal
      title={
        endpoint === 'origin'
          ? 'Start your walk'
          : endpoint
            ? 'Choose a destination'
            : 'Search ' + area.name
      }
      close={close}
    >
      <Nearby {...(endpoint && { endpoint })} close={close} />
    </Modal>
  )
}

export function Nearby({ endpoint, close }: { endpoint?: Endpoint; close: () => void }) {
  const area = useSpace((s) => s.area)
  const frozen = useLocked()
  const set = useSpace((s) => s.set)
  const change = useSpace((s) => s.change)
  const navigate = useNavigate()
  const [term, setTerm] = useState('')
  const choices = useMemo(
    () =>
      area.places.filter((p) =>
        (p.name + ' ' + p.kind).toLocaleLowerCase().includes(term.toLocaleLowerCase().trim()),
      ),
    [term, area.places],
  )
  function choose(place: Place, target?: Endpoint) {
    if (target) {
      change({ [target]: place.point })
      navigate('/route')
    } else {
      set({
        command: { type: 'focus', point: place.point },
        ...(!frozen && { point: place.point, building: null }),
      })
      navigate('/explore')
    }
    set({ panel: 'normal' })
    close()
  }
  return (
    <>
      <label className="input-with-icon">
        <Search size={18} />
        <input
          aria-label="Search places"
          type="search"
          placeholder="Find a street or place"
          value={term}
          onChange={(e) => setTerm(e.currentTarget.value)}
        />
      </label>
      {endpoint && (
        <button
          className="link mt-3"
          onClick={() => {
            set({ picking: endpoint, panel: 'peek' })
            close()
          }}
        >
          <Crosshair size={17} />
          Set on map
        </button>
      )}
      <div className="place-list">
        {choices.length ? (
          choices.map((p) => (
            <div key={p.id}>
              <button onClick={() => choose(p, endpoint)}>
                <MapPin size={17} />
                <span>
                  {p.name}
                  <small>{p.kind.replaceAll('_', ' ')}</small>
                </span>
              </button>
              {!endpoint && !frozen && area.routingAvailable !== false ? (
                <div className="actions">
                  <button
                    className="badge"
                    title="Set as start"
                    aria-label={'Start at ' + p.name}
                    onClick={() => choose(p, 'origin')}
                  >
                    A
                  </button>
                  <button
                    className="badge"
                    title="Set as destination"
                    aria-label={'Walk to ' + p.name}
                    onClick={() => choose(p, 'destination')}
                  >
                    B
                  </button>
                </div>
              ) : (
                <ArrowRight className="muted" size={16} />
              )}
            </div>
          ))
        ) : (
          <p>No results in this area. Try a shorter name or select a point on the map.</p>
        )}
      </div>
    </>
  )
}
export function Endpoints() {
  const area = useSpace((s) => s.area)
  const walk = useSpace((s) => s.walk)
  const change = useSpace((s) => s.change)
  const frozen = useLocked()
  const [active, pick] = useState<Endpoint>()
  return (
    <div className="endpoints">
      {(['origin', 'destination'] as const).map((key, i) => {
        const name = placeName(area.places, walk[key])
        return (
          <button
            className="endpoint"
            key={key}
            onClick={() => pick(key)}
            disabled={Boolean(frozen)}
            title={name}
          >
            <span className="sr-only">Choose {key}. </span>
            <span className={'badge ' + key}>{i ? 'B' : 'A'}</span>
            <span>{name}</span>
          </button>
        )
      })}
      <button
        className="swap"
        title="Swap endpoints"
        aria-label="Swap endpoints"
        disabled={Boolean(frozen)}
        onClick={() => change({ origin: walk.destination, destination: walk.origin })}
      >
        <ArrowLeftRight size={15} style={{ transform: 'rotate(90deg)' }} />
      </button>
      {active && <PlacePicker endpoint={active} close={() => pick(undefined)} />}
    </div>
  )
}
