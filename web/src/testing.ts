// Test helpers: a fresh vue-query client per test and a fake `fetch` answering by path.
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'
import { vi } from 'vitest'

export function queryPlugin(): [typeof VueQueryPlugin, { queryClient: QueryClient }] {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return [VueQueryPlugin, { queryClient }]
}

/** Replaces `fetch`: `route(path)` gives the JSON body, or a number for an error status. */
export function stubFetch(route: (path: string) => unknown) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const body = route(String(input))
    const status = typeof body === 'number' ? body : 200
    return new Response(JSON.stringify(status === 200 ? body : { detail: `Erreur ${status}` }), {
      status,
      headers: { 'Content-Type': 'application/json' },
    })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}
