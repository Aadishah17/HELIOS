import type {
  Area,
  Buildings,
  Change,
  Comparison,
  Coord,
  DaySample,
  DelhiIndex,
  DelhiRoute,
  DelhiWalk,
  Envelope,
  Grid,
  LensInput,
  LensResult,
  Network,
  PointResult,
  PublicSpace,
  Route,
  Saved,
  Scene,
  Shadows,
  Share,
  Simulation,
  Snapshot,
  SnapshotInput,
  Sun,
  Walk,
  WinterInputs,
  WinterReport,
} from './contracts'

export const baseUrl = import.meta.env.VITE_API_BASE_URL || '/api/v1'
export const webOrigin = import.meta.env.VITE_WEB_URL || 'https://helios.example'

type Read = {
  health: { status: 'ok' }
  locations: { areas: Area[] }
  'geography/delhi': DelhiIndex
  'geography/buildings': Buildings
  'geography/network': Network
}

type Calculation = {
  'solar/position': [Scene, Sun]
  'solar/day-profile': [Scene, { samples: DaySample[] }]
  'shadows/calculate': [Scene, Shadows]
  'shadows/compare': [Scene, { before: Shadows; after: Shadows }]
  'routes/calculate': [Walk, Route]
  'routes/delhi': [DelhiWalk, DelhiRoute]
  'routes/compare': [Walk, Comparison]
  'thermal/grid': [{ scene: Scene; resolution: number }, Grid]
  'thermal/point': [{ scene: Scene; point: Coord }, PointResult]
  'thermal/discover': [{ scene: Scene; sort: 'next' | 'daily' }, { places: PublicSpace[] }]
  'lens/estimate': [LensInput, LensResult]
  'simulation/run': [{ walk: Walk; point: Coord }, Simulation]
  'simulation/compare': [{ walk: Walk; point: Coord }, Change]
  'simulation/winterverse': [{ walk: Walk; point: Coord; winter: WinterInputs }, WinterReport]
}

export class ServiceError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly requestId?: string,
  ) {
    super(message)
  }
}

function endpoint(path: string) {
  const url = new URL(baseUrl.replace(/\/$/, '') + '/' + path, location.origin)
  if (
    url.protocol !== 'https:' &&
    !(url.protocol === 'http:' && ['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname))
  ) {
    throw new ServiceError('Select a secure HELIOS API or a local development server.', 0)
  }
  if (url.username || url.password || url.hash || url.search)
    throw new ServiceError('Check the configured API address.', 0)
  return url
}

type Options = {
  signal?: AbortSignal | undefined
  areaId?: string | undefined
  body?: unknown
  ownerKey?: string
  remove?: boolean
  repeatable?: boolean
}

export function waitForCapacity(ms: number, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    signal.throwIfAborted()
    function cancel() {
      clearTimeout(timer)
      reject(signal.reason)
    }
    const timer = setTimeout(() => {
      signal.removeEventListener('abort', cancel)
      resolve()
    }, ms)
    signal.addEventListener('abort', cancel, { once: true })
  })
}

// Public queries share one budget across map updates, downloads and reconnects.
// Leave room under the gateway's 12-request burst and 5 requests/second limit.
const burst = 8
const refillMs = 250
let available = burst
let lastRefill = 0

async function reserveCapacity(cost: number, signal: AbortSignal) {
  for (;;) {
    signal.throwIfAborted()
    const now = performance.now()
    available = Math.min(burst, available + (now - lastRefill) / refillMs)
    lastRefill = now
    if (available >= cost) {
      available -= cost
      return
    }
    // Recheck on wake. Other queries can wake together after a suspended tab.
    await waitForCapacity(Math.ceil((cost - available) * refillMs), signal)
  }
}

async function request<T>(
  path: string,
  { signal, areaId, body, ownerKey, remove, repeatable }: Options = {},
): Promise<Envelope<T>> {
  const headers = new Headers({ Accept: 'application/json' })
  if (body !== undefined) headers.set('Content-Type', 'application/json')
  if (ownerKey) headers.set('Authorization', 'Bearer ' + ownerKey)
  const timeout = AbortSignal.timeout(27000)
  function transportError(err: unknown): never {
    if (signal?.aborted) throw err
    throw new ServiceError(
      timeout.aborted
        ? 'Calculation timed out. Try again.'
        : 'Cannot reach HELIOS. Check the connection or start the local API.',
      0,
    )
  }
  const deadline = signal ? AbortSignal.any([signal, timeout]) : timeout
  const url = endpoint(path)
  // Only a coarse public map tile is permitted in the URL. Keep the default demo
  // query-free so previously downloaded copies work without the Delhi dataset.
  if (areaId !== undefined && areaId !== 'connaught-place') {
    if (!/^delhi-\d{5}-\d{5}$/.test(areaId))
      throw new ServiceError('Select a neighbourhood within Delhi.', 400)
    url.searchParams.set('areaId', areaId)
  }
  const options: RequestInit = {
    method: remove ? 'DELETE' : body === undefined ? 'GET' : 'POST',
    headers,
    cache: 'no-store',
    credentials: 'omit',
    redirect: 'error',
    referrerPolicy: 'no-referrer',
    signal: deadline,
    ...(body !== undefined && { body: JSON.stringify(body) }),
  }
  const send = async () => {
    if (repeatable && url.origin !== location.origin) {
      // Cross-origin JSON POSTs can send OPTIONS before the calculation.
      await reserveCapacity(body === undefined ? 1 : 2, deadline)
      deadline.throwIfAborted()
    }
    return fetch(url, options)
  }
  let response = await send().catch(transportError)
  // A gateway burst limit can clear quickly. Keep the original deadline and
  // never replay a save, a capability request or an ambiguous network failure.
  if (repeatable && response.status === 429) {
    const seconds = Number(response.headers.get('Retry-After') ?? 1)
    if (Number.isInteger(seconds) && seconds >= 0 && seconds <= 2) {
      await response.body?.cancel().catch(() => undefined)
      await waitForCapacity(Math.max(1, seconds) * 1000, deadline).catch(transportError)
      response = await send().catch(transportError)
    }
  }
  if (remove && response.status === 204) return undefined as never
  const value = await response.json().catch((err: unknown) => {
    // Fetch resolves at the headers. The body can still time out or disconnect.
    if (signal?.aborted || timeout.aborted || err instanceof TypeError) return transportError(err)
    return null
  })
  if (!response.ok)
    throw new ServiceError(
      value?.error?.message ||
        (response.status === 429
          ? 'HELIOS is busy. Wait a moment before trying again.'
          : 'The request failed. Check the inputs and try again.'),
      response.status,
      value?.error?.requestId,
    )
  if (!value?.meta?.calculationId || !value?.data || !['local', 'aws'].includes(value.meta.source))
    throw new ServiceError(
      'This API returned an incompatible result. Check the HELIOS version.',
      502,
    )
  return value as Envelope<T>
}

export function read<K extends keyof Read>(path: K, signal?: AbortSignal, areaId?: string) {
  return request<Read[K]>(path, { signal, areaId, repeatable: true })
}

export async function readArea(areaId: string, signal: AbortSignal) {
  const { data, meta } = await read('locations', signal, areaId)
  const area = data.areas?.[0]
  if (
    !area ||
    area.areaId !== areaId ||
    !area.datasetVersion ||
    area.datasetVersion !== meta.datasetVersion ||
    area.demo?.areaId !== areaId ||
    area.demo.datasetVersion !== area.datasetVersion
  )
    throw new ServiceError('HELIOS returned a different neighbourhood. Try again.', 409)
  return area
}

export function calculate<K extends keyof Calculation>(
  path: K,
  body: Calculation[K][0],
  signal?: AbortSignal,
) {
  return request<Calculation[K][1]>(path, { signal, body, repeatable: true })
}

function id(value: string) {
  if (!/^[a-zA-Z0-9_-]{1,100}$/.test(value))
    throw new ServiceError('Invalid scenario identifier.', 400)
  return value
}

export function shareToken(raw: string) {
  const code = raw.trim()
  const token = /^[A-Za-z0-9_-]{43}$/
  if (token.test(code)) return code
  const prefix = webOrigin.replace(/\/$/, '') + '/share#'
  if (code.startsWith(prefix) && token.test(code.slice(prefix.length)))
    return code.slice(prefix.length)
  throw new ServiceError('Paste the 43-character code or a complete HELIOS share link.', 400)
}

export const scenarios = {
  save: (body: SnapshotInput) => request<Saved>('scenarios', { body }),
  open: (scenarioId: string, ownerKey: string, signal?: AbortSignal) =>
    request<Snapshot>('scenarios/' + id(scenarioId), { ownerKey, signal }),
  remove: async (scenarioId: string, ownerKey: string) => {
    await request('scenarios/' + id(scenarioId), { ownerKey, remove: true })
  },
  share: (scenarioId: string, ownerKey: string, includeLocation: boolean, ttlMinutes = 60) =>
    request<Share>('scenarios/' + id(scenarioId) + '/shares', {
      ownerKey,
      body: { ttlMinutes, includeLocation },
    }),
  resolve: (raw: string, signal?: AbortSignal) =>
    request<Snapshot>('shares/resolve', { body: { token: shareToken(raw) }, signal }),
  revoke: async (shareId: string, ownerKey: string) => {
    await request('shares/' + id(shareId), { ownerKey, remove: true })
  },
}

export function message(error: unknown) {
  if (error instanceof ServiceError) return error.message
  return 'The calculation failed. Check the inputs and try again.'
}
