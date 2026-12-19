import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import defaults from '../src/winter/defaults.json'
import {
  checkInputs,
  constants,
  difference,
  hourName,
  presentTotal,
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
  it('rounds the simulated totals but computes small changes before rounding', () => {
    expect(presentTotal('heatDemandKwh', 21078.9507)).toBe('21,079')
    expect(presentTotal('electricityKwh', 17386.65)).toBe('17,387')
    expect(presentTotal('maxDelayMinutes', 14.9747)).toBe('15.0')
    expect(presentTotal('maxDelayMinutes', 0.003)).toBe('<0.1')
    expect(presentTotal('peakOccupancy', 169.336)).toBe('169')
    expect(presentTotal('peakWaiting', 0.16)).toBe('<1')
    expect(presentTotal('shortfallKwh', 0)).toBe('0')
    expect(difference(1329.04, 1329.21)).toBe('+0.17')
    expect(difference(17.36, 17.19)).toBe('−0.17')
    expect(difference(123, 123 - 1e-10)).toBe('0')
  })
})
