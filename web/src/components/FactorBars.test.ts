// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { MlFactor } from '@/api'
import FactorBars from './FactorBars.vue'

const factors: MlFactor[] = [
  { feature: 'cs_at_15', label: 'CS à 15 min', importance: 0.4, direction: 'win', unexpected: false },
  { feature: 'deaths_pre15', label: 'Morts avant 15 min', importance: 0.2, direction: 'loss', unexpected: false },
  { feature: 'wards_pre15', label: 'Wards avant 15 min', importance: 0.1, direction: 'loss', unexpected: true },
]

function bars(wrapper: ReturnType<typeof mount>) {
  return wrapper.findAll('li').map((li) => {
    const bar = li.find('[aria-label]')
    return {
      label: li.find('span').text(),
      width: (bar.element as HTMLElement).style.width,
      color: bar.classes().find((c) => c === 'bg-win' || c === 'bg-loss'),
      aria: bar.attributes('aria-label'),
    }
  })
}

describe('FactorBars', () => {
  it('scales each bar against the strongest factor', () => {
    const rows = bars(mount(FactorBars, { props: { factors } }))
    expect(rows.map((r) => r.width)).toEqual(['100%', '50%', '25%'])
  })

  it('keeps the scale of the full list when only the first rows are shown', () => {
    const rows = bars(mount(FactorBars, { props: { factors: [...factors].reverse(), limit: 1 } }))
    expect(rows).toHaveLength(1)
    expect(rows[0]!.width).toBe('25%')
  })

  it('colours bars by direction', () => {
    const rows = bars(mount(FactorBars, { props: { factors } }))
    expect(rows.map((r) => r.color)).toEqual(['bg-win', 'bg-loss', 'bg-loss'])
    expect(rows[0]!.aria).toBe('fait gagner quand ça augmente')
    expect(rows[1]!.aria).toBe('fait perdre quand ça augmente')
  })

  it('flags only the factors going against intuition', () => {
    const items = mount(FactorBars, { props: { factors } }).findAll('li')
    expect(items.map((li) => li.text().includes('sens inattendu'))).toEqual([false, false, true])
  })
})
