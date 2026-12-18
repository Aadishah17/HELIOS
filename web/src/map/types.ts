import type { Building, Buildings, Coord, Network } from '../contracts'

export type SurfaceProps = {
  width: number
  height: number
  buildings: Buildings
  network: Network
  onPick: (point: Coord, building?: Building) => void
  onFail: () => void
}
