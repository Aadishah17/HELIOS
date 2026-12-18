import { useQuery, type UseQueryResult } from '@tanstack/react-query'
import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
  useSyncExternalStore,
} from 'react'
import { useLocation } from 'react-router'
import { calculate, read, ServiceError } from './api'
import type { Comparison, Destination, Envelope, Meta, Scene, Sun, Walk } from './contracts'
import { datePart, interpolate, sceneOf } from './format'
import { useSpace } from './state'
import { validateReport, type StudyContext } from './winter/validation'
import type { WinterReport } from './contracts'

export const destinations: Destination[] = ['explore', 'route', 'twin', 'lens', 'thermal', 'saved']
export function usePage(): Destination {
  const { pathname } = useLocation()
  return destinations.find((page) => pathname === '/' + page) ?? 'route'
}

function subscribe(notify: () => void) {
  window.addEventListener('online', notify)
  window.addEventListener('offline', notify)
  return () => {
    window.removeEventListener('online', notify)
    window.removeEventListener('offline', notify)
  }
}
export function useOnline() {
  return useSyncExternalStore(subscribe, () => navigator.onLine)
}

export function useLocked() {
  const frozen = useSpace((s) => s.frozen)
  const online = useOnline()
  return Boolean(frozen) || !online
}

export function useStable<T>(value: T, delay: number) {
  const [stable, setStable] = useState(value)
  useEffect(() => {
    if (value === stable) return
    const id = window.setTimeout(() => setStable(value), delay)
    return () => window.clearTimeout(id)
  }, [value, delay, stable])
  return stable
}

export async function matching<T>(
  result: Promise<Envelope<T>>,
  version: string,
  context?: StudyContext,
) {
  const value = await result
  if (value.meta.datasetVersion !== version)
    throw new ServiceError('Dataset changed. Reload HELIOS before recalculating.', 409)
  if (context) validateReport(value.data as WinterReport, context)
  return value
}

export function useQueriesForMap() {
  const area = useSpace((s) => s.area)
  const walk = useSpace((s) => s.walk)
  const frozen = useSpace((s) => s.frozen)
  const playing = useSpace((s) => s.playing)
  const point = useSpace((s) => s.point)
  const winter = useSpace((s) => s.winter)
  const layerShadows = useSpace((s) => s.layers.shadows)
  const sort = useSpace((s) => s.sort)
  const page = usePage()
  const receiving = useLocation().pathname === '/share'
  const { datasetVersion: version } = area
  const stable = useStable(walk, 300)
  const moving = walk !== stable || playing
  const scene = useMemo(() => sceneOf(walk), [walk])
  const network = useQuery({
    queryKey: ['network', version],
    queryFn: ({ signal }) => matching(read('geography/network', signal), version),
    staleTime: Infinity,
  })
  const buildings = useQuery({
    queryKey: ['buildings', version],
    queryFn: ({ signal }) => matching(read('geography/buildings', signal), version),
    staleTime: Infinity,
  })
  const profile = useQuery({
    queryKey: ['profile', version, datePart(walk.departure)],
    queryFn: ({ signal }) => matching(calculate('solar/day-profile', scene, signal), version),
    staleTime: Infinity,
  })
  const sun = useQuery({
    queryKey: ['sun', version, walk.departure],
    queryFn: ({ signal }) => matching(calculate('solar/position', scene, signal), version),
    enabled: !moving,
  })
  const shadows = useQuery({
    queryKey: ['shadows', scene],
    queryFn: ({ signal }) => matching(calculate('shadows/calculate', scene, signal), version),
    enabled: !moving && layerShadows,
  })
  const paths = useQuery({
    queryKey: ['compare', walk],
    queryFn: async ({ signal }) => {
      const response = await matching(calculate('routes/compare', walk, signal), version)
      if (
        walk.winterWalk &&
        (response.data.winterWalk?.weatherScenario !== walk.winterWalk.weatherScenario ||
          Date.parse(response.meta.instantUtc) !== Date.parse(walk.departure))
      )
        throw new ServiceError(
          'Winter Walk needs a matching result from an updated HELIOS service.',
          502,
        )
      return response
    },
    placeholderData: (prior) =>
      walk.winterWalk && prior?.data.winterWalk && prior.meta.datasetVersion === version
        ? prior
        : undefined,
    enabled: !moving && !frozen && !receiving,
  })
  const grid = useQuery({
    queryKey: ['grid', scene],
    queryFn: ({ signal }) =>
      matching(calculate('thermal/grid', { scene, resolution: 24 }, signal), version),
    enabled: !moving && page === 'thermal',
  })
  const discovery = useQuery({
    queryKey: ['spaces', scene, sort],
    queryFn: ({ signal }) =>
      matching(calculate('thermal/discover', { scene, sort }, signal), version),
    enabled: !moving && page === 'thermal',
  })
  const change = useQuery({
    queryKey: ['change', walk, point],
    queryFn: ({ signal }) =>
      matching(calculate('simulation/compare', { walk, point }, signal), version),
    enabled: !moving && page === 'twin' && !frozen && walk.edits.length > 0,
  })
  const ground = useQuery({
    queryKey: ['point', scene, point],
    queryFn: ({ signal }) =>
      matching(calculate('thermal/point', { scene, point }, signal), version),
    enabled:
      !moving &&
      (page === 'thermal' ||
        page === 'explore' ||
        (page === 'twin' && (frozen !== null || walk.edits.length === 0))),
  })
  // A placeholder is for the map and labelled cards only. Never feed its
  // recommendation to a new Winterverse calculation, save or share.
  const current =
    paths.isPlaceholderData || (walk.winterWalk && paths.isError) ? undefined : paths.data
  const comparison: Comparison | undefined = frozen?.data.comparison ?? current?.data
  const recommendedId = comparison?.routes.find((r) => r.preference === comparison.recommended)?.id
  const study = useQuery({
    queryKey: ['winterverse', walk, point, winter, recommendedId],
    queryFn: ({ signal }) =>
      matching(calculate('simulation/winterverse', { walk, point, winter }, signal), version, {
        walk,
        winter,
        comparison: comparison!,
      }),
    enabled:
      !moving &&
      !frozen &&
      !receiving &&
      Boolean(recommendedId) &&
      ['twin', 'thermal', 'route'].includes(page),
  })
  const report = frozen ? frozen.data.winterverse : study.data?.data
  const result: Meta | undefined = frozen?.meta ?? current?.meta
  const exact: Sun | undefined = sun.data?.data ?? shadows.data?.data.solar
  const preview: Pick<Sun, 'azimuthDeg' | 'elevationDeg'> | undefined =
    exact ?? interpolate(profile.data?.data.samples ?? [], walk.departure)
  return {
    page,
    scene,
    walk,
    moving,
    network,
    buildings,
    sun,
    profile,
    shadows,
    paths,
    grid,
    discovery,
    change,
    ground,
    study,
    report,
    comparison,
    displayComparison: paths.isPlaceholderData && !frozen ? paths.data?.data : comparison,
    result,
    exact,
    preview,
  }
}

export type Query<T> = UseQueryResult<Envelope<T>, Error>
export type Queries = ReturnType<typeof useQueriesForMap> & { walk: Walk; scene: Scene }
export const DataContext = createContext<Queries | null>(null)
export function useData() {
  const data = useContext(DataContext)
  if (!data) throw new Error('Missing map data')
  return data
}
