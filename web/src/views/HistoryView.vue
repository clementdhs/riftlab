<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError, api, type HistoryFilters, type MatchResult } from '@/api'
import MatchRow from '@/components/MatchRow.vue'
import { champion as championName, percent } from '@/format'

// The filters live in the URL, so coming back from a game keeps them.
const route = useRoute()
const router = useRouter()
const filters = computed<HistoryFilters>(() => {
  const { champion, result, queue } = route.query
  return {
    champion: typeof champion === 'string' && champion ? champion : null,
    result: result === 'win' || result === 'loss' ? result : null,
    queue: typeof queue === 'string' && queue ? Number(queue) : null,
  }
})
function setFilter(patch: Partial<HistoryFilters>) {
  const next = { ...filters.value, ...patch }
  router.replace({
    query: {
      ...(next.champion ? { champion: next.champion } : {}),
      ...(next.result ? { result: next.result } : {}),
      ...(next.queue !== null ? { queue: String(next.queue) } : {}),
    },
  })
}

const history = useQuery({
  queryKey: computed(() => ['history', filters.value]),
  queryFn: () => api.history(filters.value),
  placeholderData: (previous) => previous,
})
const noData = computed(() => history.error.value instanceof ApiError && history.error.value.status === 404)

const results: { value: MatchResult | null; label: string }[] = [
  { value: null, label: 'Tous' },
  { value: 'win', label: 'Victoires' },
  { value: 'loss', label: 'Défaites' },
]
const queues = computed(() => [
  { value: null as number | null, label: 'Toutes les files' },
  ...(history.data.value?.queues ?? []).map((q) => ({ value: q.value as number | null, label: q.label })),
])
const summary = computed(() => {
  const h = history.data.value
  if (!h) return ''
  const rate = h.games ? ` · ${percent(h.wins / h.games)} de victoires` : ''
  return `${h.games} partie${h.games > 1 ? 's' : ''} · ${h.wins} V – ${h.losses} D${rate}`
})
const filtered = computed(() => {
  const f = filters.value
  return f.champion !== null || f.result !== null || f.queue !== null
})
</script>

<template>
  <div v-if="noData" class="card p-8 text-center">
    <h1 class="m-0 font-display text-2xl font-bold">Aucune partie importée</h1>
    <p class="text-muted">Renseigne ta clé API puis lance une synchronisation.</p>
    <RouterLink to="/cle-api" class="btn-primary !text-bg">Aller à la page Clé API</RouterLink>
  </div>

  <p v-else-if="history.error.value" class="text-loss" role="alert">{{ history.error.value.message }}</p>

  <template v-else-if="history.data.value">
    <section class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <div class="text-[13px] text-muted">Historique</div>
        <h1 class="m-0 mt-1 font-display text-[34px] font-bold tracking-tight">Mes parties</h1>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <label class="sr-only" for="champion-filter">Champion</label>
        <select
          id="champion-filter"
          class="h-11 cursor-pointer rounded-lg border border-line bg-card px-3 text-[13px] font-medium"
          :class="filters.champion ? 'border-accent text-text' : 'text-muted'"
          :value="filters.champion ?? ''"
          @change="setFilter({ champion: ($event.target as HTMLSelectElement).value || null })"
        >
          <option value="">Tous les champions</option>
          <option v-for="c in history.data.value.champions" :key="c.value" :value="c.value">
            {{ championName(c.value) }} ({{ c.games }})
          </option>
        </select>
        <div class="flex gap-2" role="group" aria-label="Résultat">
          <button
            v-for="r in results"
            :key="r.label"
            type="button"
            class="h-11 cursor-pointer rounded-lg border bg-transparent px-3.5 text-[13px] font-medium"
            :class="filters.result === r.value ? 'border-accent text-text' : 'border-line text-muted'"
            :aria-pressed="filters.result === r.value"
            @click="setFilter({ result: r.value })"
          >
            {{ r.label }}
          </button>
        </div>
        <div class="flex gap-2" role="group" aria-label="File">
          <button
            v-for="q in queues"
            :key="q.label"
            type="button"
            class="h-11 cursor-pointer rounded-lg border bg-transparent px-3.5 text-[13px] font-medium"
            :class="filters.queue === q.value ? 'border-accent text-text' : 'border-line text-muted'"
            :aria-pressed="filters.queue === q.value"
            @click="setFilter({ queue: q.value })"
          >
            {{ q.label }}
          </button>
        </div>
      </div>
    </section>

    <section class="card px-5 pb-3 pt-2">
      <div class="mb-2 mt-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 class="card-title">{{ summary }}</h2>
        <button
          v-if="filtered"
          type="button"
          class="cursor-pointer border-0 bg-transparent p-0 text-[13px] text-accent"
          @click="router.replace({ query: {} })"
        >
          Effacer les filtres
        </button>
      </div>
      <MatchRow v-for="m in history.data.value.matches" :key="m.match_id" :match="m" detailed />
      <p v-if="!history.data.value.matches.length" class="text-muted">Aucune partie pour ces filtres.</p>
    </section>
  </template>
</template>
