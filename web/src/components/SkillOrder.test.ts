// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { SkillOrders, SkillSummary } from '@/api'
import { queryPlugin, stubFetch } from '@/testing'
import SkillOrder from './SkillOrder.vue'

const none: SkillSummary = {
  games: 0,
  order: { value: null, count: 0, games: 0 },
  opening: { value: null, count: 0, games: 0 },
  level6_min: null,
  level6_games: 0,
}
const data: SkillOrders = {
  role: 'BOTTOM',
  tier: 'PLATINUM',
  missing_games: 2,
  champions: [
    {
      champion: 'Jinx',
      mine: {
        games: 3,
        order: { value: 'Q > W > E', count: 2, games: 3 },
        opening: { value: 'Q W E', count: 2, games: 3 },
        level6_min: 7.5,
        level6_games: 2,
      },
      platinum: {
        games: 20,
        order: { value: 'Q > E > W', count: 18, games: 20 },
        opening: { value: 'Q E W', count: 12, games: 20 },
        level6_min: 6.25,
        level6_games: 20,
      },
    },
    { champion: 'Ezreal', mine: { ...none, games: 1, level6_min: 6, level6_games: 1 }, platinum: none },
  ],
}

afterEach(() => vi.unstubAllGlobals())

describe('SkillOrder', () => {
  it('shows my skill order and level 6 next to the Platinum ones, with game counts', async () => {
    const fetchMock = stubFetch(() => data)
    const wrapper = mount(SkillOrder, { props: { role: 'BOTTOM' }, global: { plugins: [queryPlugin()] } })
    await flushPromises()

    expect(String(fetchMock.mock.lastCall![0])).toBe('/api/skill-order?role=BOTTOM')
    const [jinx, ezreal] = wrapper.findAll('tbody tr').map((r) => r.text())
    expect(jinx).toContain('Q > W > E')
    expect(jinx).toContain('2 sur 3 parties')
    expect(jinx).toContain('Q > E > W')
    expect(jinx).toContain('18 sur 20 parties')
    expect(jinx).toContain('7,5 min')
    expect(jinx).toContain('6,3 min')
    expect(jinx).toContain('+1,3 min vs Platine')
    expect(ezreal).toContain('aucun sort monté à 5')
    expect(ezreal).toContain('aucune partie')
    expect(wrapper.text()).toContain('2 parties importées avant le suivi des sorts')
  })
})
