import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import {
  Box,
  ChevronLeft,
  ChevronRight,
  Focus,
  Layers,
  Maximize2,
  Minimize2,
  Minus,
  Navigation2,
  Plus,
  Sun,
  Moon,
  X,
  MapPinned,
} from 'lucide-react'
import { useSpace } from '../state'
import { useData, useOnline } from '../data'
import type { Building, Coord } from '../contracts'
import { ErrorBoundary, IconButton, Loading, Warning } from '../ui'
import { inside, outdoorPoint } from './geometry'
import FlatMap from './FlatMap'
import Timeline from './Timeline'

const MapEngine = lazy(() => import('./MapEngine'))
const pickLabels = {
  origin: 'Select a start point',
  destination: 'Select a destination',
  inspect: 'Choose an outdoor point',
  move: 'Move the building',
  add: 'Place the building',
}

function SolarCompass() {
  const { preview } = useData()
  const bearing = useSpace((s) => s.camera.bearing)
  if (!preview) return null
  const night = preview.elevationDeg <= 0
  const Icon = night ? Moon : Sun
  return (
    <div
      className="solar-compass float"
      role="img"
      aria-label={`Sun ${preview.elevationDeg.toFixed(1)} degrees above horizon, azimuth ${preview.azimuthDeg.toFixed(1)} degrees true north`}
    >
      <div className="dial" style={{ transform: `rotate(${preview.azimuthDeg - bearing}deg)` }}>
        <svg viewBox="0 0 40 40" aria-hidden="true">
          <circle
            cx="20"
            cy="20"
            r="17"
            stroke="currentColor"
            strokeWidth="2"
            strokeDasharray="1 3.45"
            fill="none"
          />
          <path d="M16 7L20 0L24 7Z" fill="var(--gold)" />
        </svg>
      </div>
      <Icon size={19} className={night ? '' : 'gold'} />
      <div>
        <strong>{night ? 'Night' : preview.elevationDeg.toFixed(1) + '°'} </strong>
        <span>{night ? 'Below horizon' : 'Sun elevation'}</span>
      </div>
      <div>
        <strong>{preview.azimuthDeg.toFixed(1)}°</strong>
        <span>Azimuth</span>
      </div>
    </div>
  )
}

export default function Map() {
  const { network, buildings, walk, page, shadows, grid, paths } = useData()
  const set = useSpace((s) => s.set)
  const camera = useSpace((s) => s.camera)
  const area = useSpace((s) => s.area)
  const picking = useSpace((s) => s.picking)
  const change = useSpace((s) => s.change)
  const inspect = useSpace((s) => s.inspect)
  const edit = useSpace((s) => s.edit)
  const activeEdit = useSpace((s) => s.activeEdit)
  const mode3d = useSpace((s) => s.mode3d)
  const frozen = useSpace((s) => s.frozen)
  const online = useOnline()
  const layers = useSpace((s) => s.layers)
  const navigate = useNavigate()
  const root = useRef<HTMLElement>(null)
  const [size, resize] = useState({ width: 0, height: 0 })
  const [full, setFull] = useState(false)
  const [failed, setFailed] = useState(false)
  const fail = useCallback(() => {
    setFailed(true)
    set({
      mode3d: false,
      command: { type: 'fit' },
      notice: { text: '3D unavailable. Showing the flat map with modelled shadows.' },
    })
  }, [set])
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      if (!entry) return
      const { width, height } = entry.contentRect
      resize({ width: Math.round(width), height: Math.round(height) })
    })
    observer.observe(root.current!)
    const fs = () => setFull(document.fullscreenElement === root.current)
    const esc = (e: KeyboardEvent) => {
      if (
        e.key === 'Escape' &&
        !e.defaultPrevented &&
        !e.isComposing &&
        !document.querySelector('dialog[open]')
      ) {
        if (picking) set({ picking: null, panel: 'normal' })
        setFull(false)
      }
    }
    document.addEventListener('fullscreenchange', fs)
    document.addEventListener('keydown', esc)
    return () => {
      observer.disconnect()
      document.removeEventListener('fullscreenchange', fs)
      document.removeEventListener('keydown', esc)
    }
  }, [set, picking])
  function pick(point: Coord, building?: Building) {
    if (!online) {
      set({ notice: { text: 'Reconnect to inspect new points.' } })
      return
    }
    if (frozen) {
      set({ notice: { text: 'Recalculate with current conditions to edit this snapshot.' } })
      return
    }
    if (!inside(point, area.bounds)) {
      set({ notice: { text: 'Choose a point inside the mapped area.', error: true } })
      return
    }
    if (picking === 'origin' || picking === 'destination') {
      change({ [picking]: point })
      set({ panel: 'normal' })
      navigate('/route')
      return
    }
    if (picking === 'move' || picking === 'add') {
      if (picking === 'move')
        edit(
          walk.edits.map((e) => (e.id === activeEdit ? { ...e, center: point } : e)),
          activeEdit,
        )
      else if (walk.edits.length < 3)
        edit([...walk.edits, { ...area.parcel, id: 'tower-' + Date.now(), center: point }])
      set({ panel: 'normal' })
      return
    }
    if (building?.kind === 'virtual') {
      set({ activeEdit: building.id, panel: 'normal', study: 'skyline' })
      navigate('/twin')
      return
    }
    inspect(
      building && buildings.data
        ? outdoorPoint(building, buildings.data.data, area.inspection)
        : point,
      building,
    )
    set({ space: null, panel: 'normal' })
    if (page !== 'thermal' && page !== 'explore' && page !== 'twin') navigate('/twin')
  }
  const fullscreen = async () => {
    if (full) {
      if (document.fullscreenElement) await document.exitFullscreen()
      setFull(false)
      return
    }
    if (root.current?.requestFullscreen) {
      try {
        await root.current.requestFullscreen()
        return
      } catch {
        /* Browser policy may restrict fullscreen. */
      }
    }
    setFull(true)
  }
  const props =
    network.data && buildings.data && size.width && size.height
      ? {
          network: network.data.data,
          buildings: buildings.data.data,
          ...size,
          onPick: pick,
          onFail: fail,
        }
      : null
  const error = network.error || buildings.error
  const loading = (
    <div className="map-loading">
      <Loading>Drawing streets and buildings…</Loading>
    </div>
  )
  const fallback = props ? <FlatMap {...props} /> : null
  const fallbackView = failed || Boolean(import.meta.env.VITE_FORCE_FLAT === 'true')
  const waiting = paths.isFetching || shadows.isFetching || grid.isFetching
  return (
    <section
      className={'map' + (full ? ' fullscreen' : '') + (picking ? ' picking' : '')}
      ref={root}
      aria-label="Sunlight map"
    >
      {error ? (
        <div className="map-loading">
          <Warning
            error={error}
            action={() => {
              void network.refetch()
              void buildings.refetch()
            }}
          />
        </div>
      ) : props ? (
        fallbackView ? (
          fallback
        ) : (
          <ErrorBoundary fallback={fallback}>
            <Suspense fallback={loading}>
              <MapEngine {...props} />
            </Suspense>
          </ErrorBoundary>
        )
      ) : (
        loading
      )}
      <div
        className="map-atmosphere"
        aria-hidden="true"
        style={{ '--mist': walk.weather.fogPct / 175 } as React.CSSProperties}
      />
      <SolarCompass />
      {picking && (
        <div className="pick-bar float">
          <MapPinned size={19} />
          {pickLabels[picking]}
          <IconButton
            icon={X}
            label="Cancel selection"
            onClick={() => set({ picking: null, panel: 'normal' })}
          />
        </div>
      )}
      {!picking && waiting && (
        <div className="computing float">
          <Loading>Updating</Loading>
        </div>
      )}
      <div className="map-tools">
        {!full && (
          <IconButton
            icon={Layers}
            className="float"
            label="Map layers"
            onClick={() => set({ dialog: 'layers' })}
          />
        )}
        <div className="tool-group float">
          <button
            type="button"
            title="Face north"
            aria-label="Face north"
            className="icon-button compass"
            onClick={() => set({ command: { type: 'north' } })}
            disabled={fallbackView}
          >
            <span>N</span>
            <Navigation2 size={21} style={{ transform: `rotate(${-camera.bearing}deg)` }} />
          </button>
          <IconButton
            label="Zoom in"
            icon={Plus}
            onClick={() => set({ command: { type: 'closer' } })}
          />
          <IconButton
            label="Zoom out"
            icon={Minus}
            onClick={() => set({ command: { type: 'further' } })}
          />
          <IconButton
            label="Fit walk and reset camera"
            icon={Focus}
            onClick={() => set({ command: { type: 'reset' } })}
          />
        </div>
        <div className="tool-group float">
          <button
            className="icon-button change-map"
            disabled={fallbackView}
            aria-label={
              fallbackView ? '2D flat map only' : mode3d ? 'Switch to 2D' : 'Switch to 3D'
            }
            title={fallbackView ? '2D flat map only' : mode3d ? 'Switch to 2D' : 'Switch to 3D'}
            onClick={() => set({ mode3d: !mode3d, command: { type: mode3d ? 'flat' : 'tilt' } })}
          >
            <Box size={16} />
            {fallbackView ? '2D' : mode3d ? '2D' : '3D'}
          </button>
          {mode3d && !fallbackView && (
            <div className="orbit-controls">
              <IconButton
                label="Orbit left"
                icon={ChevronLeft}
                onClick={() => set({ command: { type: 'rotateLeft' } })}
              />
              <IconButton
                label="Orbit right"
                icon={ChevronRight}
                onClick={() => set({ command: { type: 'rotateRight' } })}
              />
            </div>
          )}
          <IconButton
            icon={full ? Minimize2 : Maximize2}
            label={full ? 'Exit fullscreen' : 'Fullscreen map'}
            onClick={() => void fullscreen()}
          />
        </div>
      </div>
      {shadows.error && layers.shadows && (
        <div className="map-fault">
          <Warning error={shadows.error} action={() => void shadows.refetch()} />
        </div>
      )}
      <div className="map-foot">
        {layers.exposure && (
          <div className="exposure-key float">
            <span>Light stripe = sun</span>
            <span>Dark stripe = shade</span>
          </div>
        )}
        <a
          className="attribution"
          href="https://www.openstreetmap.org/copyright"
          target="_blank"
          rel="noreferrer"
        >
          © OpenStreetMap contributors
        </a>
        <Timeline />
      </div>
    </section>
  )
}
