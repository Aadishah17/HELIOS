import { useEffect, useRef, useState } from 'react'
import { Download, Trash2 } from 'lucide-react'
import { demoDate, getInstaller, removeDemo, storeDemo, supported } from '../offline'
import { useOnline } from '../data'
import { localDay, wallTime } from '../format'
import { Loading, Warning } from '../ui'

export default function Offline() {
  const online = useOnline()
  const [installer, offer] = useState(getInstaller)
  const [ready, mark] = useState(false)
  const [date, stamp] = useState<string>()
  const [error, fail] = useState<unknown>()
  const [busy, loading] = useState(false)
  const current = useRef<AbortController>(null)
  const available = supported()
  useEffect(() => {
    if (!available) return
    let active = true
    const refresh = () => offer(getInstaller())
    window.addEventListener('beforeinstallprompt', refresh)
    window.addEventListener('appinstalled', refresh)
    void navigator.serviceWorker.ready.then(() => {
      if (active) mark(true)
    })
    void demoDate()
      .then((d) => {
        if (active) stamp(d)
      })
      .catch(() => {
        if (active) fail('Browser storage is unavailable.')
      })
    return () => {
      active = false
      current.current?.abort()
      window.removeEventListener('beforeinstallprompt', refresh)
      window.removeEventListener('appinstalled', refresh)
    }
  }, [available])
  if (!available) return null
  async function download() {
    const request = new AbortController()
    current.current = request
    loading(true)
    fail(undefined)
    try {
      stamp(await storeDemo(request.signal))
    } catch (e) {
      if (!request.signal.aborted) fail(e)
    } finally {
      if (!request.signal.aborted) loading(false)
    }
  }
  return (
    <section className="panel-section">
      <h3>Public demo offline</h3>
      <p className="note">
        Save only the original neighbourhood, demo walk and simulated conditions. Photos, private
        scenarios and links stay out of this download.
      </p>
      {date && (
        <p className="note" role="status">
          Public demo saved {localDay(date)} at {wallTime(date, true)} IST.
        </p>
      )}
      {!ready && <p className="note">Offline mode requires a registered app worker.</p>}
      <div className="action-row">
        <button
          className="secondary"
          disabled={!ready || !online || busy}
          onClick={() => void download()}
        >
          <Download size={16} />
          {date ? 'Refresh demo' : 'Save public demo'}
        </button>
        {date && (
          <button
            className="secondary"
            disabled={busy}
            onClick={() =>
              void removeDemo()
                .then(() => stamp(undefined))
                .catch(() => fail('Could not clear browser storage.'))
            }
          >
            <Trash2 size={16} />
            Clear demo
          </button>
        )}
      </div>
      {busy && <Loading>Downloading public map and results…</Loading>}
      {error ? <Warning error={error} /> : null}
      {installer ? (
        <button
          className="secondary wide-action"
          onClick={() =>
            void installer
              .prompt()
              .then(() => offer(undefined))
              .catch(() => fail('Open the browser menu to install HELIOS.'))
          }
        >
          Install HELIOS
        </button>
      ) : (
        <p className="note mt-3">
          On supported devices, use the browser menu to install or add HELIOS to your home screen.
        </p>
      )}
    </section>
  )
}
