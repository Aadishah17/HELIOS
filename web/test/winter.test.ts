import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import defaults from '../src/winter/defaults.json'
import {
  checkInputs,
  constants,
  difference,
  hourName,
  presets,
  studyEdit,
} from '../src/winter/model'
import type { Area } from '../src/contracts'
const area = JSON.parse(readFileSync('../contracts/fixtures/locations.json', 'utf8')).data
  .areas[0] as Area

describe('Winterverse controls', () => {
  it('keeps defaults and all ranges consistent with the API', () => {
    expect(defaults).toEqual(JSON.parse(readFileSync('../contracts/winter.json', 'utf8')))
    expect(checkInputs(defaults)).toBeNull()
    for (const [name, [, min, max]] of Object.entries(constants)) {
      expect(checkInputs({ ...defaults, [name]: min - 1 })).toBeTruthy()
      expect(checkInputs({ ...defaults, [name]: max + 1 })).toBeTruthy()
    }
    expect(checkInputs({ ...defaults, durationHours: 2.5 })).toBeTruthy()
    expect(checkInputs({ ...defaults, shelterCapacity: 10, initialOccupancy: 11 })).toMatch(
      /capacity/,
    )
    expect(checkInputs({ ...defaults, basePowerKw: Infinity })).toBeTruthy()
  })
  it('isolates cold and fog effects from combined conditions', () => {
    expect(presets.reference).toEqual({
      airC: 15,
      fogPct: 0,
      humidityPct: 45,
      cloudPct: 0,
      windMps: 1,
    })
    expect(presets.drop).toEqual({ ...presets.reference, airC: 2 })
    expect(presets.fog).toEqual({ ...presets.reference, fogPct: 90 })
    expect(presets.wave).toEqual({ airC: 2, fogPct: 90, humidityPct: 85, cloudPct: 65, windMps: 4 })
  })
  it('switches parcels while preserving other buildings and never exceeds the maximum', () => {
    const small = area.parcel
    const high = studyEdit([], small, true)!
    expect(high).toEqual([{ ...small, heightM: 160 }])
    expect(studyEdit(high, small, false)).toEqual([small])
    const others = ['one', 'two', 'three'].map((id) => ({ ...small, id }))
    expect(studyEdit(others, small, true)).toBeNull()
    expect(studyEdit([others[0]!, small], small, true)).toEqual([others[0], ...high])
  })
  it('formats small model changes and midnight without false precision', () => {
    expect(difference(2, 2)).toBe('0')
    expect(difference(2, 2.0001)).toBe('+<0.01')
    expect(difference(1, 0)).toBe('−1')
    expect(hourName('2026-12-18T00:30:00+05:30')).toBe('00:30')
  })
})
