import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { ArrowRight, Camera, Compass, ImagePlus, Ruler, Scan, Trash2 } from 'lucide-react'
import { useSpace } from '../state'
import type { Calibration, LensInput, LensResult } from '../contracts'
import { datePart, isStudyDate, lastLensDay, localDay, wallTime } from '../format'
import { calculate } from '../api'
import { useOnline } from '../data'
import { Loading, Warning } from '../ui'
import { inside } from '../map/geometry'
import specimen from '../lens/reference.json'
import Annotation from '../lens/Annotation'
import { decodeLocal, type LocalImage } from '../lens/image'

const example = specimen as LensInput
const synthetic: LocalImage = {
  url: '/lens-reference.svg',
  width: 1000,
  height: 720,
  synthetic: true,
}

function Windows({ input, result }: { input: LensInput; result: LensResult }) {
  const select = useSpace((s) => s.select)
  const area = useSpace((s) => s.area)
  const nav = useNavigate()
  return (
    <section className="panel-section">
      <h3>
        <Compass size={17} /> Candidate times
      </h3>
      <p className="note">{result.explanation}</p>
      <dl className="metrics">
        <dt>Sun elevation</dt>
        <dd>{result.altitudeDeg.toFixed(2)}°</dd>
        <dt>Ground length</dt>
        <dd>{result.lengthM.toFixed(3)} m</dd>
        <dt>Shadow bearing</dt>
        <dd>{result.bearingDeg === null ? 'Unknown' : result.bearingDeg.toFixed(2) + '°'}</dd>
        {result.reprojectionErrorPx !== null && (
          <>
            <dt>Reprojection error</dt>
            <dd>{result.reprojectionErrorPx.toFixed(3)} px</dd>
          </>
        )}
        {result.checkErrorM !== null && (
          <>
            <dt>Check point error</dt>
            <dd>{result.checkErrorM.toFixed(3)} m</dd>
          </>
        )}
      </dl>
      {input.calibration && !input.calibration.check && (
        <p className="note">No independent check. Fit residual alone cannot establish accuracy.</p>
      )}
      {(!result.inArea || !inside(input.location, area.bounds)) && (
        <p className="note">Outside this map. Twin will use a reference scene.</p>
      )}
      {result.candidates.length === 0 ? (
        <Warning error="No plausible match. Check the date, units, tolerances and bearing." />
      ) : null}
      {result.candidates.map((c) => (
        <article key={c.time} className="candidate">
          <strong>
            {localDay(c.time)} · {wallTime(c.time, true)} IST
          </strong>
          <p className="note">
            {wallTime(c.start, true)} to {wallTime(c.end, true)}
          </p>
          <p className="note">
            Shadow {c.shadowBearingDeg.toFixed(2)}° · Elevation {c.elevationDeg.toFixed(2)}°
          </p>
          <p className="note">
            Elevation residual {c.altitudeResidualDeg.toFixed(3)}°.{' '}
            {c.bearingResidualDeg !== null
              ? 'Bearing residual ' + c.bearingResidualDeg.toFixed(3) + '°.'
              : 'Bearing unconstrained.'}
          </p>
          <button
            className="secondary"
            onClick={() => {
              select({ input, candidate: c })
              nav('/twin')
            }}
          >
            Reconstruct in Twin
            <ArrowRight size={16} />
          </button>
        </article>
      ))}
      <p className="note">
        Assumes a vertical object, a level surface and a shadow cast by direct sun. Measurement
        uncertainty ±{input.uncertaintyM} m applies to height and length.
      </p>
    </section>
  )
}

export default function Lens() {
  const walk = useSpace((s) => s.walk)
  const area = useSpace((s) => s.area)
  const frozen = useSpace((s) => s.frozen)
  const online = useOnline()
  const selection = useSpace((s) => s.lens)
  const [mode, setMode] = useState<'ground' | 'photo'>('ground')
  const [photo, setPhoto] = useState<LocalImage>()
  const [calibration, setCalibration] = useState<Calibration>()
  const [editing, edit] = useState(false)
  const [decoding, decode] = useState(false)
  const [invalid, warn] = useState<string>()
  const generation = useRef(0)
  useEffect(
    () => () => {
      generation.current++
    },
    [],
  )
  useEffect(
    () => () => {
      if (photo && !photo.synthetic) URL.revokeObjectURL(photo.url)
    },
    [photo],
  )
  const [date, setDate] = useState(datePart(walk.departure))
  const [until, setUntil] = useState('')
  const [output, show] = useState<{ input: LensInput; result: LensResult }>()
  const [error, fail] = useState<unknown>()
  const [busy, progress] = useState(false)
  const request = useRef<AbortController>(null)
  const answer = useRef<HTMLDivElement>(null)
  useEffect(() => () => request.current?.abort(), [])
  useEffect(() => {
    if (output || error) answer.current?.scrollIntoView?.({ block: 'nearest' })
  }, [output, error])
  function clear() {
    request.current?.abort()
    progress(false)
    fail(undefined)
    show(undefined)
  }
  function replace(next?: LocalImage) {
    generation.current++
    clear()
    decode(false)
    warn(undefined)
    setPhoto(next)
    setCalibration(next?.synthetic ? (example.calibration ?? undefined) : undefined)
    setDate(next?.synthetic ? example.date : datePart(walk.departure))
    setUntil('')
  }
  async function take(file?: File) {
    if (!file) return
    clear()
    const current = ++generation.current
    decode(true)
    warn(undefined)
    try {
      const image = await decodeLocal(file)
      if (generation.current !== current) {
        URL.revokeObjectURL(image.url)
        return
      }
      replace(image)
      edit(true)
    } catch (error) {
      if (generation.current === current) {
        decode(false)
        warn(error instanceof Error ? error.message : 'Could not read that photo.')
      }
    }
  }
  const lastDay = lastLensDay(date)
  const endDate = until.trim() || null
  const invalidEnd =
    endDate !== null && (!isStudyDate(endDate) || endDate < date || endDate > lastDay)
  async function estimate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    clear()
    const form = new FormData(e.currentTarget)
    if (!lastDay) {
      fail('Enter a valid date between 2000 and 2100 in YYYY-MM-DD format.')
      return
    }
    if (invalidEnd) {
      fail('Choose up to seven consecutive days between 2000 and 2100 in YYYY-MM-DD format.')
      return
    }
    const number = (key: string) => Number(form.get(key))
    const input: LensInput = {
      zone: 'Asia/Kolkata',
      date,
      endDate,
      location: [number('longitude'), number('latitude')],
      heightM: number('height'),
      uncertaintyM: number('uncertainty'),
      bearingToleranceDeg: number('tolerance'),
      ...(mode === 'ground'
        ? { lengthM: number('length'), bearingDeg: form.get('bearing') ? number('bearing') : null }
        : { calibration: calibration! }),
    }
    const current = new AbortController()
    request.current = current
    progress(true)
    try {
      const response = await calculate('lens/estimate', input, current.signal)
      if (!current.signal.aborted) show({ input, result: response.data })
    } catch (e) {
      if (!current.signal.aborted) fail(e)
    } finally {
      if (!current.signal.aborted) progress(false)
    }
  }
  const sample = mode === 'photo' && photo?.synthetic
  const location = sample ? example.location : (selection?.input.location ?? area.center)
  return (
    <>
      <h1>Shadow Lens</h1>
      <p className="intro">
        Use a vertical object on level ground to estimate when its shadow fell.
      </p>
      {frozen && <p className="note">Recalculate this snapshot before starting a new estimate.</p>}
      <fieldset disabled={Boolean(frozen)}>
        <div className="action-row">
          <button
            className="secondary"
            aria-pressed={mode === 'ground'}
            onClick={() => {
              clear()
              setMode('ground')
              setUntil('')
              setDate(datePart(walk.departure))
            }}
          >
            <Ruler size={17} />
            Measured
          </button>
          <button
            className="secondary"
            aria-pressed={mode === 'photo'}
            onClick={() => {
              clear()
              setMode('photo')
              setUntil('')
              setDate(photo?.synthetic ? example.date : datePart(walk.departure))
            }}
          >
            <Camera size={17} />
            Photo
          </button>
        </div>
        {mode === 'photo' && (
          <>
            <label
              className="photo-drop"
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault()
                if (!frozen) void take(e.dataTransfer.files[0])
              }}
            >
              <ImagePlus size={24} />
              Choose or drop a photo
              <small>Still JPEG, PNG or WebP · 12 MiB · 16 MP</small>
              <input
                type="file"
                aria-label="Choose a photo"
                accept="image/jpeg,image/png,image/webp"
                onChange={(e) => {
                  void take(e.currentTarget.files?.[0])
                  e.currentTarget.value = ''
                }}
              />
            </label>
            <p className="note">
              Keep four measured ground references in view. Your photo stays on this device. Capture
              time is never read.
            </p>
            {decoding && <Loading>Checking the photo…</Loading>}
            {invalid && <Warning error={invalid} />}
            {photo && (
              <>
                <button
                  className="photo-preview"
                  aria-label="Inspect calibration"
                  onClick={() => edit(true)}
                >
                  <img
                    className="reference"
                    src={photo.url}
                    width={photo.width}
                    height={photo.height}
                    alt={sample ? 'Rendered pole beside a calibration frame' : 'Local reference'}
                  />
                </button>
                <div className="action-row">
                  <button className="secondary" onClick={() => edit(true)}>
                    <Scan size={17} />
                    {calibration ? 'Edit points' : 'Mark points'}
                  </button>
                  <button className="secondary" onClick={() => replace()}>
                    <Trash2 size={16} />
                    Delete
                  </button>
                </div>
                <p className="note">
                  {sample ? 'Synthetic example. ' : ''}
                  {calibration
                    ? calibration.controls.length +
                      ' ground points' +
                      (calibration.check ? ' and one independent check. ' : '. ') +
                      (calibration.northDeg === null
                        ? 'True north unknown.'
                        : 'Positive Y bears ' + (calibration.northDeg ?? 0) + '° from true north.')
                    : 'Mark base, top, tip and at least four ground points before estimating.'}
                </p>
              </>
            )}
            {!sample && (
              <button className="secondary wide-action" onClick={() => replace(synthetic)}>
                Load synthetic example
              </button>
            )}
            {photo && editing && (
              <Annotation
                photo={photo}
                initial={calibration}
                close={() => edit(false)}
                apply={(value) => {
                  clear()
                  setCalibration(value)
                  edit(false)
                }}
              />
            )}
          </>
        )}
        <form
          key={mode + String(sample)}
          className="lens-form"
          onSubmit={(e) => void estimate(e)}
          onChange={clear}
        >
          <label className="field">
            Height (m)
            <input
              required
              name="height"
              type="number"
              min=".02"
              max="300"
              step="any"
              defaultValue={sample ? example.heightM : selection?.input.heightM}
            />
          </label>
          {mode === 'ground' && (
            <label className="field">
              Shadow length (m)
              <input
                required
                name="length"
                type="number"
                min=".02"
                max="1000"
                step="any"
                defaultValue={selection?.input.lengthM ?? ''}
              />
            </label>
          )}
          <label className="field">
            Uncertainty (±m)
            <input
              required
              name="uncertainty"
              type="number"
              min="0"
              max="10"
              step="any"
              defaultValue={sample ? example.uncertaintyM : 0.05}
            />
          </label>
          {mode === 'ground' && (
            <label className="field">
              True bearing (°)
              <input
                name="bearing"
                type="number"
                min="0"
                max="360"
                step="any"
                placeholder="Optional"
              />
            </label>
          )}
          <label className="field">
            Bearing error (±°)
            <input
              required
              name="tolerance"
              type="number"
              min=".1"
              max="90"
              step="any"
              defaultValue={sample ? example.bearingToleranceDeg : 3}
            />
          </label>
          <label className="field">
            Latitude (°N)
            <input
              required
              name="latitude"
              type="number"
              min="6"
              max="38"
              step="any"
              defaultValue={location[1]}
            />
          </label>
          <label className="field">
            Longitude (°E)
            <input
              required
              name="longitude"
              type="number"
              min="68"
              max="98"
              step="any"
              defaultValue={location[0]}
            />
          </label>
          <label className="field">
            Date (IST)
            <input
              required
              name="date"
              type="date"
              placeholder="YYYY-MM-DD"
              min="2000-01-01"
              max="2100-12-31"
              value={date}
              aria-invalid={!lastDay}
              onChange={(e) => setDate(e.currentTarget.value.trim())}
            />
          </label>
          <label className="field">
            Until (optional)
            <input
              name="endDate"
              type="date"
              placeholder="YYYY-MM-DD"
              min={lastDay ? date : '2000-01-01'}
              max={lastDay || '2100-12-31'}
              value={until}
              aria-invalid={invalidEnd}
              onChange={(e) => setUntil(e.currentTarget.value.trim())}
            />
          </label>
          <p className="note">
            India · Asia/Kolkata · Up to 7 days. Bearings are clockwise from true north. Only these
            measurements go to the API.
          </p>
          <button
            className="primary"
            disabled={!online || busy || decoding || (mode === 'photo' && !calibration)}
          >
            {busy ? <Loading>Matching daylight…</Loading> : 'Estimate time'}
          </button>
        </form>
        <div ref={answer} aria-live="polite">
          {error ? <Warning error={error} /> : output ? <Windows {...output} /> : null}
        </div>
      </fieldset>
    </>
  )
}
