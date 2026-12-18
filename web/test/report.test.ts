import { describe, it, expect } from 'vitest'
import { area, areas, fixture, normal, snapshot, walks } from './fixtures'
import { checkDemo } from '../src/offline'
import { matching } from '../src/data'
import { weatherPreset } from '../src/winter/model'
import { validateReport, validateSnapshot } from '../src/winter/validation'

const current = { walk: area.demo, winter: normal.data.settings, comparison: walks.data }
describe('simulated results must match the current walk', () => {
  it('refuses a corrupt or mixed-version public demo before restoring any result', () => {
    const data: Parameters<typeof checkDemo>[0] = {
      locations: areas,
      network: fixture('network'),
      buildings: fixture('buildings'),
      profile: { meta: areas.meta, data: { samples: [] } },
      sun: fixture('solar'),
      shadows: fixture('shadows'),
      routes: walks,
      ground: fixture('point'),
      study: normal,
      grid: fixture('thermal'),
      places: fixture('discover'),
      daily: fixture('discover'),
    }
    checkDemo(data)
    const mismatched = structuredClone(data)
    mismatched.grid.meta.modelVersion += '-obsolete'
    expect(() => checkDemo(mismatched)).toThrow(/public demo/)
    const misaligned = structuredClone(data)
    misaligned.study.data.scenario.hours[23]!.time = area.demo.departure
    expect(() => checkDemo(misaligned)).toThrow(/hours differ/)
    const differentWalk = structuredClone(data)
    differentWalk.routes.data.recommended = 'fastest'
    expect(() => checkDemo(differentWalk)).toThrow(/recommended walk/)
  })
  it('accepts the supported report and matching snapshot', async () => {
    validateReport(normal.data, current)
    validateSnapshot(snapshot, area)
    await expect(matching(Promise.resolve(normal), area.datasetVersion, current)).resolves.toEqual(
      normal,
    )
    expect(weatherPreset('reference', 9.5).airC).toBe(9.5)
    expect(weatherPreset('fog', 9.5)).toEqual({ ...weatherPreset('reference', 9.5), fogPct: 90 })
    expect(weatherPreset('wave', 9.5).airC).toBe(2)
  })
  it('rejects mismatched time, unsupported model, missing runs, recommendation and assumptions on live and frozen views', async () => {
    for (const field of [
      'time',
      'model',
      'hours',
      'routeId',
      'simulated',
      'settings',
      'missing',
      'weather',
      'capacity',
      'totals',
      'source',
    ]) {
      const bad = structuredClone(normal)
      const data = bad.data
      if (field === 'time') data.weatherOnly.hours[11]!.time = data.baseline.hours[13]!.time
      if (field === 'model') data.modelVersion = 'future'
      if (field === 'hours') data.baseline.hours.pop()
      if (field === 'routeId') data.routeId = walks.data.routes[0]!.id
      if (field === 'simulated') Object.assign(data, { simulated: false })
      if (field === 'settings') data.settings.baselineC += 1
      if (field === 'missing') data.scenario.hours[0]!.airC = NaN
      if (field === 'weather') data.weatherOnly.hours[0]!.airC += 1
      if (field === 'capacity') data.settings.shelterCapacity = 0
      if (field === 'totals') data.weatherOnly.totals.peakKw = Infinity
      if (field === 'source') Object.assign(data, { assumptions: null })
      await expect(
        matching(Promise.resolve(bad), area.datasetVersion, current),
      ).rejects.toMatchObject({ status: 409 })
      expect(() =>
        validateSnapshot({ ...snapshot, data: { ...snapshot.data, winterverse: data } }, area),
      ).toThrow()
    }
    expect(() =>
      validateSnapshot({ ...snapshot, data: { ...snapshot.data, winterverse: null } }, area),
    ).toThrow()
    expect(() =>
      validateSnapshot({ ...snapshot, data: { ...snapshot.data, scenarioVersion: 999 } }, area),
    ).toThrow()
  })
})
