import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useLocation, useNavigate } from 'react-router'
import {
  AlertCircle,
  Bookmark,
  Box,
  CalendarDays,
  Camera,
  ChevronDown,
  ChevronUp,
  CircleHelp,
  Compass,
  Flame,
  MapPin,
  Play,
  RotateCcw,
  Route,
  Search,
  Settings2,
  Share2,
  WifiOff,
  X,
} from 'lucide-react'
import { read } from './api'
import type { Area, Destination } from './contracts'
import { DataContext, useData, useOnline, usePage, useQueriesForMap } from './data'
import { datePart, localDay, placeName, wallTime } from './format'
import { makeSpace, SpaceContext, useSpace } from './state'
import { recall } from './vault'
import { ErrorBoundary, IconButton, Loading, Warning } from './ui'
import MapView from './map/Map'
import { PlacePicker } from './components/Places'
import Options from './components/Options'
import RoutePanel, { WalkSummary } from './components/RoutePanel'

const tabs = {
  explore: Compass,
  route: Route,
  twin: Box,
  lens: Camera,
  thermal: Flame,
  saved: Bookmark,
} as const
const titles = {
  explore: 'Explore',
  route: 'Route',
  twin: 'Twin',
  lens: 'Lens',
  thermal: 'Thermal',
  saved: 'Saved',
}
const ShareTools = lazy(() => import('./components/ShareTools'))
const Twin = lazy(() => import('./components/Twin'))
const Lens = lazy(() => import('./components/Lens'))
const Thermal = lazy(() => import('./components/Thermal'))

function Navigation() {
  const page = usePage()
  const set = useSpace((s) => s.set)
  const reset = useSpace((s) => s.reset)
  const nav = useNavigate()
  return (
    <nav aria-label="Tools">
      {(Object.keys(tabs) as Destination[]).map((item) => {
        const Icon = tabs[item]
        return (
          <Link
            key={item}
            to={'/' + item}
            aria-current={item === page ? 'page' : undefined}
            onClick={() => set({ panel: 'normal', picking: null, playing: false })}
          >
            <Icon size={22} strokeWidth={1.8} aria-hidden="true" />
            {titles[item]}
          </Link>
        )
      })}
      <button
        type="button"
        className="reset-demo"
        onClick={() => {
          reset()
          nav('/route')
        }}
        title="Reset demo"
      >
        <RotateCcw size={19} />
        Reset
      </button>
    </nav>
  )
}
function Header() {
  const area = useSpace((s) => s.area)
  const set = useSpace((s) => s.set)
  const change = useSpace((s) => s.change)
  const reset = useSpace((s) => s.reset)
  const frozen = useSpace((s) => s.frozen)
  const { walk, result, paths, network, study, page, grid } = useData()
  const online = useOnline()
  const nav = useNavigate()
  const winter = useSpace((s) => s.study === 'winterverse')
  const active = page === 'twin' && winter ? study : page === 'thermal' ? grid : paths
  const meta = frozen?.meta ?? active.data?.meta ?? result ?? network.data?.meta
  const unavailable = network.isError || (!frozen && active.isError)
  const source = meta?.source === 'aws' ? 'AWS' : 'Local'
  const status = !online
    ? 'Offline'
    : unavailable
      ? 'Unavailable'
      : !meta
        ? 'Connecting'
        : source + (frozen ? ' saved' : meta.cacheHit ? ' cache' : '')
  return (
    <header className="top-bar">
      <Link to="/route" className="brand" aria-label="HELIOS route planner">
        <img src="/helios.svg" width={42} height={42} alt="" />
        HELIOS
      </Link>
      <button
        className="search-place"
        onClick={() => set({ dialog: 'search' })}
        aria-label={'Search places in ' + area.name + ', ' + area.city}
      >
        <Search size={18} />
        <span className="truncate">
          {area.name}
          <span className="city-name">, {area.city}</span>
        </span>
        <ChevronDown size={16} />
      </button>
      <div className="date-group">
        <label className="date-input">
          <CalendarDays size={17} />
          <span>{localDay(walk.departure)}</span>
          <input
            type="date"
            min="2000-01-01"
            max="2100-12-31"
            disabled={Boolean(frozen) || !online}
            value={datePart(walk.departure)}
            aria-label="Local date"
            onChange={(e) => {
              if (e.currentTarget.value && e.currentTarget.validity.valid) {
                set({ playing: false })
                change({ departure: e.currentTarget.value + walk.departure.slice(10) })
              }
            }}
          />
        </label>
        <span className="date-separator" />
        <label className="date-input time-input">
          {wallTime(walk.departure)} IST
          <input
            aria-label="Departure time"
            disabled={Boolean(frozen) || !online}
            type="time"
            value={walk.departure.slice(11, 16)}
            onChange={(e) => {
              if (e.currentTarget.value) {
                set({ playing: false })
                change({
                  departure: datePart(walk.departure) + 'T' + e.currentTarget.value + ':00+05:30',
                })
              }
            }}
          />
        </label>
      </div>
      <button
        className={'service ' + (!online || unavailable ? 'offline' : '')}
        onClick={() => set({ dialog: 'diagnostics' })}
        aria-label={status + '. Calculation details'}
      >
        <i />
        {status}
      </button>
      <div className="header-actions">
        <IconButton label="Settings" icon={Settings2} onClick={() => set({ dialog: 'settings' })} />
        <IconButton label="Help" icon={CircleHelp} onClick={() => set({ dialog: 'help' })} />
        <button
          className="launch"
          onClick={() => {
            reset()
            nav('/route')
          }}
          title="Launch the winter walk demonstration"
        >
          <Play size={14} fill="currentColor" />
          Launch Demo
        </button>
      </div>
    </header>
  )
}

function ReadOnly() {
  const frozen = useSpace((s) => s.frozen)
  const set = useSpace((s) => s.set)
  const online = useOnline()
  if (!frozen) return null
  const { createdAt } = frozen.data
  return (
    <div className="frozen">
      <strong>Read-only snapshot</strong>
      <span>
        Saved {localDay(createdAt)} at {wallTime(createdAt)} IST
      </span>
      <button className="link" disabled={!online} onClick={() => set({ frozen: null })}>
        Recalculate with current conditions
      </button>
    </div>
  )
}

function Panel() {
  const { page, walk } = useData()
  const online = useOnline()
  const area = useSpace((s) => s.area)
  const panel = useSpace((s) => s.panel)
  const scroller = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (scroller.current) scroller.current.scrollTop = 0
  }, [panel])
  const set = useSpace((s) => s.set)
  const frozen = useSpace((s) => s.frozen)
  const dialog = useSpace((s) => s.dialog)
  const lens = useSpace((s) => s.lens)
  return (
    <aside
      className={'panel ' + panel}
      data-tool={page}
      id="controls"
      aria-label={titles[page] + ' controls'}
      tabIndex={-1}
    >
      <div className="sheet-controls">
        <button
          className="sheet-handle"
          aria-label={panel === 'expanded' ? 'Reduce panel' : 'Expand panel'}
          onClick={() => set({ panel: panel === 'expanded' ? 'normal' : 'expanded' })}
        >
          <span />
        </button>
        <IconButton
          icon={panel === 'peek' ? ChevronUp : ChevronDown}
          label={panel === 'peek' ? 'Show controls' : 'Minimize controls'}
          onClick={() => set({ panel: panel === 'peek' ? 'normal' : 'peek' })}
        />
      </div>
      <div className="sheet-summary">
        <button className="sheet-title" onClick={() => set({ panel: 'expanded' })}>
          {page === 'route'
            ? placeName(area.places, walk.origin) +
              ' to ' +
              placeName(area.places, walk.destination)
            : titles[page]}
        </button>
        {page === 'route' && <WalkSummary inline />}
      </div>
      <div className="panel-body" key={page} ref={scroller}>
        <ReadOnly />
        <ErrorBoundary>
          <Suspense fallback={<Loading>Opening {titles[page]}…</Loading>}>
            {page === 'route' ? (
              <RoutePanel />
            ) : page === 'twin' || page === 'explore' ? (
              <Twin explore={page === 'explore'} />
            ) : page === 'thermal' ? (
              <Thermal />
            ) : page === 'lens' ? (
              <Lens />
            ) : (
              <ShareTools />
            )}
          </Suspense>
        </ErrorBoundary>
        {page !== 'route' && page !== 'saved' && page !== 'lens' && online && !frozen && (
          <button className="secondary wide-action" onClick={() => set({ dialog: 'share' })}>
            <Share2 size={17} />
            {lens ? 'Share result back' : 'Share scenario'}
          </button>
        )}
      </div>
      {page !== 'saved' && (dialog === 'save' || dialog === 'share' || dialog === 'receive') && (
        <Suspense fallback={<Loading>Preparing sharing…</Loading>}>
          <ShareTools />
        </Suspense>
      )}
    </aside>
  )
}

function Workspace() {
  const queries = useQueriesForMap()
  const dialog = useSpace((s) => s.dialog)
  const notice = useSpace((s) => s.notice)
  const set = useSpace((s) => s.set)
  const online = useOnline()
  const location = useLocation()
  useEffect(() => {
    if (!online) set({ playing: false, picking: null })
  }, [online, set])
  useEffect(() => {
    if (location.pathname === '/share') set({ dialog: 'receive' })
  }, [location.pathname, set])
  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(() => set({ notice: null }), notice.error ? 7500 : 4000)
    return () => window.clearTimeout(timer)
  }, [notice, set])
  return (
    <DataContext.Provider value={queries}>
      <div className="app">
        <a href="#controls" className="skip-link">
          Skip to controls
        </a>
        <Header />
        <main>
          <Navigation />
          <Panel />
          <MapView />
        </main>
        {!online && (
          <div className="network-warning" role="alert">
            <WifiOff size={16} />
            Offline.{' '}
            {queries.result
              ? 'Previous ' +
                (queries.result.source === 'aws' ? 'AWS' : 'local') +
                ' result from ' +
                localDay(queries.result.generatedAt) +
                ' at ' +
                wallTime(queries.result.generatedAt) +
                ' IST.'
              : 'Reconnect before recalculating.'}
          </div>
        )}
        {notice && (
          <div role={notice.error ? 'alert' : 'status'} className="toast">
            {notice.error ? <AlertCircle size={18} /> : <MapPin size={18} />}
            {notice.text}
            <IconButton icon={X} label="Dismiss" onClick={() => set({ notice: null })} />
          </div>
        )}
        {dialog === 'search' ? <PlacePicker close={() => set({ dialog: null })} /> : <Options />}
      </div>
    </DataContext.Provider>
  )
}

function District({ area }: { area: Area }) {
  const [store] = useState(() => makeSpace(area))
  useEffect(() => {
    let active = true
    void recall()
      .then((saved) => {
        if (active && !store.getState().saved.length) store.setState({ saved })
      })
      .catch(() => {
        if (active)
          store.setState({
            notice: { text: 'Could not restore saved scenarios in this tab.', error: true },
          })
      })
    return () => {
      active = false
    }
  }, [store])
  return (
    <SpaceContext.Provider value={store}>
      <Workspace />
    </SpaceContext.Provider>
  )
}

export default function App() {
  const locations = useQuery({
    queryKey: ['locations'],
    queryFn: ({ signal }) => read('locations', signal),
    staleTime: Infinity,
  })
  const online = useOnline()
  const area = locations.data?.data.areas[0]
  if (!area)
    return (
      <div className="splash">
        <div>
          <img src="/helios.svg" width={68} height={68} alt="HELIOS" />
          {locations.error || !online || locations.isSuccess ? (
            <Warning
              error={
                !online
                  ? 'HELIOS needs a connection to open the neighbourhood.'
                  : (locations.error ?? 'There are no neighbourhoods available.')
              }
              action={() => void locations.refetch()}
            />
          ) : (
            <Loading>Opening the neighbourhood…</Loading>
          )}
        </div>
      </div>
    )
  return <District key={area.datasetVersion} area={area} />
}
