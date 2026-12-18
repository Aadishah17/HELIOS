import { useState } from 'react'
import { Building2, RotateCcw, Settings2 } from 'lucide-react'
import { useSpace } from '../state'
import { useLocked } from '../data'
import { same } from '../format'
import { Modal, Warning } from '../ui'
import type { WinterInputs } from '../contracts'
import { checkInputs, constants, fields, labels, presets, studyEdit, weatherPreset } from './model'
import defaults from './defaults.json'

function Assumptions({ close }: { close: () => void }) {
  const winter = useSpace((s) => s.winter)
  const set = useSpace((s) => s.set)
  const frozen = useLocked()
  const [error, show] = useState<string>()
  const [reset, restore] = useState(false)
  const values = reset ? defaults : winter
  return (
    <Modal title="Simulation assumptions" close={close}>
      <p className="note">
        Illustrative neighbourhood values. The simulated event begins at departure. Weather returns
        to the reference over three hours.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          const data = new FormData(e.currentTarget)
          const next = Object.fromEntries(
            fields.map((k) => [k, Number(data.get(k))]),
          ) as WinterInputs
          const message = checkInputs(next)
          if (message) {
            show(message)
            return
          }
          if (!frozen) set({ winter: next })
          close()
        }}
      >
        <fieldset className="winter-fields" key={String(reset)} disabled={Boolean(frozen)}>
          {fields.map((key) => {
            const [name, min, max, integer] = constants[key]
            return (
              <label className="field" key={key}>
                {name}
                <input
                  type="number"
                  required
                  min={min}
                  max={max}
                  step={integer ? 1 : 'any'}
                  name={key}
                  defaultValue={values[key]}
                />
              </label>
            )
          })}
        </fieldset>
        <p className="note">
          A coefficient of performance (COP) of 2 supplies two units of heat per unit of heating
          electricity. Shelter figures are expected people. Travel time is for vehicles.
        </p>
        {error && <Warning error={error} />}
        {!frozen && (
          <div className="action-row">
            <button
              className="secondary"
              type="button"
              onClick={(e) => {
                restore(true)
                show(undefined)
                e.currentTarget.form?.reset()
              }}
            >
              <RotateCcw size={16} />
              Defaults
            </button>
            <button className="primary">Apply settings</button>
          </div>
        )}
      </form>
    </Modal>
  )
}

export function TowerPreset({ highOnly = false }: { highOnly?: boolean }) {
  const area = useSpace((s) => s.area)
  const edits = useSpace((s) => s.walk.edits)
  const frozen = useLocked()
  const set = useSpace((s) => s.set)
  const edit = useSpace((s) => s.edit)
  const current = edits.find((e) => e.id === area.parcel.id)
  const high = current?.heightM === 160 && same(current.center, area.parcel.center)
  const disabled = Boolean(frozen || (!current && edits.length === 3))
  function apply(tall: boolean) {
    const next = studyEdit(edits, area.parcel, tall)
    if (!next) return
    edit(next, area.parcel.id)
    set({ command: { type: 'fit' }, building: null })
  }
  return (
    <div className="tower-preset">
      <div className="actions">
        <button
          className="chip"
          disabled={disabled}
          aria-pressed={high}
          onClick={() => apply(true)}
        >
          <Building2 size={15} />
          50-storey study
        </button>
        {!highOnly && (
          <button className="chip" disabled={disabled} onClick={() => apply(false)}>
            {area.parcel.heightM} m demo
          </button>
        )}
      </div>
      {high && (
        <p className="note">
          160 m · 50 storeys at 3.2 m each on the demo parcel. Undo to restore the previous skyline.
        </p>
      )}
      {disabled && !frozen && <p className="note">Remove a tower to free up a parcel.</p>}
    </div>
  )
}

export default function Controls() {
  const { weather } = useSpace((s) => s.walk)
  const change = useSpace((s) => s.change)
  const set = useSpace((s) => s.set)
  const frozen = useLocked()
  const winter = useSpace((s) => s.winter)
  const undo = useSpace((s) => s.undo)
  const canUndo = useSpace((s) => s.before.length > 0)
  const [show, open] = useState(false)
  function choose(key: keyof typeof presets) {
    set({ playing: false })
    change({ weather: weatherPreset(key, winter.baselineC) })
  }
  return (
    <>
      <p className="note">
        Simulate 24 hours from departure. Compare weather and skyline changes against a clear
        reference.
      </p>
      <fieldset className="weather-presets" disabled={Boolean(frozen)}>
        {(Object.keys(presets) as Array<keyof typeof presets>).map((key) => {
          const active = Object.entries(weatherPreset(key, winter.baselineC)).every(
            ([k, v]) => weather[k as keyof typeof weather] === v,
          )
          return (
            <button className="chip" aria-pressed={active} key={key} onClick={() => choose(key)}>
              {key === 'reference' ? winter.baselineC + ' °C ' : ''}
              {labels[key]}
              {key === 'fog' ? ' · ' + winter.baselineC + ' °C' : ''}
            </button>
          )
        })}
      </fieldset>
      <div className="weather-pair">
        <div>
          <span>Reference</span>
          <strong>{winter.baselineC} °C</strong>
        </div>
        <div>
          <span>Scenario</span>
          <strong>{weather.airC} °C</strong>
        </div>
        <div>
          <span>Fog</span>
          <strong>{weather.fogPct}%</strong>
        </div>
        <div>
          <span>Duration</span>
          <strong>{winter.durationHours} h</strong>
        </div>
      </div>
      <div className="panel-heading">
        <button className="link" onClick={() => open(true)}>
          <Settings2 size={15} />
          Assumptions
        </button>
        {!frozen && (
          <button
            className="link"
            onClick={() => {
              set({ winter: defaults, playing: false })
              change({ weather: presets.reference })
            }}
          >
            Reset study
          </button>
        )}
      </div>
      <TowerPreset />
      {canUndo && !frozen && (
        <button className="link" onClick={undo}>
          <RotateCcw size={15} />
          Undo skyline change
        </button>
      )}
      {show && <Assumptions close={() => open(false)} />}
    </>
  )
}
