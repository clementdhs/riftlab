<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed, ref, watch } from 'vue'
import { ApiError, api, type ChampionStats } from '@/api'
import BotDuo from '@/components/BotDuo.vue'
import ChampionBenchmark from '@/components/ChampionBenchmark.vue'
import CounterPick from '@/components/CounterPick.vue'
import ItemBuild from '@/components/ItemBuild.vue'
import QueueFilter from '@/components/QueueFilter.vue'
import SkillOrder from '@/components/SkillOrder.vue'
import { champion, num, percent, signed } from '@/format'

const me = useQuery({ queryKey: ['me'], queryFn: api.me })
const role = ref<string | null>(null)
const queue = ref<number | null>(null)
// Matchups only make sense within one role: start on my main role.
watch(() => me.data.value?.main_role_value, (main) => { if (main && role.value === null) role.value = main }, { immediate: true })

const data = useQuery({
  queryKey: computed(() => ['champions', role.value, queue.value]),
  queryFn: () => api.champions(role.value, queue.value),
  enabled: computed(() => me.isSuccess.value),
  placeholderData: (previous) => previous,
})
// Me vs Platinum on the same champion: only within one role.
const bench = useQuery({
  queryKey: computed(() => ['champion-benchmark', role.value]),
  queryFn: () => api.championBenchmark(role.value!),
  enabled: computed(() => me.isSuccess.value && role.value !== null),
  placeholderData: (previous) => previous,
})
const noData = computed(() => me.error.value instanceof ApiError && me.error.value.status === 404)

type SortKey = 'champion' | 'games' | 'winrate' | 'kda' | 'cs_per_min' | 'gold_diff_15'
const columns: { key: SortKey; label: string; numeric: boolean }[] = [
  { key: 'champion', label: 'Champion', numeric: false },
  { key: 'games', label: 'Parties', numeric: true },
  { key: 'winrate', label: 'Victoires', numeric: true },
  { key: 'kda', label: 'KDA', numeric: true },
  { key: 'cs_per_min', label: 'CS/min', numeric: true },
  { key: 'gold_diff_15', label: 'Or à 15 min', numeric: true },
]
const sortKey = ref<SortKey>('games')
const sortDesc = ref(true)
function sortBy(key: SortKey) {
  if (sortKey.value === key) sortDesc.value = !sortDesc.value
  else {
    sortKey.value = key
    sortDesc.value = key !== 'champion'
  }
}
const rows = computed(() => {
  const list = [...(data.data.value?.champions ?? [])]
  const key = sortKey.value
  const dir = sortDesc.value ? -1 : 1
  return list.sort((a, b) => {
    if (key === 'champion') return dir * champion(a.champion).localeCompare(champion(b.champion), 'fr')
    const x = a[key] ?? -Infinity
    const y = b[key] ?? -Infinity
    return x === y ? b.games - a.games : dir * (x - y)
  })
})
const roleLabel = computed(() => me.data.value?.roles.find((r) => r.value === role.value)?.label ?? 'tous les rôles')
const lowWarning = (r: ChampionStats) => `Seulement ${r.games} partie${r.games > 1 ? 's' : ''} : chiffre peu fiable`
const goldClass = (v: number | null) => (v === null || Math.round(v) === 0 ? '' : v > 0 ? 'text-win' : 'text-loss')
</script>

<template>
  <div v-if="noData" class="card p-8 text-center">
    <h1 class="m-0 font-display text-2xl font-bold">Aucune partie importée</h1>
    <p class="text-muted">Renseigne ta clé API puis lance une synchronisation.</p>
    <RouterLink to="/cle-api" class="btn-primary !text-bg">Aller à la page Clé API</RouterLink>
  </div>

  <p v-else-if="me.error.value || data.error.value" class="text-loss" role="alert">
    {{ (me.error.value ?? data.error.value)?.message }}
  </p>

  <template v-else-if="me.data.value && data.data.value">
    <section class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <div class="text-[13px] text-muted">{{ data.data.value.games }} parties · {{ roleLabel }}</div>
        <h1 class="m-0 mt-1 font-display text-[34px] font-bold tracking-tight">Champions</h1>
      </div>
      <div class="flex flex-wrap gap-2">
        <QueueFilter v-model="queue" :queues="me.data.value.queues" />
        <div class="flex flex-wrap gap-2" role="group" aria-label="Rôle">
          <button
            v-for="r in [...me.data.value.roles, { value: null, label: 'Tous les rôles' }]"
            :key="r.label"
            type="button"
            class="h-11 cursor-pointer rounded-lg border bg-transparent px-3.5 text-[13px] font-medium"
            :class="role === r.value ? 'border-accent text-text' : 'border-line text-muted'"
            :aria-pressed="role === r.value"
            @click="role = r.value"
          >
            {{ r.label }}
          </button>
        </div>
      </div>
    </section>

    <p class="m-0 rounded-lg border border-dashed border-line px-4 py-3 text-[13px] text-muted">
      Petit échantillon : chaque ligne donne son nombre de parties.
      <span class="text-loss" aria-hidden="true">⚠</span> signale moins de {{ data.data.value.min_games }} parties :
      la moyenne peut changer beaucoup d'une partie à l'autre.
    </p>

    <section class="card overflow-x-auto px-5 pb-3 pt-2">
      <h2 class="card-title mb-2 mt-3">Stats par champion</h2>
      <table v-if="rows.length" class="w-full border-collapse text-left">
        <thead>
          <tr>
            <th
              v-for="c in columns"
              :key="c.key"
              scope="col"
              class="pb-2 text-xs font-medium text-muted"
              :class="c.numeric && 'text-right'"
              :aria-sort="sortKey === c.key ? (sortDesc ? 'descending' : 'ascending') : undefined"
            >
              <button
                type="button"
                class="cursor-pointer border-0 bg-transparent p-0 text-xs font-medium"
                :class="sortKey === c.key ? 'text-text' : 'text-muted'"
                @click="sortBy(c.key)"
              >
                {{ c.label }}<span v-if="sortKey === c.key" aria-hidden="true"> {{ sortDesc ? '↓' : '↑' }}</span>
              </button>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in rows" :key="r.champion" class="border-t border-line" :class="r.low_sample && 'text-muted'">
            <th scope="row" class="py-3 font-semibold" :class="r.low_sample ? 'text-muted' : 'text-text'">
              {{ champion(r.champion) }}
              <span v-if="r.low_sample" class="ml-1 cursor-help text-loss" :title="lowWarning(r)" role="img" :aria-label="lowWarning(r)">⚠</span>
            </th>
            <td class="py-3 text-right tabular-nums">{{ r.games }}</td>
            <td class="py-3 text-right tabular-nums">
              <div class="flex items-center justify-end gap-2.5">
                <div class="flex h-1.5 w-20 overflow-hidden rounded-full bg-loss" aria-hidden="true">
                  <div class="bg-win" :style="{ width: `${(r.winrate ?? 0) * 100}%` }" />
                </div>
                <span class="w-14 whitespace-nowrap">{{ percent(r.winrate) }}</span>
              </div>
              <div class="text-xs text-muted">{{ r.wins }} V · {{ r.games - r.wins }} D</div>
            </td>
            <td class="py-3 text-right tabular-nums">
              {{ num(r.kda, 2) }}
              <div class="text-xs text-muted">{{ num(r.kills, 1) }} / {{ num(r.deaths, 1) }} / {{ num(r.assists, 1) }}</div>
            </td>
            <td class="py-3 text-right tabular-nums">{{ num(r.cs_per_min, 1) }}</td>
            <td class="py-3 text-right tabular-nums" :class="goldClass(r.gold_diff_15)">{{ signed(r.gold_diff_15) }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="text-muted">Aucune partie pour ce rôle.</p>
    </section>

    <p v-if="role === null" class="card m-0 p-5 text-[13px] text-muted">
      Choisis un rôle pour comparer tes champions aux joueurs Platine.
    </p>
    <p v-else-if="bench.error.value" class="text-loss" role="alert">{{ bench.error.value.message }}</p>
    <ChampionBenchmark v-else-if="bench.data.value" :data="bench.data.value" />
    <CounterPick v-if="role !== null" :role="role" />
    <SkillOrder v-if="role !== null" :role="role" />
    <ItemBuild v-if="role !== null" :role="role" />
    <BotDuo v-if="role === 'BOTTOM' || role === null" :queue="queue" />

    <section class="grid grid-cols-[repeat(auto-fit,minmax(320px,1fr))] gap-4">
      <div
        v-for="side in [
          { title: 'Meilleurs matchups', note: 'Adversaires de lane contre qui tu gagnes au moins une partie sur deux', list: data.data.value.best_matchups },
          { title: 'Pires matchups', note: 'Adversaires de lane contre qui tu perds le plus souvent', list: data.data.value.worst_matchups },
        ]"
        :key="side.title"
        class="card px-5 pb-3 pt-2"
      >
        <h2 class="card-title mb-0 mt-3">{{ side.title }}</h2>
        <p class="m-0 mb-2 mt-1 text-xs text-muted">{{ side.note }}</p>
        <div
          v-for="m in side.list"
          :key="m.champion"
          class="grid grid-cols-[1.4fr_0.8fr_1fr_1fr] items-center gap-3 border-t border-line py-3"
        >
          <div>
            <div class="font-semibold">
              <span class="text-muted">vs</span> {{ champion(m.champion) }}
              <span v-if="m.low_sample" class="ml-1 cursor-help text-loss" :title="lowWarning(m)" role="img" :aria-label="lowWarning(m)">⚠</span>
            </div>
          </div>
          <div><div class="text-xs text-muted">Parties</div>{{ m.games }}</div>
          <div>
            <div class="text-xs text-muted">Victoires</div>
            <span :class="(m.winrate ?? 0) >= 0.5 ? 'text-win' : 'text-loss'">{{ percent(m.winrate) }}</span>
          </div>
          <div><div class="text-xs text-muted">Or @15</div><span :class="goldClass(m.gold_diff_15)">{{ signed(m.gold_diff_15) }}</span></div>
        </div>
        <p v-if="!side.list.length" class="text-[13px] text-muted">
          Aucun adversaire affronté au moins {{ data.data.value.matchup_min_games }} fois.
        </p>
      </div>
    </section>
    <p v-if="data.data.value.unranked_matchups" class="m-0 -mt-2 text-xs text-muted">
      {{ data.data.value.unranked_matchups }} adversaire{{ data.data.value.unranked_matchups > 1 ? 's' : '' }}
      rencontré{{ data.data.value.unranked_matchups > 1 ? 's' : '' }} moins de {{ data.data.value.matchup_min_games }} fois
      {{ data.data.value.unranked_matchups > 1 ? 'ne sont' : "n'est" }} pas classé{{ data.data.value.unranked_matchups > 1 ? 's' : '' }}.
    </p>
  </template>
</template>
