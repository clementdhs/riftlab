// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { BuildSide, Builds, MatchPurchases } from '@/buildsApi'
import { queryPlugin, stubFetch } from '@/testing'
import ItemBuild from './ItemBuild.vue'
import PurchaseTimeline from './PurchaseTimeline.vue'

const side = (games: number, minute: number, gold: number, done: number): BuildSide => ({
  games,
  first_back: { games, minute, gold },
  completed_15: { games, count: done, rate: done / games },
  core_slots: [
    { slot: 1, games, items: [{ item_id: 3031, name: "Lame d'infini", games, share: 1, minute: 13.5 }] },
    { slot: 2, games: 0, items: [] },
    { slot: 3, games: 0, items: [] },
  ],
})
const builds: Builds = {
  role: 'BOTTOM',
  champion: 'Jinx',
  champions: [
    { value: 'Jinx', mine: 4, platinum: 30 },
    { value: 'Ezreal', mine: 1, platinum: 12 },
  ],
  missing_purchases: 0,
  rules: { first_back_after_s: 60, group_gap_s: 20, core_min_gold: 2000, completed_by_min: 15 },
  mine: side(4, 5.25, 1150, 1),
  platinum: side(30, 4.5, 1310.4, 21),
}

afterEach(() => vi.unstubAllGlobals())

describe('ItemBuild', () => {
  it('compares my first back and build with Platinum, with game counts', async () => {
    const fetchMock = stubFetch(() => builds)
    const wrapper = mount(ItemBuild, { props: { role: 'BOTTOM' }, global: { plugins: [queryPlugin()] } })
    await flushPromises()

    expect(String(fetchMock.mock.calls[0]![0])).toBe('/api/builds?role=BOTTOM')
    expect(wrapper.findAll('option').map((o) => o.text())).toEqual(['Jinx (4 / 30)', 'Ezreal (1 / 12)'])
    const mine = wrapper.get('[data-side="mine"]').text()
    expect(mine).toContain('5,3 min')
    expect(mine).toContain('1 150 or · 4 parties')
    expect(wrapper.get('[data-side="platinum"]').text()).toContain('1 310 or · 30 parties')
    expect(wrapper.text()).toContain('25 %')
    expect(wrapper.text()).toContain('1 sur 4 parties')
    expect(wrapper.text()).toContain("Lame d'infini")

    await wrapper.get('select').setValue('Ezreal')
    await flushPromises()
    expect(String(fetchMock.mock.calls.at(-1)![0])).toBe('/api/builds?role=BOTTOM&champion=Ezreal')
  })

  it('explains how to fill purchases when none are imported', async () => {
    stubFetch(() => ({ ...builds, champion: null, champions: [] }))
    const wrapper = mount(ItemBuild, { props: { role: 'BOTTOM' }, global: { plugins: [queryPlugin()] } })
    await flushPromises()
    expect(wrapper.text()).toContain('--rebuild')
    expect(wrapper.find('table').exists()).toBe(false)
  })
})

const purchases: MatchPurchases = {
  match_id: 'EUW1_1',
  visits: [
    { timestamp_ms: 5000, gold: 500, first_back: false, items: [
      { timestamp_ms: 5000, item_id: 1055, gold: 450, name: 'Lame de Doran', kind: 'other' },
      { timestamp_ms: 6000, item_id: 2003, gold: 50, name: 'Potion de soin', kind: 'consumable' },
    ] },
    { timestamp_ms: 245_000, gold: 1300, first_back: true, items: [
      { timestamp_ms: 245_000, item_id: 1038, gold: 1300, name: 'BF Glaive', kind: 'other' },
    ] },
  ],
  first_back: { timestamp_ms: 245_000, gold: 1300, items: [1038] },
  core: [{ item_id: 3031, name: "Lame d'infini", timestamp_ms: 750_000 }],
  completed_15: true,
  rules: { first_back_after_s: 60, group_gap_s: 20 },
}

describe('PurchaseTimeline', () => {
  it('lists my shop visits and marks the first back', async () => {
    const fetchMock = stubFetch(() => purchases)
    const wrapper = mount(PurchaseTimeline, { props: { matchId: 'EUW1_1' }, global: { plugins: [queryPlugin()] } })
    await flushPromises()

    expect(String(fetchMock.mock.calls[0]![0])).toBe('/api/matches/EUW1_1/purchases')
    expect(wrapper.findAll('li')).toHaveLength(2)
    expect(wrapper.get('[data-first-back]').text()).toContain('4:05')
    expect(wrapper.text()).toContain('4:05 · 1 300 or')
    expect(wrapper.text()).toContain("Lame d'infini (12:30)")
    expect(wrapper.text()).toContain('Oui')
  })
})
