import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { computed, watch } from 'vue'
import { api } from './api'

/** Shared state of the background import, polled every second while it runs. */
export function useSync() {
  const queryClient = useQueryClient()
  const status = useQuery({
    queryKey: ['sync'],
    queryFn: api.syncStatus,
    refetchInterval: (query) => (query.state.data?.status === 'running' ? 1000 : false),
  })

  const running = computed(() => status.data.value?.status === 'running')

  watch(
    () => status.data.value?.status,
    (now, before) => {
      // When an import ends, every screen must reload its data.
      if (before === 'running' && now !== 'running') {
        queryClient.invalidateQueries({ predicate: (q) => q.queryKey[0] !== 'sync' })
      }
    },
  )

  const start = useMutation({
    mutationFn: api.startSync,
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['sync'] }),
  })

  return { status, running, start }
}
