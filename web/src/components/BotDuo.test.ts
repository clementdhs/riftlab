// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { DuoStats, Duos } from '@/api'
import { queryPlugin, stubFetch } from '@/testing'
import BotDuo from './BotDuo.vue'

const stats = (games: number, wins: number, extra: Partial<DuoStats> = {}): DuoStats => ({
  games, wins, winrate: wins / games, gold_diff_15: 250, cs_at_15: 118, xp_diff_10: null,
  deaths_pre15: 0.5, kill_diff_15: null, games_15: games, low_sample: games < 5, ...extra,
})
const duos: Duos = {
  games: 9,
  overall: stats(9, 5),
  min_games: 5,
  with_support: [
    { support: 'Thresh', ...stats(6, 4) },
    { support: 'Nami', ...stats(3, 1, { gold_diff_15: -120, games_15: 2 }) },
  ],
  against: [{ adc: 'Caitlyn', support: 'Lux', ...stats(2, 1) }],
  unknown_support: 0,
  unknown_enemy: 0,
}

afterEach(() => vi.unstubAllGlobals())

describe('BotDuo', () => {
  it('lists my duos with their game counts and flags the small ones', async () => {
    const fetchMock = stubFetch(() => duos)
    const wrapper = mount(BotDuo, { props: { queue: 420 }, global: { plugins: [queryPlugin()] } })
    await flushPromises()

    expect(String(fetchMock.mock.lastCall![0])).toBe('/api/duos?queue=420')
    const rows = wrapper.findAll('tbody tr').map((r) => r.text())
    expect(rows).toHaveLength(3)
    expect(rows[0]).toContain('+ Thresh')
    expect(rows[0]).toContain('4 V · 2 D')
    expect(rows[0]).not.toContain('⚠')
    expect(rows[1]).toContain('+ Nami')
    expect(rows[1]).toContain('−120')
    expect(rows[1]).toContain('sur 2 parties')
    expect(wrapper.findAll('tbody tr')[1]!.find('[role="img"]').attributes('aria-label')).toBe(
      'Seulement 3 parties : chiffre peu fiable',
    )
    expect(rows[2]).toContain('vs Caitlyn + Lux')
    expect(wrapper.find('button').exists()).toBe(false)
  })

  it('says so when there is no ADC game', async () => {
    stubFetch(() => ({ ...duos, games: 0, with_support: [], against: [] }))
    const wrapper = mount(BotDuo, { props: { queue: null }, global: { plugins: [queryPlugin()] } })
    await flushPromises()
    expect(wrapper.text()).toContain('Aucune partie ADC pour cette file.')
  })
})
