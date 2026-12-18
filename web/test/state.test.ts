import { describe, it, expect } from 'vitest'
import { area, cold, fixture, snapshot } from './fixtures'
import { makeSpace } from '../src/state'
import { setMinute } from '../src/format'
import type { LensInput, LensResult, Selection } from '../src/contracts'
import reference from '../src/lens/reference.json'
import { presets } from '../src/winter/model'

const lens: Selection = {
  input: reference as LensInput,
  candidate: fixture<LensResult>('lens').data.candidates[0]!,
}
describe('shared versioned scenario', () => {
  it('invalidates the Lens selection only on a new time and preserves edits across weather', () => {
    const { getState } = makeSpace(area)
    getState().edit([area.parcel])
    getState().select(lens)
    expect(getState().walk.departure).toBe(lens.candidate.time)
    expect(getState().study).toBe('winterverse')
    getState().change({ weather: presets.wave })
    expect(getState().lens).toBe(lens)
    expect(getState().walk.edits).toEqual([area.parcel])
    getState().change({ departure: setMinute(area.demo.departure, 750) })
    expect(getState().lens).toBeNull()
    getState().select({ ...lens, input: { ...lens.input, location: [72.82, 19.01] } })
    expect(getState().point).toEqual(area.inspection)
    getState().change({ destination: area.center })
    expect(getState().command.type).toBe('fit')
  })
  it('bounds undo memory and clears redo on branching', () => {
    const { getState } = makeSpace(area)
    getState().undo()
    getState().redo()
    for (let heightM = 2; heightM <= 42; heightM++) getState().edit([{ ...area.parcel, heightM }])
    expect(getState().before).toHaveLength(30)
    getState().undo()
    expect(getState().walk.edits[0]!.heightM).toBe(41)
    getState().redo()
    expect(getState().walk.edits[0]!.heightM).toBe(42)
    getState().undo()
    getState().edit([])
    expect(getState().after).toEqual([])
    getState().set({ winter: { ...cold.data.settings, shelterCapacity: 123 } })
    getState().reset()
    expect(getState().walk).toEqual(area.demo)
    expect(getState().winter.shelterCapacity).toBe(cold.data.settings.shelterCapacity)
    expect(getState().before).toEqual([])
  })
  it('uses only the persisted view while locked and refuses replaced datasets', () => {
    const { getState } = makeSpace(area)
    expect(() =>
      getState().open({ ...snapshot, data: { ...snapshot.data, datasetVersion: 'other' } }),
    ).toThrow()
    getState().open(snapshot)
    const restored = getState()
    expect(restored.frozen).toBe(snapshot)
    expect(restored.study).toEqual('winterverse')
    restored.change({ weather: presets.wave })
    restored.edit([area.parcel])
    restored.select(lens)
    restored.undo()
    restored.redo()
    restored.inspect(area.center)
    expect(getState().walk).toEqual(snapshot.data.scenario.walk)
    expect(getState().point).toEqual(snapshot.data.scenario.point)
    expect(getState().lens).toBeNull()
    getState().set({ frozen: null })
    getState().inspect(area.center)
    expect(getState().point).toEqual(area.center)
  })
})
