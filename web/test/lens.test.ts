import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { dimensions } from '../src/lens/image'
import { annotate, draftOf, mark, validate } from '../src/lens/calibration'
import reference from '../src/lens/reference.json'
import type { LensInput, Pair } from '../src/contracts'

const source = (reference as LensInput).calibration!
const bytes = (hex: string) => Uint8Array.from(Buffer.from(hex.replaceAll(' ', ''), 'hex'))
describe('local-only photo handling', () => {
  it('checks a real PNG and retains the shared reference calibration', () => {
    expect(dimensions(readFileSync('../contracts/lens-reference.png'), 'image/png')).toEqual({
      width: 1000,
      height: 720,
    })
    expect(readFileSync('public/lens-reference.svg', 'utf8')).toEqual(
      readFileSync('../contracts/lens-reference.svg', 'utf8'),
    )
    expect(reference).toEqual(JSON.parse(readFileSync('../contracts/lens-reference.json', 'utf8')))
  })
  it.each([
    ['image/jpeg', 'ffd8 ffe0 0005 616263 ffc2 0011 08 00a0 0140 03 012200 021101 031101 ffd9'],
    ['image/webp', '52494646 16000000 57454250 56503820 0a000000 0000009d012a 4001 a000'],
    ['image/webp', '52494646 12000000 57454250 5650384c 05000000 2f 3fc12700 00'],
  ])('recognises a %s frame', (mime, hex) => {
    expect(dimensions(bytes(hex), mime)).toEqual({ width: 320, height: 160 })
  })
  it('rejects invalid, animated, mislabeled and oversized files before browser decode', () => {
    const png = readFileSync('../contracts/lens-reference.png')
    expect(() => dimensions(png, 'image/jpeg')).toThrow()
    expect(() => dimensions(png, 'image/svg+xml')).toThrow()
    expect(() => dimensions(png.subarray(0, 11), 'image/png')).toThrow()
    const large = Buffer.from(png)
    large.writeUInt32BE(9001, 16)
    expect(() => dimensions(large, 'image/png')).toThrow(/pixel/i)
    const tall = Buffer.from(png)
    tall.writeUInt32BE(8000, 16)
    tall.writeUInt32BE(8000, 20)
    expect(() => dimensions(tall, 'image/png')).toThrow(/pixel/i)
    expect(() => dimensions(bytes('ffd8ffda0001'), 'image/jpeg')).toThrow()
    expect(() =>
      dimensions(
        bytes('524946461600000057454250565038580a000000020000003f01009f0000'),
        'image/webp',
      ),
    ).toThrow()
  })
})
describe('plane calibration', () => {
  it('keeps all original reference coordinates, bearings and independent check', () => {
    expect(annotate(draftOf(source))).toEqual(source)
  })
  it('rejects unmarked points and crossings with degenerate control points', () => {
    const unset = draftOf()
    expect(validate(unset)).toMatch(/mark/i)
    const bad = mark(draftOf(source), 'c2', source.controls[0]!.pixel)
    expect(validate(bad)).toMatch(/different|distinct/i)
  })
  it('allows explicit unknown north and does not use top for calibration', () => {
    const draft = draftOf(source)
    const revised = mark({ ...draft, northDeg: null }, 'top', [0, 0] as Pair)
    expect(annotate(revised)).toEqual({ ...source, top: [0, 0], northDeg: null })
    expect(source.top).not.toEqual([0, 0])
  })
})
