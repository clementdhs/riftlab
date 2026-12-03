// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { History } from '@/api'
import { queryPlugin, stubFetch } from '@/testing'
import HistoryView from './HistoryView.vue'

const history: History = {
  games: 3,
  wins: 2,
  losses: 1,
  matches: [],
  champions: [
    { value: 'Jinx', games: 2 },
    { value: 'Ahri', games: 1 },
  ],
  queues: [
    { value: 420, label: 'Solo/duo', games: 2 },
    { value: 440, label: 'Flex', games: 1 },
  ],
}

async function mountAt(url: string) {
  const fetchMock = stubFetch(() => history)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/parties', component: HistoryView }],
  })
  await router.push(url)
  const wrapper = mount(HistoryView, {
    global: { plugins: [router, queryPlugin()], stubs: { MatchRow: true, RouterLink: true } },
  })
  await flushPromises()
  const lastPath = () => String(fetchMock.mock.lastCall![0])
  const button = (label: string) => wrapper.findAll('button').find((b) => b.text() === label)!
  return { wrapper, router, fetchMock, lastPath, button }
}

afterEach(() => vi.unstubAllGlobals())

describe('History filters', () => {
  it('reads the filters from the URL', async () => {
    const { wrapper, lastPath, button } = await mountAt('/parties?champion=Jinx&result=loss&queue=420')

    expect(lastPath()).toBe('/api/matches?champion=Jinx&result=loss&queue=420')
    expect((wrapper.find('select').element as HTMLSelectElement).value).toBe('Jinx')
    expect(button('Défaites').attributes('aria-pressed')).toBe('true')
    expect(button('Tous').attributes('aria-pressed')).toBe('false')
    expect(button('Solo/duo').attributes('aria-pressed')).toBe('true')
  })

  it('ignores invalid values in the URL', async () => {
    const { lastPath, button } = await mountAt('/parties?result=foo&champion=')

    expect(lastPath()).toBe('/api/matches?')
    expect(button('Tous').attributes('aria-pressed')).toBe('true')
  })

  it('writes each filter to the URL and queries again', async () => {
    const { wrapper, router, lastPath, button } = await mountAt('/parties')

    await button('Victoires').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({ result: 'win' })
    expect(lastPath()).toBe('/api/matches?result=win')

    await wrapper.find('select').setValue('Ahri')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({ champion: 'Ahri', result: 'win' })
    expect(lastPath()).toBe('/api/matches?champion=Ahri&result=win')

    await button('Flex').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({ champion: 'Ahri', result: 'win', queue: '440' })
    expect(lastPath()).toBe('/api/matches?champion=Ahri&result=win&queue=440')
  })

  it('drops a filter from the URL when set back to all', async () => {
    const { wrapper, router, lastPath, button } = await mountAt('/parties?champion=Jinx&result=loss&queue=420')

    await button('Tous').trigger('click')
    await flushPromises() // each filter reads the URL left by the previous navigation
    await button('Toutes les files').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({ champion: 'Jinx' })
    expect(lastPath()).toBe('/api/matches?champion=Jinx')

    await wrapper.find('select').setValue('')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({})
  })

  it('clears every filter at once', async () => {
    const { router, lastPath, button } = await mountAt('/parties?champion=Jinx&result=loss')

    await button('Effacer les filtres').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.query).toEqual({})
    expect(lastPath()).toBe('/api/matches?')
    expect(button('Effacer les filtres')).toBeUndefined()
  })
})
