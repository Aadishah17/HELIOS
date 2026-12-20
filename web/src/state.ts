import { createContext, useContext } from 'react'
import { createStore, useStore } from 'zustand'
import { inside } from './map/geometry'
import { publicPoint } from './format'
import { remember } from './vault'
import type {
  Area,
  Camera,
  Coord,
  Edit,
  Envelope,
  Layer,
  Saved,
  Share,
  Snapshot,
  Walk,
  Selection,
  Building,
  PublicSpace,
  WinterInputs,
} from './contracts'
import winterDefaults from './winter/defaults.json'
import { validateSnapshot } from './winter/validation'

export type Dialog =
  | 'help'
  | 'settings'
  | 'save'
  | 'share'
  | 'receive'
  | 'diagnostics'
  | 'layers'
  | 'search'
  | 'city-walk'
  | 'details'
export type Pick = 'origin' | 'destination' | 'inspect' | 'move' | 'add'
export type Command =
  | {
      type:
        | 'reset'
        | 'fit'
        | 'north'
        | 'closer'
        | 'further'
        | 'rotateLeft'
        | 'rotateRight'
        | 'tilt'
        | 'flat'
    }
  | { type: 'focus'; point: Coord }
  | { type: 'restore'; camera: Camera }
export type Control = 'paths' | 'buildings' | 'shadows' | 'labels' | 'routes' | 'exposure'
export type LocalSave = PickSaved & { shares: PickShare[] }
type PickSaved = {
  id: string
  ownerKey: Saved['ownerKey']
  createdAt: string
  departure: string
  routeId: string
}
type PickShare = { shareId: Share['shareId']; expiresAt: string }
type Message = { text: string; error?: boolean }
interface Session {
  demoArea: Area
  area: Area
  switchArea: (area: Area) => void
  walk: Walk
  point: Coord
  building: Building | null
  activeEdit: string
  lens: Selection | null
  privateLensFocus: boolean
  frozen: Envelope<Snapshot> | null
  saved: LocalSave[]
  updateSaved: (edit: (current: LocalSave[]) => LocalSave[]) => Promise<LocalSave[]>
  camera: Camera
  command: Command
  layers: Record<Control, boolean>
  thermal: Layer
  winter: WinterInputs
  study: 'skyline' | 'winterverse'
  sort: 'daily' | 'next'
  space: PublicSpace | null
  mode3d: boolean
  lowPower: boolean
  panel: 'normal' | 'expanded' | 'peek'
  dialog: Dialog | null
  picking: Pick | null
  before: Edit[][]
  after: Edit[][]
  playing: boolean
  speed: number
  notice: Message | null
  set: (patch: Partial<Session>) => void
  change: (patch: Partial<Walk>) => void
  inspect: (point: Coord, building?: Building) => void
  edit: (edits: Edit[], active?: string) => void
  undo: () => void
  redo: () => void
  select: (lens: Selection) => void
  open: (snapshot: Envelope<Snapshot>, area?: Area) => void
  reset: () => void
}

export const thermalLayers: Layer[] = ['direct', 'shade', 'daily', 'comfort', 'winter', 'summer']

function defaults(area: Area) {
  return {
    area,
    walk: area.demo,
    point: area.inspection,
    building: null,
    activeEdit: area.parcel.id,
    lens: null,
    privateLensFocus: false,
    frozen: null,
    thermal: 'winter' as const,
    space: null,
    sort: 'next' as const,
    camera: { center: area.center, zoom: 16, pitch: 49, bearing: -23 },
    layers: {
      paths: true,
      buildings: true,
      shadows: true,
      labels: true,
      routes: area.routingAvailable !== false,
      exposure: false,
    },
    mode3d: true,
    winter: winterDefaults,
    study: 'skyline' as const,
    panel: 'normal' as const,
    dialog: null,
    picking: null,
    before: [],
    after: [],
    playing: false,
    speed: 1,
    notice: null,
    command: { type: 'reset' as const },
  }
}

export function makeSpace(demoArea: Area) {
  // A dismissed dialog can still finish a save. Persist changes in the same
  // order as the workspace, even if a new dialog opens during a slow write.
  let writing = Promise.resolve()
  return createStore<Session>((set, get) => ({
    ...defaults(demoArea),
    demoArea,
    switchArea: (area) => set(defaults(area)),
    saved: [],
    updateSaved: async (edit) => {
      const saved = edit(get().saved)
      set({ saved })
      writing = writing
        .then(() => remember(saved))
        .catch(() => {
          set({
            notice: {
              text: 'Encrypted tab storage is unavailable. Keep this page open to manage the link.',
              error: true,
            },
          })
        })
      await writing
      return get().saved
    },
    lowPower: false,
    set: (patch) => set(patch),
    change: (patch) =>
      set((state) => {
        if (state.frozen) return {}
        const endpoints = Boolean(patch.origin || patch.destination)
        return {
          walk: { ...state.walk, ...patch },
          ...(patch.departure &&
            state.lens &&
            patch.departure !== state.lens.candidate.time && { lens: null }),
          ...(endpoints && {
            picking: null,
            command: { type: 'fit' },
            layers: { ...state.layers, routes: true },
          }),
        }
      }),
    inspect: (point, building) =>
      set((state) => (state.frozen ? {} : { point, building: building ?? null, picking: null })),
    edit: (edits, active) =>
      set((state) =>
        state.frozen
          ? {}
          : {
              walk: { ...state.walk, edits },
              activeEdit: active ?? edits.at(-1)?.id ?? state.area.parcel.id,
              before: [...state.before.slice(-29), state.walk.edits],
              after: [],
              picking: null,
              playing: false,
            },
      ),
    undo: () =>
      set((state) => {
        const edits = state.before.at(-1)
        if (!edits || state.frozen) return {}
        return {
          walk: { ...state.walk, edits },
          activeEdit: edits.at(-1)?.id ?? state.area.parcel.id,
          before: state.before.slice(0, -1),
          after: [...state.after, state.walk.edits],
        }
      }),
    redo: () =>
      set((state) => {
        const edits = state.after.at(-1)
        if (!edits || state.frozen) return {}
        return {
          walk: { ...state.walk, edits },
          activeEdit: edits.at(-1)?.id ?? state.area.parcel.id,
          before: [...state.before, state.walk.edits],
          after: state.after.slice(0, -1),
        }
      }),
    select: (lens) => {
      const { walk, frozen, area } = get()
      if (frozen) return
      const point = inside(lens.input.location, area.bounds) ? lens.input.location : area.inspection
      set({
        lens,
        privateLensFocus: !publicPoint(area, point),
        walk: { ...walk, departure: lens.candidate.time },
        playing: false,
        point,
        building: null,
        picking: null,
        command: { type: 'focus', point },
        study: area.routingAvailable === false ? 'skyline' : 'winterverse',
      })
    },
    open: (envelope, area = get().area) => {
      validateSnapshot(envelope, area)
      const { scenario } = envelope.data
      set({
        ...defaults(area),
        frozen: envelope,
        walk: scenario.walk,
        point: scenario.point,
        camera: scenario.camera,
        command: { type: 'restore', camera: scenario.camera },
        mode3d: scenario.camera.pitch > 0,
        lens: scenario.lens,
        privateLensFocus: Boolean(
          scenario.lens && !publicPoint(area, scenario.lens.input.location),
        ),
        winter: scenario.winter ?? envelope.data.winterverse?.settings ?? winterDefaults,
        study: envelope.data.winterverse ? 'winterverse' : 'skyline',
        thermal: thermalLayers.find((layer) => scenario.layer === layer) ?? 'winter',
        activeEdit: scenario.walk.edits[0]?.id ?? area.parcel.id,
      })
    },
    reset: () => set({ ...defaults(demoArea), notice: { text: 'Winter walk restored.' } }),
  }))
}

export const SpaceContext = createContext<ReturnType<typeof makeSpace> | null>(null)
export function useSpace<T>(selector: (state: Session) => T) {
  const store = useContext(SpaceContext)
  if (!store) throw new Error('Missing workspace')
  return useStore(store, selector)
}
