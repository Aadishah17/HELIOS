import type { QueryClient } from '@tanstack/react-query'
import { baseUrl, calculate, read, ServiceError, waitForCapacity } from './api'
import { sceneOf, datePart, selected } from './format'
import winter from './winter/defaults.json'
import { validateReport } from './winter/validation'

const packageName = 'helios-public-demo-v1'
const packageKey = '/public-neighbourhood.json'

// Capture only a new GET /locations and the returned *public* defaults.
// Deliberately independent of the workspace, query cache, saved records and device location.
async function collect(signal: AbortSignal) {
  // Keep the background download below the hosted five-request/second budget.
  // Start at most two requests per half second, accounting for network time.
  let next = performance.now() + 250
  async function nextBatch() {
    const wait = next - performance.now()
    if (wait > 0) await waitForCapacity(wait, signal)
    signal.throwIfAborted()
    next = performance.now() + 500
  }
  const locations = await read('locations', signal)
  const area = locations.data.areas[0]
  if (!area) throw new ServiceError('No public demo is available.', 404)
  const walk = area.demo,
    point = area.inspection,
    scene = sceneOf(walk)
  await nextBatch()
  const [network, buildings] = await Promise.all([
    read('geography/network', signal),
    read('geography/buildings', signal),
  ])
  await nextBatch()
  const [profile, sun] = await Promise.all([
    calculate('solar/day-profile', scene, signal),
    calculate('solar/position', scene, signal),
  ])
  await nextBatch()
  const [shadows, routes] = await Promise.all([
    calculate('shadows/calculate', scene, signal),
    calculate('routes/compare', walk, signal),
  ])
  await nextBatch()
  const [ground, study] = await Promise.all([
    calculate('thermal/point', { scene, point }, signal),
    calculate('simulation/winterverse', { walk, point, winter }, signal),
  ])
  await nextBatch()
  const [grid, places] = await Promise.all([
    calculate('thermal/grid', { scene, resolution: 24 }, signal),
    calculate('thermal/discover', { scene, sort: 'next' }, signal),
  ])
  await nextBatch()
  const daily = await calculate('thermal/discover', { scene, sort: 'daily' }, signal)
  const data = {
    locations,
    network,
    buildings,
    profile,
    sun,
    shadows,
    routes,
    ground,
    study,
    grid,
    places,
    daily,
  }
  checkDemo(data)
  return { data, source: baseUrl, storedAt: new Date().toISOString() }
}
type Package = Awaited<ReturnType<typeof collect>>
export function checkDemo(data: Package['data']) {
  const area = data.locations.data.areas[0]
  const { modelVersion, schemaVersion, source } = data.locations.meta
  if (
    !area ||
    !Object.values(data).every(
      ({ meta }) =>
        meta.datasetVersion === area.datasetVersion &&
        meta.modelVersion === modelVersion &&
        meta.schemaVersion === schemaVersion &&
        meta.source === source,
    )
  ) {
    throw new ServiceError('The public demo changed. Reconnect and refresh it in Settings.', 409)
  }
  validateReport(data.study.data, { walk: area.demo, winter, comparison: data.routes.data })
}
export const supported = () =>
  import.meta.env.PROD &&
  'caches' in window &&
  'serviceWorker' in navigator &&
  window.isSecureContext
export async function storeDemo(signal: AbortSignal) {
  const value = await collect(signal)
  signal.throwIfAborted()
  const cache = await caches.open(packageName)
  await cache.put(packageKey, Response.json(value))
  return value.storedAt
}
export async function removeDemo() {
  await caches.delete(packageName)
}
async function load() {
  if (!supported() || !(await caches.has(packageName))) return
  const cache = await caches.open(packageName)
  const response = await cache.match(packageKey)
  if (!response) return
  const value = (await response.json()) as Package
  if (value.source !== baseUrl || !value.data.locations.meta.schemaVersion.startsWith('1.')) return
  return value
}
export async function demoDate() {
  return (await load())?.storedAt
}

// After an offline reload some browsers update navigator.onLine without an event.
// Check the flag only while offline. This never sends a network request.
export function watchConnection(setOnline: (online: boolean) => void) {
  let timer: number | undefined
  function sync() {
    window.clearTimeout(timer)
    const online = navigator.onLine
    if (!online) timer = window.setTimeout(sync, 2000)
    setOnline(online)
  }
  window.addEventListener('online', sync)
  window.addEventListener('offline', sync)
  sync()
  return () => {
    window.clearTimeout(timer)
    window.removeEventListener('online', sync)
    window.removeEventListener('offline', sync)
  }
}

export async function restoreDemo(client: QueryClient) {
  const pkg = await load()
  if (!pkg) return false
  const data = pkg.data
  const area = data.locations.data.areas[0]!
  const { demo: walk, inspection: point, datasetVersion: version } = area
  checkDemo(data)
  const scene = sceneOf(walk)
  const restore = (key: unknown[], name: keyof Package['data']) => {
    const value = data[name]
    client.setQueryData(
      key,
      { data: value.data, meta: { ...value.meta, cacheHit: true } },
      { updatedAt: Date.parse(pkg.storedAt) },
    )
  }
  restore(['network', version], 'network')
  restore(['buildings', version], 'buildings')
  restore(['profile', version, datePart(walk.departure)], 'profile')
  restore(['sun', version, walk.departure], 'sun')
  restore(['shadows', scene], 'shadows')
  restore(['compare', walk], 'routes')
  restore(['point', scene, point], 'ground')
  restore(['winterverse', walk, point, winter, selected(data.routes.data)?.id], 'study')
  restore(['grid', scene], 'grid')
  restore(['spaces', scene, 'next'], 'places')
  restore(['spaces', scene, 'daily'], 'daily')
  restore(['locations'], 'locations')
  return true
}

export type InstallPrompt = Event & { prompt: () => Promise<{ outcome: string }> }
let installer: InstallPrompt | undefined
export const getInstaller = () => installer
export function registerShell() {
  if (!supported()) return
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault()
    installer = e as InstallPrompt
  })
  window.addEventListener('appinstalled', () => {
    installer = undefined
  })
  void navigator.serviceWorker
    .register('/sw.js', { scope: '/', updateViaCache: 'none' })
    .catch(() => {
      /* Keep the online app usable if persistent storage is unavailable. */
    })
}
