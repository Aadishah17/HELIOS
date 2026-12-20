import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { sceneOf } from '../src/format'
import { area, normal, snapshot, walks } from './fixtures'

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'performance'] })
  vi.stubEnv('VITE_API_BASE_URL', 'https://api.example.org/api/v1')
  vi.resetModules()
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

const response = () => new Response(JSON.stringify(walks))

it('keeps the eleven Thermal reconnect requests and their preflights within the gateway budget', async () => {
  const { read, calculate } = await import('../src/api')
  const walk = area.demo
  const scene = sceneOf(walk)
  const point = area.inspection
  const calls: { at: number; cost: number }[] = []
  vi.stubGlobal('fetch', async (_url: URL, options: RequestInit) => {
    calls.push({ at: performance.now(), cost: options.method === 'POST' ? 2 : 1 })
    return response()
  })
  const restored = Promise.all([
    read('geography/network'),
    read('geography/buildings'),
    calculate('solar/day-profile', scene),
    calculate('solar/position', scene),
    calculate('shadows/calculate', scene),
    calculate('routes/compare', walk),
    calculate('thermal/point', { scene, point }),
    calculate('simulation/winterverse', { walk, point, winter: normal.data.settings }),
    calculate('thermal/grid', { scene, resolution: 24 }),
    calculate('thermal/discover', { scene, sort: 'next' }),
    read('locations'),
  ])
  await vi.advanceTimersByTimeAsync(4000)
  expect(calls).toHaveLength(11)
  await restored
  // The Mumbai stage has a 12-request burst and restores 5 requests per second.
  let remaining = 12
  let previous = 0
  for (const { at, cost } of calls) {
    remaining = Math.min(12, remaining + (at - previous) / 200) - cost
    expect(remaining).toBeGreaterThanOrEqual(0)
    previous = at
  }
})

it('cancels a waiting calculation without sending it or deferring a private save', async () => {
  const { calculate, scenarios } = await import('../src/api')
  const send = vi.fn<typeof fetch>().mockImplementation(async () => response())
  vi.stubGlobal('fetch', send)
  const burst = Array.from({ length: 4 }, () => calculate('routes/compare', area.demo))
  const controller = new AbortController()
  const pending = expect(
    calculate('routes/compare', area.demo, controller.signal),
  ).rejects.toMatchObject({ name: 'AbortError' })
  await vi.advanceTimersByTimeAsync(10)
  controller.abort()
  await Promise.all([...burst, pending, scenarios.save(snapshot.data.scenario)])
  expect(send).toHaveBeenCalledTimes(5)
  expect(String(send.mock.calls.at(-1)?.[0])).toMatch(/\/scenarios$/)
  await vi.advanceTimersByTimeAsync(3000)
  expect(send).toHaveBeenCalledTimes(5)
})
