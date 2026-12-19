import { act, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { scenarios } from '../src/api'
import ShareTools from '../src/components/ShareTools'
import type { Coord } from '../src/contracts'
import { DataContext, type Queries } from '../src/data'
import { pointString } from '../src/format'
import { makeSpace, SpaceContext } from '../src/state'
import { area, snapshot, walks } from './fixtures'

vi.mock('../src/vault', () => ({ remember: vi.fn() }))

const centre: Coord = [area.center[0] + 0.001, area.center[1] - 0.001]
const camera = { ...snapshot.data.scenario.camera, center: centre }
const original = { ...snapshot.data.scenario, camera }
const ownerKey = 'o'.repeat(43)
const create = () => screen.getByRole('button', { name: 'Create read-only link' })
const toggle = () => screen.getByLabelText(/Include the (current|saved) map centre/)
const qr = () => screen.findByLabelText('Manual code')

beforeEach(() => {
  Object.assign(HTMLDialogElement.prototype, {
    showModal(this: HTMLDialogElement) {
      this.open = true
    },
    close(this: HTMLDialogElement) {
      this.open = false
    },
  })
  vi.spyOn(scenarios, 'save').mockImplementation(async (scenario) => ({
    meta: snapshot.meta,
    data: { ownerKey, snapshot: { ...snapshot.data, id: 'copy', scenario } },
  }))
  vi.spyOn(scenarios, 'share').mockResolvedValue({
    meta: snapshot.meta,
    data: { shareId: 'link', token: 'q'.repeat(43), expiresAt: snapshot.data.createdAt, url: '' },
  })
  vi.spyOn(scenarios, 'open').mockResolvedValue({
    meta: snapshot.meta,
    data: { ...snapshot.data, scenario: original },
  })
})

afterEach(() => {
  vi.restoreAllMocks()
})

function setup(
  dialog: 'share' | 'save' | null,
  custom = false,
  privateLensFocus = false,
  walkOverride?: typeof area.demo,
) {
  const store = makeSpace(area)
  const walk = walkOverride ?? (custom ? { ...area.demo, origin: area.inspection } : area.demo)
  const data = { page: 'saved', walk, comparison: walks.data } as Queries
  store.setState({
    dialog,
    camera,
    privateLensFocus,
    saved: [
      {
        id: snapshot.data.id,
        ownerKey,
        routeId: 'walk',
        departure: walk.departure,
        createdAt: snapshot.data.createdAt,
        shares: [],
      },
    ],
  })
  render(
    <MemoryRouter>
      <SpaceContext.Provider value={store}>
        <DataContext.Provider value={data}>
          <ShareTools />
        </DataContext.Provider>
      </SpaceContext.Provider>
    </MemoryRouter>,
  )
  return store
}

it('previews a moved tower and requires location approval independently of camera consent', async () => {
  const edit = { ...area.parcel, center: centre }
  setup('share', false, false, { ...area.demo, edits: [edit] })
  expect(screen.getByText(pointString(centre))).toBeVisible()
  expect(create()).toBeDisabled()
  fireEvent.click(toggle())
  expect(create()).toBeDisabled()
  fireEvent.click(screen.getByLabelText(/Include my selected locations/))
  fireEvent.click(create())
  await qr()
  expect(scenarios.share).toHaveBeenCalledWith('copy', ownerKey, true, 60)
})

it('checks saved tower coordinates again when creating another link', async () => {
  const moved = { ...area.parcel, center: centre }
  const walk = { ...area.demo, edits: [moved] }
  vi.mocked(scenarios.open).mockResolvedValueOnce({
    ...snapshot,
    data: { ...snapshot.data, scenario: { ...snapshot.data.scenario, walk } },
  })
  setup(null)
  fireEvent.click(screen.getByRole('button', { name: 'Share' }))
  const share = await screen.findByRole('button', { name: 'Create read-only link' })
  expect(share).toBeDisabled()
  expect(scenarios.share).not.toHaveBeenCalled()
})

it('allows the public 50-storey study yet requires renewed approval if the selected point changes', () => {
  const edits = [{ ...area.parcel, heightM: 160 }]
  const store = setup('share', false, false, { ...area.demo, edits })
  expect(create()).toBeEnabled()
  act(() => store.setState({ point: centre }))
  expect(create()).toBeDisabled()
  fireEvent.click(screen.getByLabelText(/Include my selected locations/))
  expect(create()).toBeEnabled()
  act(() => store.setState({ point: [centre[0] + 0.0001, centre[1]] }))
  expect(create()).toBeDisabled()
})

it('shares the demo immediately with a public centre and the chosen zoom and orientation', async () => {
  const store = setup('share')
  expect(toggle()).not.toBeChecked()
  expect(screen.getByText(pointString(area.center))).toBeVisible()
  fireEvent.click(create())
  await qr()
  expect(scenarios.save).toHaveBeenCalledWith(
    expect.objectContaining({ camera: { ...camera, center: area.center } }),
  )
  expect(scenarios.share).toHaveBeenCalledWith('copy', ownerKey, false, 60)
  expect(store.getState().camera).toEqual(camera)
})

it('keeps location and camera consent separate and binds camera consent to the previewed position', async () => {
  const store = setup('share', true)
  fireEvent.click(toggle())
  expect(screen.getByText(pointString(centre))).toBeVisible()
  expect(create()).toBeDisabled()
  fireEvent.click(screen.getByLabelText(/Include my selected locations/))
  const newCentre: Coord = [centre[0], area.center[1]]
  act(() => store.setState({ camera: { ...camera, center: newCentre } }))
  expect(toggle()).not.toBeChecked()
  fireEvent.click(create())
  await qr()
  expect(vi.mocked(scenarios.save).mock.calls[0]![0].camera.center).toEqual(area.center)
  expect(scenarios.share).toHaveBeenCalledWith('copy', ownerKey, true, 60)
})

it('allows explicit camera restoration when saving a walk, even after clearing Lens', async () => {
  setup('save', false, true)
  expect(screen.getByText(/previous Lens location/)).toBeVisible()
  fireEvent.click(toggle())
  fireEvent.click(screen.getByRole('button', { name: 'Save snapshot' }))
  await screen.findByRole('button', { name: 'Save current walk' })
  expect(scenarios.save).toHaveBeenCalledWith(expect.objectContaining({ camera }))
  expect(scenarios.share).not.toHaveBeenCalled()
})

it('shares a newly centred copy of a saved private view by default and preserves the original', async () => {
  const store = setup(null)
  fireEvent.click(screen.getByRole('button', { name: 'Share' }))
  await screen.findByText(/recalculate/i)
  fireEvent.click(create())
  await qr()
  expect(scenarios.save).toHaveBeenCalledWith({
    ...original,
    camera: { ...camera, center: area.center },
  })
  expect(scenarios.share).toHaveBeenCalledWith('copy', ownerKey, false, 60)
  expect(store.getState().saved.map((record) => record.id)).toEqual(['copy', snapshot.data.id])
  expect(original.camera.center).toEqual(centre)
})

it('reuses a saved view only after an explicit opt-in and forgets consent on close', async () => {
  setup(null)
  const open = async () => {
    fireEvent.click(screen.getByRole('button', { name: 'Share' }))
    await screen.findByLabelText(/Include the saved map centre/)
  }
  await open()
  fireEvent.click(toggle())
  fireEvent.click(screen.getByRole('button', { name: 'Close' }))
  await open()
  expect(toggle()).not.toBeChecked()
  fireEvent.click(toggle())
  fireEvent.click(create())
  await qr()
  expect(scenarios.save).not.toHaveBeenCalled()
  expect(scenarios.share).toHaveBeenCalledWith(snapshot.data.id, ownerKey, true, 60)
})

it('does not retry against the private record when camera consent is withdrawn after a link error', async () => {
  setup('share')
  vi.mocked(scenarios.save).mockImplementationOnce(async (scenario) => ({
    meta: snapshot.meta,
    data: { ownerKey, snapshot: { ...snapshot.data, id: 'private', scenario } },
  }))
  vi.mocked(scenarios.share).mockRejectedValueOnce(new Error('offline'))
  fireEvent.click(toggle())
  fireEvent.click(create())
  await screen.findByRole('alert')
  expect(scenarios.share).toHaveBeenNthCalledWith(1, 'private', ownerKey, true, 60)
  fireEvent.click(toggle())
  expect(screen.getByText(/recalculate/i)).toBeVisible()
  fireEvent.click(create())
  await qr()
  expect(vi.mocked(scenarios.save).mock.calls[1]![0].camera.center).toEqual(area.center)
  expect(scenarios.share).toHaveBeenNthCalledWith(2, 'copy', ownerKey, false, 60)
})
