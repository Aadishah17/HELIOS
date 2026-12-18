import type { Calibration, Pair } from '../contracts'

export type Mark = 'base' | 'top' | 'tip' | 'check' | `c${number}`
export type Draft = {
  pixels: Partial<Record<Mark, Pair>>
  ground: Pair[]
  northDeg: number | null
  check: Pair | null
}
export const control = (i: number): Mark => `c${i + 1}`
export const label = (key: Mark) =>
  key === 'base'
    ? 'Base'
    : key === 'tip'
      ? 'Shadow tip'
      : key === 'top'
        ? 'Top'
        : key === 'check'
          ? 'Check'
          : 'Point ' + key.slice(1)
export const markers = (d: Draft): Mark[] => [
  'base',
  'top',
  'tip',
  ...d.ground.map((_, i) => control(i)),
  ...(d.check ? ['check' as const] : []),
]
export function rectangle(width: number, length: number): Pair[] {
  const x = width / 2,
    y = length / 2
  return [
    [-x, y],
    [x, y],
    [x, -y],
    [-x, -y],
  ]
}
export function draftOf(calibration?: Calibration): Draft {
  if (!calibration) return { pixels: {}, northDeg: null, check: null, ground: rectangle(2, 1) }
  const pixels: Draft['pixels'] = { base: calibration.base, tip: calibration.tip }
  if (calibration.top) pixels.top = calibration.top
  if (calibration.check) pixels.check = calibration.check.pixel
  calibration.controls.forEach((c, i) => {
    pixels[control(i)] = c.pixel
  })
  return {
    pixels,
    northDeg: calibration.northDeg ?? null,
    check: calibration.check?.ground ?? null,
    ground: calibration.controls.map((c) => c.ground),
  }
}
export function mark(draft: Draft, key: Mark, pixel: Pair): Draft {
  return { ...draft, pixels: { ...draft.pixels, [key]: pixel } }
}
export function validate(draft: Draft) {
  const missing = markers(draft).find((key) => !draft.pixels[key])
  if (missing) return 'Mark ' + label(missing).toLowerCase() + ' in the image.'
  const controls = draft.ground.map((_, i) => draft.pixels[control(i)]!)
  for (const points of [controls, draft.ground]) {
    if (new Set(points.map((p) => p.join(','))).size !== points.length)
      return 'Each ground reference needs distinct coordinates.'
    const [a, b] = points
    const spread = points.some(
      (p) => Math.abs((p[1] - a![1]) * (b![0] - a![0]) - (p[0] - a![0]) * (b![1] - a![1])) > 1e-8,
    )
    if (!spread)
      return 'Spread points around the shadow. Ground controls cannot all lie on a single line.'
  }
  if (draft.pixels.base!.join(',') === draft.pixels.tip!.join(','))
    return 'Mark a ground tip away from the base.'
  return null
}
export function annotate(draft: Draft): Calibration {
  const error = validate(draft)
  if (error) throw new Error(error)
  return {
    base: draft.pixels.base!,
    top: draft.pixels.top!,
    tip: draft.pixels.tip!,
    northDeg: draft.northDeg,
    controls: draft.ground.map((ground, i) => ({ ground, pixel: draft.pixels[control(i)]! })),
    ...(draft.check && { check: { pixel: draft.pixels.check!, ground: draft.check } }),
  }
}
