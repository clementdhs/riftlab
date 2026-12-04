// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import MatchSummary from './MatchSummary.vue'

describe('MatchSummary', () => {
  it('shows the sentences as one paragraph', () => {
    const wrapper = mount(MatchSummary, {
      props: { sentences: ['Lane perdue à 5 min face à Mordekaiser.', 'Victoire en 21:39.'] },
    })
    expect(wrapper.find('h2').text()).toBe('Résumé')
    expect(wrapper.find('p').text()).toBe('Lane perdue à 5 min face à Mordekaiser. Victoire en 21:39.')
  })

  it('shows nothing without a summary', () => {
    expect(mount(MatchSummary, { props: { sentences: [] } }).find('section').exists()).toBe(false)
  })
})
