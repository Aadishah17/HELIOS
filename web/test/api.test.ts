import { afterEach, beforeEach, describe, it, expect, vi } from 'vitest'
import { readFileSync } from 'node:fs'
import {
  calculate,
  read,
  message,
  ServiceError,
  scenarios,
  shareToken,
  webOrigin,
} from '../src/api'
import { matching } from '../src/data'
import { selected } from '../src/format'
import { storeDemo } from '../src/offline'
import { area, areas, cold, fixture, normal, resources, snapshot, walks } from './fixtures'
import type { WinterRun } from '../src/contracts'

afterEach(() => vi.unstubAllGlobals())
const token = () =>
  Array.from({ length: 43 }, () => Math.floor(Math.random() * 36).toString(36)).join('')
function json(value: unknown, status = 200) {
  return new Response(JSON.stringify(value), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('OpenAPI v1 contract', () => {
  it('checks every operation and all versioned example envelopes', () => {
    const api = JSON.parse(readFileSync('../contracts/openapi.json', 'utf8'))
    const operations = Object.keys(api.paths).flatMap((path) =>
      Object.keys(api.paths[path]).map((method) => method + ' ' + path.replace('/api/v1/', '')),
    )
    const get = [
      'health',
      'locations',
      'geography/buildings',
      'geography/network',
      'geography/delhi',
      'scenarios/{id}',
    ]
    const post = [
      'solar/position',
      'solar/day-profile',
      'shadows/calculate',
      'shadows/compare',
      'routes/compare',
      'routes/calculate',
      'routes/delhi',
      'thermal/grid',
      'thermal/point',
      'thermal/discover',
      'lens/estimate',
      'simulation/run',
      'simulation/compare',
      'simulation/winterverse',
      'scenarios',
      'scenarios/{id}/shares',
      'shares/resolve',
    ]
    const remove = ['scenarios/{id}', 'shares/{shareId}']
    expect(operations.sort()).toEqual(
      [
        ...get.map((v) => 'get ' + v),
        ...post.map((v) => 'post ' + v),
        ...remove.map((v) => 'delete ' + v),
      ].sort(),
    )
    for (const [path, name] of Object.entries(resources)) {
      expect(api.paths[path]).toBeDefined()
      const { meta, data } = fixture(name)
      for (const key of api.components.schemas.Meta.required)
        expect(Object.hasOwn(meta, key)).toBe(true)
      expect(meta.datasetVersion).toBe(area.datasetVersion)
      expect(meta.modelVersion).toBe(walks.meta.modelVersion)
      expect(meta.source).toBe('local')
      expect(data).toBeTruthy()
    }
  })
  it('keeps canonical measurements and step order including night and unknown time', () => {
    const chosen = selected(walks.data)!
    const fastest = walks.data.routes[0]!
    expect(chosen.durationSeconds).toBeLessThanOrEqual(fastest.durationSeconds + 180)
    expect(chosen.id).not.toEqual(fastest.id)
    for (const route of walks.data.routes) {
      const [start, ...rest] = route.geometry.coordinates
      expect(route.segments).toHaveLength(rest.length)
      expect(route.segments[0]!.from).toEqual(start)
      expect(route.segments.map((s) => s.to)).toEqual(rest)
      expect(
        route.shadeSeconds + route.sunSeconds + route.unknownSeconds + route.nightSeconds,
      ).toBeCloseTo(route.durationSeconds, 6)
      expect(route.sunPct).toBeCloseTo((100 * route.sunSeconds) / route.durationSeconds, 6)
    }
  })
  it('checks the simulation fixture for unit, conservation and capacity drift', () => {
    const expected = cold.data.settings
    function check(run: WinterRun) {
      let stock = expected.initialOccupancy
      expect(run.hours).toHaveLength(24)
      for (const h of run.hours) {
        stock += h.requests - h.departures
        expect(h.heatDemandKwh).toBeCloseTo(h.deliveredHeatKwh + h.unmetHeatKwh)
        expect(h.electricityKwh).toBeCloseTo(h.baseElectricityKwh + h.heatingElectricityKwh)
        expect(h.electricityKwh).toBeLessThanOrEqual(expected.gridLimitKw + 1e-8)
        expect(h.occupancy).toBeLessThanOrEqual(expected.shelterCapacity)
        expect(h.occupancy + h.inTransit + h.waiting).toBeCloseTo(stock, 6)
        expect(h.delayMinutes).toBeGreaterThanOrEqual(0)
      }
      expect(run.totals.heatDemandKwh).toBeCloseTo(
        run.hours.reduce((s, h) => s + h.heatDemandKwh, 0),
      )
      expect(run.totals.vehicleDelayHours).toBeCloseTo(
        run.hours.reduce((s, h) => s + h.vehicleDelayHours, 0),
      )
    }
    check(cold.data.baseline)
    check(cold.data.weatherOnly)
    check(cold.data.scenario)
    expect(cold.data.scenario.hours.at(-1)?.airC).toBe(expected.baselineC)
    expect(cold.data.baseline.hours.map((h) => h.facadeSunPct)).toEqual(
      cold.data.weatherOnly.hours.map((h) => h.facadeSunPct),
    )
    expect(cold.data.scenario.totals.heatDemandKwh).toBeGreaterThan(
      cold.data.weatherOnly.totals.heatDemandKwh,
    )
    expect(cold.data.scenario.totals.peakWaiting).toBeGreaterThanOrEqual(0)
    expect(normal.data.simulated).toBe(true)
  })
})

describe('rate limited requests', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('waits once after a gateway limit and preserves the exact calculation', async () => {
    const send = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(json({}, 429))
      .mockResolvedValueOnce(json(walks))
    vi.stubGlobal('fetch', send)
    const result = expect(calculate('routes/compare', area.demo)).resolves.toEqual(walks)
    await vi.advanceTimersByTimeAsync(999)
    expect(send).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(1)
    await result
    expect(send).toHaveBeenCalledTimes(2)
    expect(send.mock.calls[1]?.[1]?.body).toEqual(send.mock.calls[0]?.[1]?.body)
  })

  it('honours a short Retry-After, stops at the second 429 and leaves a long cooldown alone', async () => {
    const limited = (seconds: string) =>
      new Response('{}', { status: 429, headers: { 'Retry-After': seconds } })
    const send = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(limited('2'))
      .mockResolvedValueOnce(json({}, 429))
      .mockResolvedValueOnce(limited('60'))
    vi.stubGlobal('fetch', send)
    const failed = expect(read('locations')).rejects.toMatchObject({
      status: 429,
      message: expect.stringContaining('busy'),
    })
    await vi.advanceTimersByTimeAsync(1999)
    expect(send).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(1)
    await failed
    await expect(read('locations')).rejects.toMatchObject({ status: 429 })
    expect(send).toHaveBeenCalledTimes(3)
  })

  it('keeps the original calculation deadline during a delay', async () => {
    const deadline = new AbortController()
    const timeout = vi.spyOn(AbortSignal, 'timeout').mockReturnValueOnce(deadline.signal)
    const send = vi.fn<typeof fetch>().mockResolvedValueOnce(json({}, 429))
    vi.stubGlobal('fetch', send)
    try {
      const stopped = expect(read('locations')).rejects.toMatchObject({
        status: 0,
        message: expect.stringContaining('timed out'),
      })
      await vi.advanceTimersByTimeAsync(200)
      deadline.abort()
      await stopped
      await vi.advanceTimersByTimeAsync(2000)
      expect(send).toHaveBeenCalledTimes(1)
    } finally {
      timeout.mockRestore()
    }
  })

  it('cancels during the wait and never retries scenario writes or share links', async () => {
    const send = vi.fn<typeof fetch>().mockImplementation(async () => json({}, 429))
    vi.stubGlobal('fetch', send)
    const controller = new AbortController()
    const stopped = expect(read('locations', controller.signal)).rejects.toMatchObject({
      name: 'AbortError',
    })
    await vi.advanceTimersByTimeAsync(500)
    controller.abort()
    await stopped
    await expect(scenarios.save(snapshot.data.scenario)).rejects.toMatchObject({ status: 429 })
    await expect(scenarios.share('id', token(), true)).rejects.toMatchObject({ status: 429 })
    await expect(scenarios.resolve(token())).rejects.toMatchObject({ status: 429 })
    await expect(scenarios.remove('id', token())).rejects.toMatchObject({ status: 429 })
    await vi.advanceTimersByTimeAsync(3000)
    expect(send).toHaveBeenCalledTimes(5)
  })

  it('finishes the public package after a short limit without restarting earlier batches', async () => {
    const put = vi.fn()
    vi.stubGlobal('caches', { open: async () => ({ put }) })
    const results = [
      areas,
      fixture('network'),
      fixture('buildings'),
      { meta: areas.meta, data: { samples: [] } },
      fixture('solar'),
      fixture('shadows'),
      walks,
      fixture('point'),
      normal,
      fixture('thermal'),
      fixture('discover'),
      fixture('discover'),
    ]
    const send = vi.fn<typeof fetch>()
    for (const [index, value] of results.entries()) {
      if (index === 10) send.mockResolvedValueOnce(json({}, 429))
      send.mockResolvedValueOnce(json(value))
    }
    vi.stubGlobal('fetch', send)
    const saved = storeDemo(new AbortController().signal)
    await vi.advanceTimersByTimeAsync(3000)
    expect(put).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1000)
    const storedAt = await saved
    expect(send).toHaveBeenCalledTimes(13)
    expect(send.mock.calls[10]?.[1]?.body).toEqual(send.mock.calls[11]?.[1]?.body)
    expect(put).toHaveBeenCalledTimes(1)
    const demo = await put.mock.calls[0]![1].json()
    expect(demo.storedAt).toBe(storedAt)
    expect(Object.keys(demo.data)).toHaveLength(12)
    expect(demo.data.study).toEqual(normal)
  })

  it('spaces out demo downloads, then stops pending batches when Settings closes', async () => {
    const controller = new AbortController()
    const send = vi.fn<typeof fetch>().mockImplementation(async () => json(areas))
    vi.stubGlobal('fetch', send)
    const stopped = expect(storeDemo(controller.signal)).rejects.toMatchObject({
      name: 'AbortError',
    })
    await vi.advanceTimersByTimeAsync(249)
    expect(send).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(500)
    expect(send).toHaveBeenCalledTimes(3)
    controller.abort()
    await stopped
    await vi.advanceTimersByTimeAsync(3000)
    expect(send).toHaveBeenCalledTimes(3)
  })
})

describe('request validation and privacy', () => {
  it('reports timeouts while reading the body and preserves caller cancellation', async () => {
    const deadline = new AbortController()
    const caller = new AbortController()
    const timeout = vi.spyOn(AbortSignal, 'timeout').mockReturnValueOnce(deadline.signal)
    const request = vi.fn<typeof fetch>()
    vi.stubGlobal('fetch', request)
    function interrupted(controller: AbortController) {
      const response = json(areas)
      vi.spyOn(response, 'json').mockImplementationOnce(async () => {
        controller.abort()
        throw controller.signal.reason
      })
      return response
    }
    try {
      request
        .mockResolvedValueOnce(interrupted(deadline))
        .mockResolvedValueOnce(interrupted(caller))
      await expect(read('locations')).rejects.toMatchObject({
        status: 0,
        message: 'Calculation timed out. Try again.',
      })
      const cancelled = read('locations', caller.signal)
      await expect(cancelled).rejects.toHaveProperty('name', 'AbortError')
      await expect(cancelled).rejects.toBe(caller.signal.reason)
      expect(request).toHaveBeenCalledTimes(2)
    } finally {
      timeout.mockRestore()
    }
  })

  it('distinguishes a dropped body stream from an incompatible successful response', async () => {
    const interrupted = json(areas)
    vi.spyOn(interrupted, 'json').mockRejectedValueOnce(new TypeError('private connection detail'))
    const request = vi.fn<typeof fetch>()
    vi.stubGlobal('fetch', request)
    request.mockResolvedValueOnce(interrupted).mockResolvedValueOnce(new Response('not json'))
    await expect(read('locations')).rejects.toMatchObject({
      status: 0,
      message: expect.stringContaining('Cannot reach'),
    })
    await expect(read('locations')).rejects.toMatchObject({ status: 502 })
    expect(request).toHaveBeenCalledTimes(2)
  })

  it('permits only the exact HTTPS share host, path and fragment or a raw code', () => {
    const t = token()
    expect(shareToken('  ' + t)).toBe(t)
    expect(shareToken(webOrigin + '/share#' + t)).toBe(t)
    for (const invalid of [
      t.slice(1),
      t + 'a',
      '%'.repeat(43),
      'http://helios.example/share#' + t,
      webOrigin + '.example/share#' + t,
      webOrigin + '/share?token=' + t,
      webOrigin + '/SHARE#' + t,
      webOrigin + '/share#' + t + '?',
    ])
      expect(() => shareToken(invalid)).toThrow(ServiceError)
    expect(() => scenarios.open('../../private', t)).toThrow(ServiceError)
    expect(() => scenarios.share('id/other', t, false)).toThrow(ServiceError)
  })
  it('keeps secrets in the correct bodies and headers and never follows redirects', async () => {
    const fn = vi.fn<typeof fetch>()
    vi.stubGlobal('fetch', fn)
    const owner = token(),
      share = token()
    fn.mockResolvedValueOnce(json(areas))
      .mockResolvedValueOnce(json(walks))
      .mockResolvedValueOnce(json(snapshot))
      .mockResolvedValueOnce(json(snapshot))
      .mockResolvedValueOnce(json(snapshot, 201))
      .mockResolvedValueOnce(json(snapshot, 201))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
    await read('locations')
    await calculate('routes/compare', area.demo)
    await scenarios.open('id', owner)
    await scenarios.resolve(share)
    await scenarios.save(snapshot.data.scenario)
    await scenarios.share('id', owner, true, 10)
    await scenarios.revoke('reader', owner)
    await scenarios.remove('id', owner)
    const requests = fn.mock.calls
    expect(requests.map((v) => v[1]?.method)).toEqual([
      'GET',
      'POST',
      'GET',
      'POST',
      'POST',
      'POST',
      'DELETE',
      'DELETE',
    ])
    expect(
      requests.every(
        ([url, init]) =>
          !String(url).includes(owner) &&
          !String(url).includes(share) &&
          init?.credentials === 'omit' &&
          init.redirect === 'error' &&
          init.referrerPolicy === 'no-referrer' &&
          init.cache === 'no-store',
      ),
    ).toBe(true)
    expect(new Headers(requests[2]![1]?.headers).get('Authorization') === 'Bearer ' + owner).toBe(
      true,
    )
    expect(new Headers(requests[3]![1]?.headers).has('Authorization')).toBe(false)
    expect(requests[3]![1]?.body === JSON.stringify({ token: share })).toBe(true)
    expect(JSON.parse(String(requests[5]![1]?.body))).toEqual({
      ttlMinutes: 10,
      includeLocation: true,
    })
  })
  it('handles offline, rejected, invalid, malformed and obsolete responses without propagating arbitrary text', async () => {
    const request = vi.fn<typeof fetch>()
    vi.stubGlobal('fetch', request)
    request
      .mockRejectedValueOnce(new Error('untrusted detail'))
      .mockResolvedValueOnce(json({ error: { message: 'Expired', requestId: 'correlation' } }, 410))
      .mockResolvedValueOnce(
        json({ meta: { ...areas.meta, source: 'unverified' }, data: areas.data }),
      )
      .mockResolvedValueOnce(new Response('not json', { status: 500 }))
    await expect(read('health')).rejects.toMatchObject({
      status: 0,
      message: expect.stringContaining('Cannot reach'),
    })
    await expect(read('locations')).rejects.toMatchObject({
      status: 410,
      message: 'Expired',
      requestId: 'correlation',
    })
    await expect(read('locations')).rejects.toMatchObject({ status: 502 })
    await expect(read('locations')).rejects.toMatchObject({ status: 500 })
    await expect(matching(Promise.resolve(walks), 'different')).rejects.toMatchObject({
      status: 409,
    })
    await expect(matching(Promise.resolve(walks), area.datasetVersion)).resolves.toBe(walks)
    expect(message(new Error('sensitive'))).not.toContain('sensitive')
    expect(message(new ServiceError('Please retry', 503))).toBe('Please retry')
    const controller = new AbortController()
    controller.abort()
    request.mockRejectedValueOnce(controller.signal.reason)
    await expect(read('health', controller.signal)).rejects.toBe(controller.signal.reason)
  })
})
