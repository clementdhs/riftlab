// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { MlRun } from '@/api'
import { percent } from '@/format'
import { queryPlugin, stubFetch } from '@/testing'
import MlView from './MlView.vue'

// Not symmetric, every cell distinct: reading [cs][deaths] instead of [deaths][cs] fails.
const WIN_RATE = [
  [0.71, 0.74, 0.77],
  [0.61, 0.64, 0.67],
  [0.51, 0.54, 0.57],
  [0.41, 0.44, 0.47],
]

const run: MlRun = {
  trained_at: '2026-12-03T10:00:00',
  model: 'Régression logistique',
  n_games: 32,
  n_wins: 16,
  roles: { BOTTOM: 25, MIDDLE: 7 },
  small_sample: true,
  validation: { tested: 24, accuracy: 0.5, lightgbm_accuracy: 0.45, baseline_accuracy: 0.52, folds: [] },
  factors: [{ feature: 'cs_at_15', label: 'CS à 15 min', importance: 1, direction: 'win', unexpected: false }],
  platinum: null,
  simulator: {
    deaths: [0, 1, 2, 3],
    cs: [60, 80, 100],
    win_rate: WIN_RATE,
    my_mean: { deaths_pre15: 1.6, cs_at_15: 83 },
  },
  loss_types: [],
}

function mountView() {
  return mount(MlView, {
    global: {
      plugins: [queryPlugin()],
      stubs: { CostlyDeaths: true, FactorCompare: true, RouterLink: true },
    },
  })
}

function estimate(wrapper: ReturnType<typeof mountView>) {
  return wrapper.find('.text-\\[40px\\]').text()
}

afterEach(() => vi.unstubAllGlobals())

describe('What-if simulator', () => {
  it('starts the sliders on my averages', async () => {
    stubFetch(() => ({ run, min_games: 10, warn_games: 50 }))
    const wrapper = mountView()
    await flushPromises()

    const [deaths, cs] = wrapper.findAll('input[type="range"]')
    expect((deaths!.element as HTMLInputElement).value).toBe('2') // 1.6 rounds to 2 deaths
    expect((cs!.element as HTMLInputElement).value).toBe('1') // 83 is closest to 80 CS
    expect(estimate(wrapper)).toBe(percent(WIN_RATE[2]![1]!))
  })

  it('reads the grid cell under both sliders', async () => {
    stubFetch(() => ({ run, min_games: 10, warn_games: 50 }))
    const wrapper = mountView()
    await flushPromises()

    const [deaths, cs] = wrapper.findAll('input[type="range"]')
    await deaths!.setValue('3')
    await cs!.setValue('0')
    expect(wrapper.text()).toContain('Morts avant 15 min3')
    expect(wrapper.text()).toContain('CS à 15 min60')
    expect(estimate(wrapper)).toBe(percent(WIN_RATE[3]![0]!))

    await deaths!.setValue('0')
    await cs!.setValue('2')
    expect(estimate(wrapper)).toBe(percent(WIN_RATE[0]![2]!))
  })

  it('says so when no game is imported', async () => {
    stubFetch(() => 404)
    const wrapper = mountView()
    await flushPromises()

    expect(wrapper.text()).toContain('Aucune partie importée')
    expect(wrapper.find('input[type="range"]').exists()).toBe(false)
  })
})
