import { describe, expect, it } from 'vitest'
import { mapRatio, softwareRenderer } from '../src/map/quality'

describe('map rendering quality', () => {
  it('sharpens a stationary map and caps extra pixels on large displays', () => {
    expect(mapRatio(980, 840, 1, false)).toBe(1.5)
    expect(mapRatio(390, 844, 3, false)).toBe(1.8)
    expect(mapRatio(2000, 1500, 2, false)).toBeCloseTo(Math.sqrt(4 / 3))
    expect(mapRatio(3840, 2160, 2, false)).toBe(1)
    expect(mapRatio(980, 840, 2, true)).toBe(1)
  })

  it('budgets motion pixels without penalising small maps or losing all detail on large maps', () => {
    expect(mapRatio(1000, 800, 2, false, true)).toBeCloseTo(Math.sqrt(0.375))
    expect(mapRatio(3840, 2160, 1, true, true)).toBe(0.55)
    expect(mapRatio(320, 600, 2, false, true)).toBe(1)
    expect(mapRatio(0, 0, 1, false, true)).toBe(1)
  })

  it('selects software mode only on an explicit renderer match', () => {
    const detect = (name?: string) =>
      softwareRenderer({
        getContext: () => ({
          getExtension: () => name && { UNMASKED_RENDERER_WEBGL: 1 },
          getParameter: () => name,
        }),
      } as unknown as HTMLCanvasElement)
    expect(detect()).toBe(false)
    expect(detect('ANGLE Intel Graphics Direct3D11')).toBe(false)
    expect(detect('ANGLE Google SwiftShader Device')).toBe(true)
    expect(detect('llvmpipe')).toBe(true)
  })
})
