import type * as GeoJSON from 'geojson'
import type { components } from './api-schema'

type Schema = components['schemas']
export type Envelope<T> = { meta: Meta; data: T }
export type Destination = 'explore' | 'route' | 'twin' | 'lens' | 'thermal' | 'saved'
export type Layer = Exclude<Schema['SnapshotInput']['layer'], 'explore' | 'route' | 'twin' | 'lens'>
export type Building = Schema['BuildingProperties']
export type DaySample = Schema['Sample']
export type PublicSpace = Schema['Recommendation']
export type Pref = Schema['Preference']
export type Change = Schema['Study']
export type Coord = Schema['Coord']
export type Meta = Schema['Meta']
export type Place = Schema['Place']
export type Edit = Schema['Edit']
export type Weather = Schema['Weather']
export type Scene = Schema['Scene']
export type Walk = Schema['Walk']
export type Area = Schema['Area']
export type DelhiIndex = Schema['DelhiIndex']
export type DelhiWalk = Schema['DelhiWalk']
export type DelhiRoute = Schema['DelhiRoute']
export type Sun = Schema['Sun']
export type State = Schema['State']
export type Segment = Schema['Segment']
export type Route = Schema['Route']
export type Comparison = Schema['Comparison']
export type PointResult = Schema['PointResult']
export type Pair = Schema['Pair']
export type Calibration = Schema['Calibration']
export type LensInput = Schema['LensInput']
export type Candidate = Schema['Candidate']
export type LensResult = Schema['LensResult']
export type Selection = Schema['Selection']
export type Camera = Schema['Camera']
export type Cell = Schema['Cell']
export type Grid = Schema['Grid']
export type Simulation = Schema['Simulation']
export type Share = Schema['Share']

// The provider emits GeoJSON type literals even when its schema declares defaults.
// Require those literals for rendering with MapLibre.
export type Buildings = GeoJSON.FeatureCollection<GeoJSON.Polygon, Building>
export type Network = GeoJSON.FeatureCollection<
  GeoJSON.LineString | GeoJSON.Polygon | GeoJSON.Point,
  Schema['NetworkProperties']
>
export type Shadows = Omit<Schema['Shadows'], 'polygons'> & {
  polygons: GeoJSON.FeatureCollection<GeoJSON.Polygon>
}

export type SnapshotInput = Schema['SnapshotInput'] & { winter?: WinterInputs | null }
export type Snapshot = Omit<Schema['Snapshot'], 'scenario'> & {
  scenario: SnapshotInput
  winterverse?: WinterReport | null
}
export type Saved = Omit<Schema['Saved'], 'snapshot'> & { snapshot: Snapshot }
export type WinterInputs = Required<Schema['WinterInputs']>
export type WinterHour = Schema['WinterHour']
export type WinterTotals = Schema['WinterTotals']
export type WinterRun = Schema['WinterRun']
export type WinterReport = Schema['WinterReport'] & { settings: WinterInputs; simulated: true }
