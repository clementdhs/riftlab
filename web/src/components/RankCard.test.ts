// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { RankHistory, RankPoint } from '@/api'
import { queryPlugin, stubFetch } from '@/testing'
import RankCard from './RankCard.vue'

function point(tier: string, division: string | null, lp: number, score: number): RankPoint {
  return { recorded_at: '2026-12-03T18:00:00+00:00', tier, division, lp, wins: 20, losses: 18, score }
}

const history: RankHistory = {
  queues: [
    {
      queue_id: 420, label: 'Solo/duo', change: -60,
      points: [point('GOLD', 'I', 20, 1520), point('GOLD', 'II', 60, 1460)],
      current: point('GOLD', 'II', 60, 1460),
    },
    {
      queue_id: 440, label: 'Flex', change: 0,
      points: [point('SILVER', 'I', 10, 1110)],
      current: { ...point('SILVER', 'I', 10, 1110), wins: 3, losses: 1 },
    },
  ],
}

afterEach(() => vi.unstubAllGlobals())

function mountCard() {
  return mount(RankCard, { global: { plugins: [queryPlugin()], stubs: { RankChart: true } } })
}

describe('RankCard', () => {
  it('shows the solo/duo curve first, then flex on demand', async () => {
    const fetchMock = stubFetch(() => history)
    const wrapper = mountCard()
    await flushPromises()

    expect(fetchMock.mock.calls[0]?.[0]).toContain('/api/rank')
    expect(wrapper.find('[data-test="current"]').text()).toBe('Or II · 60 LP')
    expect(wrapper.find('[data-test="change"]').text()).toBe('−60 LP sur 2 synchros')
    expect(wrapper.findComponent({ name: 'RankChart' }).props('points')).toHaveLength(2)

    await wrapper.findAll('button').find((b) => b.text() === 'Flex')!.trigger('click')
    expect(wrapper.find('[data-test="current"]').text()).toBe('Argent I · 10 LP')
    expect(wrapper.text()).toContain('3 V · 1 D · 75 %')
    expect(wrapper.findComponent({ name: 'RankChart' }).exists()).toBe(false)
    expect(wrapper.text()).toContain('après la prochaine synchro')
  })

  it('says when no rank is saved yet', async () => {
    stubFetch(() => ({ queues: [] }))
    const wrapper = mountCard()
    await flushPromises()
    expect(wrapper.findAll('button')).toHaveLength(0)
    expect(wrapper.text()).toContain('Pas encore de rang enregistré')
  })
})
