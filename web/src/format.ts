import type {
  Area,
  Comparison,
  Coord,
  DaySample,
  Place,
  Pref,
  Scene,
  State,
  Walk,
} from './contracts'

export const names: Record<Pref, string> = {
  fastest: 'Fastest',
  sunniest: 'Sunniest',
  shaded: 'Shaded',
  balanced: 'Balanced',
}
export const colors: Record<Pref, string> = {
  fastest: '#75a7ff',
  sunniest: '#ffbe55',
  shaded: '#49dfff',
  balanced: '#48e6ad',
}
export const states: Record<State, string> = {
  sun: 'Direct sun',
  shade: 'In shade',
  unknown: 'Uncertain',
  night: 'Night',
}

export function minutes(seconds: number) {
  return (seconds / 60).toFixed(1).replace(/\.0$/, '') + ' min'
}
export function duration(seconds: number) {
  const total = Math.round(Math.abs(seconds))
  const m = Math.floor(total / 60)
  const s = total % 60
  return (
    (seconds < -0.5 ? '−' : '') + (m ? m + ' min' + (s ? ' ' : '') : '') + (s || !m ? s + ' s' : '')
  )
}
export function distance(metres: number) {
  return metres >= 1000 ? (metres / 1000).toFixed(2) + ' km' : Math.round(metres) + ' m'
}
export function same(a: Coord, b: Coord) {
  return Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) < 1e-7
}
// Consent depends on the exact coordinates in the snapshot, not a map hit tolerance.
export function identicalPoint(a: Coord, b: Coord) {
  return a[0] === b[0] && a[1] === b[1]
}
export function publicPoint(area: Area, point: Coord) {
  return [area.inspection, area.center, area.demo.origin, area.demo.destination].some((p) =>
    identicalPoint(p, point),
  )
}
export function pointString(p: Coord) {
  return p[1].toFixed(5) + ', ' + p[0].toFixed(5)
}
export function placeName(places: Place[], p: Coord) {
  return places.find((place) => same(place.point, p))?.name ?? pointString(p)
}

export function sceneOf({ areaId, datasetVersion, zone, departure, edits, weather }: Walk): Scene {
  return { areaId, datasetVersion, zone, departure, edits, weather }
}

export function selected(comparison?: Comparison) {
  return (
    comparison?.routes.find((r) => r.preference === comparison.recommended) ?? comparison?.routes[0]
  )
}

export function isDemo(area: Area, walk: Walk) {
  const { origin: a, destination: b } = area.demo
  return (
    (identicalPoint(a, walk.origin) && identicalPoint(b, walk.destination)) ||
    (identicalPoint(b, walk.origin) && identicalPoint(a, walk.destination))
  )
}

const pad = (n: number) => String(n).padStart(2, '0')
export const datePart = (iso: string) => iso.slice(0, 10)
export function isStudyDate(value: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || value < '2000-01-01' || value > '2100-12-31') {
    return false
  }
  const day = new Date(value + 'T00:00:00Z')
  return Number.isFinite(day.getTime()) && datePart(day.toISOString()) === value
}
export function lastLensDay(value: string) {
  if (!isStudyDate(value)) return ''
  const end = new Date(value + 'T00:00:00Z')
  end.setUTCDate(end.getUTCDate() + 6)
  const last = datePart(end.toISOString())
  return last < '2100-12-31' ? last : '2100-12-31'
}
export function isStudyTime(value: string) {
  return /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(value)
}
export const dayMinute = (iso: string) => Number(iso.slice(11, 13)) * 60 + Number(iso.slice(14, 16))
export function localDay(iso: string) {
  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'Asia/Kolkata',
  }).format(new Date(iso))
}
export function wallTime(iso: string, seconds = false) {
  return new Intl.DateTimeFormat('en-US', {
    hour: 'numeric',
    minute: '2-digit',
    ...(seconds && { second: '2-digit' }),
    timeZone: 'Asia/Kolkata',
  }).format(new Date(iso))
}

export function setMinute(iso: string, value: number) {
  const n = Math.max(0, Math.min(1439, Math.round(value)))
  return datePart(iso) + 'T' + pad(Math.floor(n / 60)) + ':' + pad(n % 60) + ':00+05:30'
}

export function indiaNow(now = new Date()) {
  return new Date(now.getTime() + 330 * 60000).toISOString().slice(0, 16) + ':00+05:30'
}

// Only a visual preview during scrubbing. All results use the service's exact calculation.
export function interpolate(samples: DaySample[], departure: string) {
  if (samples.length < 2) return
  const t = dayMinute(departure)
  const after = samples.findIndex((sample) => dayMinute(sample.time) >= t)
  if (after <= 0) return after === 0 && t === dayMinute(samples[0]!.time) ? samples[0] : undefined
  const low = samples[after - 1]!
  const high = samples[after]!
  const f = (t - dayMinute(low.time)) / Math.max(1, dayMinute(high.time) - dayMinute(low.time))
  const shortest = ((high.azimuthDeg - low.azimuthDeg + 540) % 360) - 180
  return {
    time: departure,
    azimuthDeg: (low.azimuthDeg + f * shortest + 360) % 360,
    elevationDeg: low.elevationDeg + f * (high.elevationDeg - low.elevationDeg),
  }
}
