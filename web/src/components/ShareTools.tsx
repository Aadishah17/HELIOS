import { Fragment, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { QRCodeSVG } from 'qrcode.react'
import { Bookmark, Check, Copy, QrCode, RotateCcw, Trash2 } from 'lucide-react'
import { message, readArea, scenarios, ServiceError, shareToken, webOrigin } from '../api'
import { useData } from '../data'
import { type LocalSave, useSpace, thermalLayers } from '../state'
import type { Area, Coord, Envelope, Share, Snapshot, SnapshotInput } from '../contracts'
import {
  identicalPoint,
  isDemo,
  localDay,
  placeName,
  pointString,
  publicPoint,
  same,
  selected,
  wallTime,
} from '../format'
import { Loading, Modal, Warning } from '../ui'
import { clamp } from '../map/geometry'
import { validateSnapshot } from '../winter/validation'
import { useOnline } from '../data'

function CopyField({ label, value }: { label: string; value: string }) {
  const [copied, setCopied] = useState(false)
  const ref = useRef<HTMLInputElement>(null)
  const [manual, setManual] = useState(false)
  async function copy() {
    try {
      await navigator.clipboard.writeText(value)
      setCopied(true)
    } catch {
      ref.current?.focus()
      ref.current?.select()
      setManual(true)
    }
  }
  return (
    <div className="copy">
      <label>
        {label}
        <input
          readOnly
          type="text"
          ref={ref}
          value={value}
          onFocus={(e) => e.currentTarget.select()}
        />
      </label>
      <button className="secondary" aria-label={'Copy ' + label} onClick={() => void copy()}>
        {copied ? <Check size={17} /> : <Copy size={17} />}
        {copied ? 'Copied' : 'Copy'}
      </button>
      {manual && <p className="note">Use the copy command on the selected text.</p>}
    </div>
  )
}

export default function ShareTools() {
  const dialog = useSpace((s) => s.dialog)
  const saved = useSpace((s) => s.saved)
  const updateSaved = useSpace((s) => s.updateSaved)
  const activeArea = useSpace((s) => s.area)
  const demoArea = useSpace((s) => s.demoArea)
  const point = useSpace((s) => s.point)
  const online = useOnline()
  const camera = useSpace((s) => s.camera)
  const thermal = useSpace((s) => s.thermal)
  const winter = useSpace((s) => s.winter)
  const lens = useSpace((s) => s.lens)
  const privateLensFocus = useSpace((s) => s.privateLensFocus)
  const open = useSpace((s) => s.open)
  const set = useSpace((s) => s.set)
  const { page, walk, comparison } = useData()
  const location = useLocation()
  const navigate = useNavigate()
  const [shared, setShared] = useState<Share>()
  const [current, setCurrent] = useState<LocalSave>()
  const [approvedLocations, consent] = useState<string>()
  const [approvedCentre, setApprovedCentre] = useState<Coord>()
  const [ttl, expires] = useState(60)
  const [code, input] = useState(() =>
    location.pathname === '/share' ? location.hash.slice(1) : '',
  )
  const [error, fail] = useState<string>()
  const [busy, progress] = useState(false)
  const active = useRef<AbortController | null>(null)
  useLayoutEffect(() => () => active.current?.abort(), [])
  const [savedScene, choose] = useState<{ scenario: SnapshotInput; area: Area }>()
  const area = savedScene?.area ?? activeArea
  const copy = savedScene?.scenario
  const [confirm, setConfirm] = useState<string>()
  const [w, s, e, n] = area.bounds
  const source: SnapshotInput = copy ?? {
    walk,
    point,
    winter,
    camera,
    lens,
    layer: page === 'thermal' ? thermal : page === 'saved' ? 'route' : page,
  }
  const centre: Coord = copy
    ? copy.camera.center
    : [clamp(camera.center[0], w, e), clamp(camera.center[1], s, n)]
  const customCentre = !identicalPoint(centre, area.center)
  const includeCentre = customCentre && !!approvedCentre && identicalPoint(approvedCentre, centre)
  const needsCopy = Boolean(copy && customCentre && !includeCentre)
  const scene: SnapshotInput = {
    ...source,
    camera: { ...source.camera, center: includeCentre ? centre : area.center },
  }
  const knownLensPoint = scene.lens && publicPoint(area, scene.lens.input.location)
  const customBuildings = scene.walk.edits.filter(
    (edit) => !identicalPoint(edit.center, area.parcel.center),
  )
  const needsChoice =
    area.areaId !== demoArea.areaId ||
    !isDemo(area, scene.walk) ||
    !identicalPoint(area.inspection, scene.point) ||
    customBuildings.length > 0 ||
    Boolean(scene.lens && !knownLensPoint)
  const locations = JSON.stringify([
    area.areaId,
    scene.walk.origin,
    scene.walk.destination,
    scene.point,
    scene.lens?.input.location,
    customBuildings.map((edit) => edit.center),
  ])
  const include = needsChoice && approvedLocations === locations
  const [tokenReceived] = useState(Boolean(code))
  useEffect(() => {
    if (location.pathname === '/share' && location.hash) navigate('/share', { replace: true })
  }, [location.pathname, location.hash, navigate])
  function close() {
    active.current?.abort()
    set({ dialog: null })
    fail(undefined)
    setShared(undefined)
    setCurrent(undefined)
    choose(undefined)
    input('')
    consent(undefined)
    setApprovedCentre(undefined)
    expires(60)
    setConfirm(undefined)
    if (location.pathname === '/share') navigate('/route', { replace: true })
  }
  async function run(operation: (signal: AbortSignal) => Promise<void>) {
    if (active.current) return
    if (!online) {
      fail('Reconnect to manage saved walks and links.')
      return
    }
    const controller = new AbortController()
    active.current = controller
    fail(undefined)
    progress(true)
    try {
      await operation(controller.signal)
    } catch (e) {
      if (!controller.signal.aborted) fail(message(e))
    } finally {
      active.current = null
      progress(false)
    }
  }
  async function snapshotArea(result: Envelope<Snapshot>, signal: AbortSignal) {
    const id = result.data.scenario?.walk?.areaId
    if (id === activeArea.areaId) return activeArea
    if (id === demoArea.areaId) return demoArea
    if (!id) throw new ServiceError('The saved walk has no neighbourhood.', 409)
    return readArea(id, signal)
  }
  async function restore(result: Envelope<Snapshot>, signal: AbortSignal) {
    const target = await snapshotArea(result, signal)
    if (signal.aborted) return
    open(result, target)
    const layer = result.data.scenario.layer
    navigate(
      thermalLayers.some((t) => t === layer)
        ? '/thermal'
        : layer === 'lens' && result.data.scenario.lens
          ? '/twin'
          : '/' + layer,
      { replace: true },
    )
  }
  async function save(signal: AbortSignal) {
    if (dialog === 'share' && needsChoice && !include) return
    // A link always exposes the entire immutable record, including its camera.
    let record = needsCopy ? undefined : current
    if (!record) {
      const {
        data: { snapshot, ownerKey },
      } = await scenarios.save(scene)
      record = {
        id: snapshot.id,
        ownerKey,
        createdAt: snapshot.createdAt,
        departure: snapshot.scenario.walk.departure,
        routeId: selected(snapshot.comparison)?.id ?? '',
        shares: [],
      }
      // Finish recording ownership of writes already sent, even after dismissal.
      const created = record
      await updateSaved((records) => [created, ...records])
      if (signal.aborted) return
      setCurrent(record)
      choose({ scenario: snapshot.scenario, area })
    }
    if (dialog === 'save') {
      set({ notice: { text: 'Saved to this tab. Open Saved to restore the walk.' } })
      close()
      return
    }
    const { data } = await scenarios.share(
      record.id,
      record.ownerKey,
      include || includeCentre,
      ttl,
    )
    const link = webOrigin.replace(/\/$/, '') + '/share#' + data.token
    if (shareToken(link) !== data.token || !link.startsWith('https://'))
      throw new ServiceError('Check the configured HTTPS sharing domain.', 500)
    const id = record.id
    const share = { shareId: data.shareId, expiresAt: data.expiresAt }
    const records = await updateSaved((rows) =>
      rows.map((r) => (r.id === id ? { ...r, shares: [...r.shares, share] } : r)),
    )
    const updated = records.find((r) => r.id === id)
    // Deleting the snapshot also revokes every link, including this one.
    if (!updated) return
    if (signal.aborted) {
      set({ notice: { text: 'Link created. You can revoke it in Saved.' } })
      return
    }
    setCurrent(updated)
    setShared({ ...data, url: link })
  }
  async function revoke(record: LocalSave, shareId: string) {
    await scenarios.revoke(shareId, record.ownerKey)
    await updateSaved((rows) =>
      rows.map((r) =>
        r.id === record.id ? { ...r, shares: r.shares.filter((v) => v.shareId !== shareId) } : r,
      ),
    )
    set({ notice: { text: 'Share revoked.' } })
    if (shared) close()
  }
  const status = busy ? (
    <Loading>Contacting HELIOS…</Loading>
  ) : error ? (
    <Warning error={error} />
  ) : !online ? (
    <Warning error="Reconnect to manage saved walks and links." />
  ) : null
  if (dialog === 'receive')
    return (
      <Modal title="Open shared snapshot" close={close}>
        <p className="note">View a read-only walk. Recalculate explicitly to start editing.</p>
        <form
          className="form"
          onSubmit={(e) => {
            e.preventDefault()
            void run(async (signal) => {
              const result = await scenarios.resolve(code, signal)
              if (!signal.aborted) await restore(result, signal)
            })
          }}
        >
          {!tokenReceived || error ? (
            <label className="field">
              Share code or link
              <input
                type="password"
                disabled={busy}
                autoComplete="off"
                maxLength={512}
                value={code}
                placeholder="Paste a code or HTTPS link"
                onChange={(e) => input(e.currentTarget.value)}
              />
            </label>
          ) : (
            <p>HELIOS received a link. Open it to view the walk.</p>
          )}
          {status}
          <button className="primary" disabled={busy || !code.trim()}>
            Open shared snapshot
          </button>
        </form>
      </Modal>
    )
  if (dialog === 'save' || dialog === 'share')
    return (
      <Modal
        title={
          shared
            ? 'Scan on Android'
            : dialog === 'share'
              ? 'Share this scenario'
              : 'Save this scenario'
        }
        close={close}
      >
        {shared && current ? (
          <>
            <div className="qr">
              <QRCodeSVG
                size={245}
                value={shared.url}
                marginSize={4}
                level="M"
                title="Read-only scenario QR code"
              />
              <p>
                Expires {localDay(shared.expiresAt)} at {wallTime(shared.expiresAt)} IST.
              </p>
            </div>
            <CopyField label="Share link" value={shared.url} />
            <CopyField label="Manual code" value={shared.token} />
            {webOrigin.includes('helios.example') && (
              <p className="note">
                Local demo domain. Scan inside HELIOS or paste the code into Saved on a client using
                the same API. The browser link requires hosting.
              </p>
            )}
            {status}
            <button
              className="secondary wide-action"
              disabled={busy}
              onClick={() => void run(() => revoke(current, shared.shareId))}
            >
              Revoke link
            </button>
          </>
        ) : (
          <>
            <p className="note">
              {dialog === 'share'
                ? 'Anyone with the link can view this read-only snapshot until it expires.'
                : 'Keep this tab open to access the encrypted owner key, including after reload.'}{' '}
              No photograph or GPS trace is included.
            </p>
            <dl className="metrics">
              <dt>Neighbourhood</dt>
              <dd>{area.name}</dd>
              <dt>From</dt>
              <dd>{placeName(area.places, scene.walk.origin)}</dd>
              <dt>To</dt>
              <dd>{placeName(area.places, scene.walk.destination)}</dd>
              <dt>Departure</dt>
              <dd>
                {localDay(scene.walk.departure)} {wallTime(scene.walk.departure)} IST
              </dd>
              <dt>Selected point</dt>
              <dd>{pointString(scene.point)}</dd>
              <dt>Map centre</dt>
              <dd>{pointString(scene.camera.center)}</dd>
              <dt>Pitch / bearing</dt>
              <dd>
                {scene.camera.pitch.toFixed(1)}° / {scene.camera.bearing.toFixed(1)}°
              </dd>
              <dt>Virtual buildings</dt>
              <dd>{scene.walk.edits.length}</dd>
              {customBuildings.map((building, index) => (
                <Fragment key={building.id}>
                  <dt>Custom building {index + 1}</dt>
                  <dd>{pointString(building.center)}</dd>
                </Fragment>
              ))}
              {scene.winter && (
                <>
                  <dt>Winterverse simulation</dt>
                  <dd>
                    {scene.winter.baselineC} → {scene.walk.weather.airC} °C
                  </dd>
                  <dt>Simulated fog</dt>
                  <dd>{scene.walk.weather.fogPct}%</dd>
                </>
              )}
              {scene.lens && (
                <>
                  <dt>Lens location</dt>
                  <dd>{pointString(scene.lens.input.location)}</dd>
                  <dt>Reference height</dt>
                  <dd>{scene.lens.input.heightM} m</dd>
                  <dt>Shadow bearing</dt>
                  <dd>{scene.lens.candidate.shadowBearingDeg.toFixed(1)}°</dd>
                </>
              )}
            </dl>
            {customCentre && (
              <label className="check">
                <input
                  type="checkbox"
                  checked={includeCentre}
                  disabled={busy}
                  onChange={(e) => setApprovedCentre(e.currentTarget.checked ? centre : undefined)}
                />
                Include the {copy ? 'saved' : 'current'} map centre
              </label>
            )}
            {customCentre && !includeCentre && (
              <p className="note">
                {needsCopy
                  ? 'HELIOS will recalculate and save a copy using the public neighbourhood centre. The original stays unchanged.'
                  : privateLensFocus && !lens && same(point, area.inspection)
                    ? 'The public neighbourhood centre keeps your previous Lens location private.'
                    : 'The view will use the public neighbourhood centre.'}
              </p>
            )}
            {includeCentre && !copy && !same(centre, camera.center) && (
              <p className="note">
                The view will be centred at the nearest edge of the mapped area.
              </p>
            )}
            <p className="note">
              Includes route settings, simulated weather, map version, edits, and computed walk.
              {scene.winter
                ? ' Includes the simulated hourly Winterverse report and capacity assumptions.'
                : ''}
              {scene.lens
                ? ' Lens measurements, calibration and selected candidate are included.'
                : ''}
            </p>
            {dialog === 'share' && (
              <>
                <label className="field">
                  Link duration
                  <select value={ttl} onChange={(e) => expires(Number(e.currentTarget.value))}>
                    <option value={10}>10 minutes</option>
                    <option value={60}>1 hour</option>
                    <option value={1440}>24 hours</option>
                  </select>
                </label>
                {needsChoice && (
                  <label className="check">
                    <input
                      type="checkbox"
                      checked={include}
                      disabled={busy}
                      onChange={(e) => consent(e.currentTarget.checked ? locations : undefined)}
                    />
                    Include my selected locations
                    {customBuildings.length ? ' and custom building positions' : ''} in this link.
                  </label>
                )}
                <p className="note">
                  Owner access stays in this browser tab. Revoke links in Saved before closing the
                  tab.
                </p>
              </>
            )}
            {status}
            <button
              className="primary"
              disabled={
                busy || (!comparison && !copy) || (dialog === 'share' && needsChoice && !include)
              }
              onClick={() => void run(save)}
            >
              {dialog === 'share' ? (
                <>
                  <QrCode size={17} />
                  Create read-only link
                </>
              ) : (
                <>
                  <Bookmark size={17} />
                  Save snapshot
                </>
              )}
            </button>
          </>
        )}
      </Modal>
    )
  if (page !== 'saved') return null
  return (
    <>
      <h1>Saved scenarios</h1>
      <p className="intro">
        Owner access lasts for this tab. Resolve a shared link to open someone else’s walk.
      </p>
      <button className="primary" onClick={() => set({ dialog: 'receive' })}>
        <QrCode size={17} />
        Open shared snapshot
      </button>
      <button
        className="secondary wide-action"
        disabled={!comparison}
        onClick={() => set({ dialog: 'save' })}
      >
        <Bookmark size={17} />
        Save current walk
      </button>
      {status}
      {saved.length === 0 && (
        <p className="note">
          No snapshots in this tab yet. Save a walk to return to the same results.
        </p>
      )}
      {saved.map((record) => (
        <article className="panel-section" key={record.id}>
          <h3>
            {localDay(record.departure)} at {wallTime(record.departure)} IST
          </h3>
          <p className="note">{record.routeId}</p>
          <div className="actions">
            <button
              className="chip"
              disabled={busy}
              onClick={() =>
                void run(async (signal) => {
                  const result = await scenarios.open(record.id, record.ownerKey, signal)
                  if (!signal.aborted) await restore(result, signal)
                })
              }
            >
              <RotateCcw size={15} />
              Open
            </button>
            <button
              className="chip"
              disabled={busy}
              onClick={() =>
                void run(async (signal) => {
                  const result = await scenarios.open(record.id, record.ownerKey, signal)
                  if (signal.aborted) return
                  const target = await snapshotArea(result, signal)
                  if (signal.aborted) return
                  validateSnapshot(result, target)
                  setCurrent(record)
                  choose({ scenario: result.data.scenario, area: target })
                  set({ dialog: 'share' })
                })
              }
            >
              Share
            </button>
            <button
              className="chip"
              disabled={busy}
              onClick={() => {
                if (confirm !== record.id) {
                  setConfirm(record.id)
                  return
                }
                void run(async () => {
                  await scenarios.remove(record.id, record.ownerKey)
                  await updateSaved((rows) => rows.filter((r) => r.id !== record.id))
                  setConfirm(undefined)
                })
              }}
            >
              <Trash2 size={15} />
              {confirm === record.id ? 'Confirm delete' : 'Delete'}
            </button>
          </div>
          {confirm === record.id && (
            <p className="note">
              Deleting this snapshot also revokes all its links.{' '}
              <button className="link" onClick={() => setConfirm(undefined)}>
                Cancel
              </button>
            </p>
          )}
          {record.shares.map((s) => (
            <p className="note" key={s.shareId}>
              Expires {wallTime(s.expiresAt)} IST{' '}
              <button
                className="link"
                disabled={busy}
                onClick={() => void run(() => revoke(record, s.shareId))}
              >
                Revoke link
              </button>
            </p>
          ))}
        </article>
      ))}
    </>
  )
}
