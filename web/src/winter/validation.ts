import { ServiceError } from '../api'
import type {
  Area,
  Comparison,
  Envelope,
  Snapshot,
  Walk,
  WinterInputs,
  WinterReport,
} from '../contracts'
import { checkInputs, fields, hourly, series, totals, type HourMetric } from './model'

export const winterVersion = 'winterverse-1.0.0'
export type StudyContext = { walk: Walk; comparison: Comparison; winter: WinterInputs }

function incompatible(reason: string): never {
  throw new ServiceError(
    'Incompatible Winterverse simulation. ' + reason + ' Reload or ask for a new link.',
    409,
  )
}
export function validateReport(report: WinterReport, expected: StudyContext) {
  const { walk, winter, comparison } = expected
  const target = comparison?.routes?.find((r) => r.preference === comparison.recommended)
  if (!target || report?.routeId !== target.id) incompatible('The recommended walk differs.')
  if (report.simulated !== true || report.modelVersion !== winterVersion)
    incompatible('Check the model version.')
  if (
    !winter ||
    !report.settings ||
    checkInputs(report.settings) ||
    fields.some((k) => report.settings[k] !== winter[k])
  )
    incompatible('Check the study settings.')
  const start = Date.parse(walk.departure)
  const hourKeys = Object.keys(hourly) as HourMetric[]
  if (!Number.isFinite(start) || walk.zone !== 'Asia/Kolkata') incompatible('Invalid departure.')
  for (const key of series) {
    const run = report[key]
    if (!Array.isArray(run?.hours) || run.hours.length !== 24)
      incompatible('Each comparison needs 24 hourly values.')
    if (
      !run.totals ||
      Object.keys(totals).some((k) => !Number.isFinite(run.totals[k as keyof typeof run.totals]))
    )
      incompatible('Missing simulation totals.')
    for (const [i, h] of run.hours.entries()) {
      if (!h || Date.parse(h.time) !== start + i * 3600000)
        incompatible('The simulation hours differ from departure.')
      if (hourKeys.some((k) => !Number.isFinite(h[k])) || typeof h.capacityHit !== 'boolean')
        incompatible('Missing hourly values.')
    }
  }
  if (
    report.baseline.hours[0]!.airC !== winter.baselineC ||
    Math.abs(report.scenario.hours[0]!.airC - walk.weather.airC) > 1e-6 ||
    Math.abs(report.weatherOnly.hours[0]!.airC - walk.weather.airC) > 1e-6 ||
    report.scenario.hours[0]!.fogPct !== walk.weather.fogPct
  ) {
    incompatible('The simulated weather differs.')
  }
  if (
    !Array.isArray(report.parkChanges) ||
    !Array.isArray(report.assumptions) ||
    typeof report.explanation !== 'string' ||
    report.assumptions.some((a) => typeof a !== 'string') ||
    report.parkChanges.some(
      (p) =>
        !p ||
        typeof p.name !== 'string' ||
        ![p.sampleCount, p.beforeMinutes, p.afterMinutes].every(Number.isFinite),
    ) ||
    ![
      report.parkCount,
      report.facadeCount,
      report.parkSunMinutesAfter,
      report.parkSunMinutesBefore,
      report.pointComfort,
      report.routeComfort,
      report.routeAdjustedSunSeconds,
    ].every(Number.isFinite)
  ) {
    incompatible('Missing supporting evidence.')
  }
}

export function validateSnapshot({ data, meta }: Envelope<Snapshot>, area: Area) {
  if (
    data?.datasetVersion !== area.datasetVersion ||
    meta.datasetVersion !== area.datasetVersion ||
    data.scenario?.walk?.areaId !== area.areaId ||
    data.scenario.walk.datasetVersion !== area.datasetVersion
  ) {
    throw new ServiceError('This snapshot uses a different map. Load its dataset to continue.', 409)
  }
  if (data.scenarioVersion !== 1 || meta.scenarioVersion !== 1)
    throw new ServiceError(
      'Unsupported snapshot version. Ask the owner for a compatible link.',
      409,
    )
  if (!data.modelVersion || data.modelVersion !== meta.modelVersion)
    throw new ServiceError('Mismatched calculation versions. Ask the owner for a new link.', 409)
  const { walk, winter, lens } = data.scenario
  if (!data.comparison?.routes?.some((r) => r.preference === data.comparison.recommended))
    incompatible('No matching recommendation.')
  if (lens) {
    const t = Date.parse(walk.departure)
    const { candidate } = lens
    if (
      !candidate ||
      Date.parse(candidate.time) !== t ||
      !(Date.parse(candidate.start) <= t && t <= Date.parse(candidate.end))
    ) {
      throw new ServiceError(
        'This Lens time does not match the scenario. Ask the owner for a new link.',
        409,
      )
    }
  }
  if (!winter && !data.winterverse) return
  if (!winter || !data.winterverse) incompatible('The saved settings or report are missing.')
  validateReport(data.winterverse, { walk, winter, comparison: data.comparison })
}
