import type { Edit, Weather, WinterHour, WinterInputs, WinterTotals } from '../contracts'

export const constants: Record<keyof WinterInputs, [string, number, number, boolean?]> = {
  baselineC: ['Reference air (°C)', -20, 60],
  setpointC: ['Indoor target (°C)', 10, 28],
  durationHours: ['Weather event (h)', 1, 24, true],
  basePowerKw: ['Non-heating load (kW)', 0, 100000],
  gridLimitKw: ['Grid capacity (kW)', 0, 200000],
  heatLossKwPerK: ['Heat loss (kW/K)', 0, 5000],
  cop: ['Heating efficiency (COP)', 1, 6],
  shelterCapacity: ['Shelter places', 1, 100000, true],
  initialOccupancy: ['Initial occupants', 0, 100000, true],
  normalRequestsPerHour: ['Requests per hour', 0, 10000],
  clearTripMinutes: ['Clear trip (min)', 1, 60],
  tripsPerHour: ['Vehicle trips per hour', 0, 100000, true],
}
export const fields = Object.keys(constants) as (keyof WinterInputs)[]
export function checkInputs(settings: WinterInputs) {
  for (const key of fields) {
    const [name, min, max, integer] = constants[key]
    const value = settings[key]
    if (
      !Number.isFinite(value) ||
      value < min ||
      value > max ||
      (integer && !Number.isInteger(value))
    ) {
      return (
        name +
        ' requires ' +
        (integer ? 'a whole number' : 'a value') +
        ' from ' +
        min +
        ' to ' +
        max +
        '.'
      )
    }
  }
  return settings.initialOccupancy > settings.shelterCapacity
    ? 'Initial occupancy exceeds shelter capacity.'
    : null
}

const reference: Weather = { airC: 15, fogPct: 0, cloudPct: 0, windMps: 1, humidityPct: 45 }
export const presets = {
  reference,
  drop: { ...reference, airC: 2 },
  fog: { ...reference, fogPct: 90 },
  wave: { airC: 2, fogPct: 90, cloudPct: 65, windMps: 4, humidityPct: 85 },
}
export const labels: Record<keyof typeof presets, string> = {
  reference: 'reference',
  drop: '2 °C only',
  fog: 'Fog only',
  wave: 'Cold wave',
}
export function weatherPreset(key: keyof typeof presets, baselineC: number): Weather {
  return key === 'fog' || key === 'reference' ? { ...presets[key], airC: baselineC } : presets[key]
}

export function studyEdit(edits: Edit[], parcel: Edit, high: boolean) {
  const next = high ? { ...parcel, heightM: 50 * 3.2 } : parcel
  if (edits.some((e) => e.id === parcel.id))
    return edits.map((e) => (e.id === parcel.id ? next : e))
  return edits.length >= 3 ? null : [...edits, next]
}

const formatter = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 })
const whole = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 })
const delay = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
export function presentTotal(metric: keyof WinterTotals, value: number) {
  if (value === 0) return '0'
  if (metric === 'maxDelayMinutes') return value < 0.1 ? '<0.1' : delay.format(value)
  return value < 1 ? '<1' : whole.format(value)
}
export const present = (value: number) =>
  Math.abs(value) > 0 && Math.abs(value) < 0.01
    ? (value < 0 ? '−' : '') + '<0.01'
    : formatter.format(value)
export function delta(before: number, after: number) {
  const change = after - before
  return Math.abs(change) < 1e-8 ? 0 : change
}
export function difference(before: number, after: number) {
  const change = delta(before, after)
  if (change === 0) return '0'
  return (change > 0 ? '+' : '−') + present(Math.abs(change))
}
export const hourName = (time: string) => time.slice(11, 16)
export type HourMetric = Exclude<keyof WinterHour, 'time' | 'capacityHit'>
export const hourly: Record<HourMetric, [string, string]> = {
  airC: ['Air temperature', '°C'],
  fogPct: ['Fog proxy', '%'],
  facadeSunPct: ['Sunlit façades', '%'],
  solarGainKwh: ['Solar gain', 'kWh heat'],
  heatDemandKwh: ['Heat demand', 'kWh heat'],
  deliveredHeatKwh: ['Heat delivered', 'kWh heat'],
  unmetHeatKwh: ['Unmet heat', 'kWh heat'],
  electricityKwh: ['Electricity used', 'kWh'],
  baseElectricityKwh: ['Base electricity', 'kWh'],
  heatingElectricityKwh: ['Electric heating', 'kWh'],
  shortfallKwh: ['Supply shortfall', 'kWh'],
  requests: ['Requests', 'people'],
  arrivals: ['Arrivals', 'people'],
  departures: ['Departures', 'people'],
  occupancy: ['Shelter occupancy', 'people'],
  waiting: ['Waiting', 'people'],
  inTransit: ['In transit', 'people'],
  delayMinutes: ['Delay per trip', 'min'],
  vehicleDelayHours: ['Vehicle delay', 'h'],
}
export const totals: Record<keyof WinterTotals, [string, string]> = {
  solarGainKwh: hourly.solarGainKwh,
  heatDemandKwh: hourly.heatDemandKwh,
  deliveredHeatKwh: hourly.deliveredHeatKwh,
  unmetHeatKwh: hourly.unmetHeatKwh,
  electricityKwh: hourly.electricityKwh,
  baseElectricityKwh: hourly.baseElectricityKwh,
  heatingElectricityKwh: hourly.heatingElectricityKwh,
  peakKw: ['Peak power', 'kW'],
  shortfallKwh: hourly.shortfallKwh,
  constrainedHours: ['Constrained', 'h'],
  requests: hourly.requests,
  peakOccupancy: ['Peak occupants', 'people'],
  peakWaiting: ['Peak waiting', 'people'],
  maxDelayMinutes: ['Max delay per trip', 'min'],
  vehicleDelayHours: hourly.vehicleDelayHours,
}
export const series = ['baseline', 'weatherOnly', 'scenario'] as const
export const lineNames = { baseline: 'Reference', weatherOnly: 'Weather', scenario: 'With edits' }
export const lineColors = { baseline: '#8cb5ff', weatherOnly: '#58dfb8', scenario: '#ffbd59' }
