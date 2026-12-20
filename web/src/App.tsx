import { lazy, memo, Suspense, useEffect, useRef, useState } from 'react'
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
import { datePart, isStudyDate, isStudyTime, localDay, placeName, wallTime } from './format'
import { makeSpace, SpaceContext, useSpace } from './state'
import { recall } from './vault'
import { ErrorBoundary, IconButton, Loading, Warning } from './ui'
import MapView from './map/Map'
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
const Delhi = lazy(() => import('./delhi/Delhi'))

const Navigation = memo(function Navigation() {
  const page = usePage()
  const set = useSpace((s) => s.set)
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
    </nav>
  )
})

function DepartureField({
  type,
  departure,
  locked,
}: {
  type: 'date' | 'time'
  departure: string
  locked: boolean
}) {
  const change = useSpace((s) => s.change)
  const set = useSpace((s) => s.set)
  const date = type === 'date'
  const value = date ? datePart(departure) : departure.slice(11, 16)
  const valid = date ? isStudyDate : isStudyTime
  // Browsers without a native picker send partial text as the user types.
  const [draft, setDraft] = useState<string>()
  return (
    <input
      type={type}
      aria-label={date ? 'Local date' : 'Departure time'}
      aria-invalid={draft !== undefined && !valid(draft)}
      min={date ? '2000-01-01' : undefined}
      max={date ? '2100-12-31' : undefined}
      placeholder={date ? 'YYYY-MM-DD' : 'HH:MM'}
      disabled={locked}
      value={draft ?? value}
      className={draft !== undefined ? 'clock-text' : undefined}
      onFocus={(e) => {
        if (e.currentTarget.type === 'text') setDraft(value)
      }}
      onBlur={() => setDraft(undefined)}
      onChange={({ currentTarget }) => {
        const next = currentTarget.value
        if (currentTarget.type === 'text') setDraft(next)
        if (!valid(next)) return
        set({ playing: false })
        change({
          departure: date
            ? next + departure.slice(10)
            : datePart(departure) + 'T' + next + ':00+05:30',
        })
      }}
    />
  )
}

function Header() {
  const area = useSpace((s) => s.area)
  const set = useSpace((s) => s.set)
  const reset = useSpace((s) => s.reset)
  const frozen = useSpace((s) => s.frozen)
  const { walk, result, paths, network, study, page, grid } = useData()
  const online = useOnline()
  const nav = useNavigate()
  const locked = Boolean(frozen) || !online
  const winter = useSpace((s) => s.study === 'winterverse')
  const active = page === 'twin' && winter ? study : page === 'thermal' ? grid : paths
  const meta = frozen?.meta ?? active.data?.meta ?? result ?? network.data?.meta
  const unavailable = network.isError || (!frozen && active.isError)
  const source = meta?.source === 'aws' ? 'AWS' : 'Local'
  const indicator =
    !online || unavailable ? 'offline' : !meta || frozen || meta.cacheHit ? 'cached' : 'live'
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
        onClick={() => set({ dialog: 'search', playing: false })}
        aria-haspopup="dialog"
        aria-label={'Delhi ' + area.name + '. Search Delhi and nearby places'}
        title="Search Delhi, plan a city walk or find nearby places"
      >
        <Search size={18} />
        <span className="delhi-label">Delhi </span>
        <span className="truncate">{area.name}</span>
        <ChevronDown size={16} />
      </button>
      <div className="date-group" key={locked ? 'locked' : 'editable'}>
        <label className="date-input">
          <CalendarDays size={17} />
          <span>{localDay(walk.departure)}</span>
          <DepartureField type="date" departure={walk.departure} locked={locked} />
        </label>
        <span className="date-separator" />
        <label className="date-input time-input">
          {wallTime(walk.departure)} IST
          <DepartureField type="time" departure={walk.departure} locked={locked} />
        </label>
      </div>
      <button
        className={'service ' + indicator}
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
          title="Reset the scene and launch the demonstration walk"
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
          {page === 'route' && area.routingAvailable !== false
            ? placeName(area.places, walk.origin) +
              ' to ' +
              placeName(area.places, walk.destination)
            : titles[page]}
        </button>
        {page === 'route' && area.routingAvailable !== false && <WalkSummary inline />}
      </div>
      <div className="panel-body" key={page} ref={scroller}>
        <ReadOnly />
        {area.coverageNote && !['route', 'saved', 'lens'].includes(page) && (
          <p className="coverage-note" role="status">
            {area.coverageNote}
          </p>
        )}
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
        {page !== 'route' &&
          page !== 'saved' &&
          page !== 'lens' &&
          online &&
          !frozen &&
          area.routingAvailable !== false && (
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

function WorkspaceDialogs() {
  const dialog = useSpace((s) => s.dialog)
  const set = useSpace((s) => s.set)
  const location = useLocation()
  useEffect(() => {
    if (location.pathname === '/share') set({ dialog: 'receive' })
  }, [location.pathname, set])
  if (dialog !== 'search' && dialog !== 'city-walk') return <Options />
  return (
    <Suspense
      fallback={
        <div className="toast">
          <Loading>Opening Delhi…</Loading>
        </div>
      }
    >
      <Delhi startWalk={dialog === 'city-walk'} close={() => set({ dialog: null })} />
    </Suspense>
  )
}

function Notice() {
  const notice = useSpace((s) => s.notice)
  const set = useSpace((s) => s.set)
  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(() => set({ notice: null }), notice.error ? 7500 : 4000)
    return () => window.clearTimeout(timer)
  }, [notice, set])
  if (!notice) return null
  return (
    <div role={notice.error ? 'alert' : 'status'} className="toast">
      {notice.error ? <AlertCircle size={18} /> : <MapPin size={18} />}
      {notice.text}
      <IconButton icon={X} label="Dismiss" onClick={() => set({ notice: null })} />
    </div>
  )
}

function Workspace() {
  const queries = useQueriesForMap()
  const set = useSpace((s) => s.set)
  const online = useOnline()
  useEffect(() => {
    if (!online) set({ playing: false, picking: null })
  }, [online, set])
  return (
    <DataContext.Provider value={queries}>
      <div className="app">
        <a href="#controls" className="skip-link">
          Skip to controls
        </a>
        <Header />
        {!online && (
          <div className="network-warning" role="alert">
            <WifiOff size={16} aria-hidden="true" />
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
        <main key={queries.walk.datasetVersion}>
          <Navigation />
          <Panel />
          <MapView />
        </main>
        <Notice />
        <WorkspaceDialogs />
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
