// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Counterpick, CounterpickSource } from '@/api'
import { queryPlugin, stubFetch } from '@/testing'
import CounterPick from './CounterPick.vue'

const none: CounterpickSource = { games: 0, wins: 0, winrate: null, gold_diff_15: null, gold_games: 0 }
const base: Counterpick = {
  role: 'BOTTOM',
  opponent: null,
  opponents: [
    { value: 'Caitlyn', mine: 3, platinum: 30 },
    { value: 'Ashe', mine: 0, platinum: 4 },
  ],
  prior_games: 4,
  ranked: [],
  no_data: [],
}
const vsCaitlyn: Counterpick = {
  ...base,
  opponent: 'Caitlyn',
  ranked: [
    {
      champion: 'Jinx', my_games_on_champion: 5, my_winrate_on_champion: 0.6, games: 3, score: 0.6,
      gold_diff_15: 250, gold_games: 3,
      mine: { games: 1, wins: 1, winrate: 1, gold_diff_15: 300, gold_games: 1 },
      platinum: { games: 2, wins: 1, winrate: 0.5, gold_diff_15: 225, gold_games: 2 },
    },
  ],
  no_data: [
    { champion: 'Ezreal', my_games_on_champion: 2, my_winrate_on_champion: 0.5, games: 0, mine: none, platinum: none },
  ],
}

afterEach(() => vi.unstubAllGlobals())

describe('CounterPick', () => {
  it('ranks my champions against the chosen opponent, with game counts', async () => {
    const fetchMock = stubFetch((path) => (path.includes('opponent=') ? vsCaitlyn : base))
    const wrapper = mount(CounterPick, { props: { role: 'BOTTOM' }, global: { plugins: [queryPlugin()] } })
    await flushPromises()

    const options = wrapper.findAll('option').map((o) => o.text())
    expect(options).toEqual(['Choisir…', 'Ashe (0 / 4)', 'Caitlyn (3 / 30)'])
    expect(wrapper.find('table').exists()).toBe(false)

    await wrapper.find('select').setValue('Caitlyn')
    await flushPromises()

    expect(String(fetchMock.mock.lastCall![0])).toBe('/api/counterpick?role=BOTTOM&opponent=Caitlyn')
    const row = wrapper.find('tbody tr').text()
    expect(row).toContain('Jinx')
    expect(row).toContain('sur 3 parties')
    expect(row).toContain('1 V · 0 D')
    expect(row).toContain('1 V · 1 D')
    expect(wrapper.text()).toContain('Sans donnée contre Caitlyn : Ezreal.')
  })
})
