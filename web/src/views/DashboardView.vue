<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed, ref } from 'vue'
import { ApiError, api, type Period } from '@/api'
import BenchmarkCard from '@/components/BenchmarkCard.vue'
import DeathGrid from '@/components/DeathGrid.vue'
import FactorBars from '@/components/FactorBars.vue'
import GoalsSection from '@/components/GoalsSection.vue'
import KpiCard from '@/components/KpiCard.vue'
import MatchRow from '@/components/MatchRow.vue'
import QueueFilter from '@/components/QueueFilter.vue'
import RankCard from '@/components/RankCard.vue'
import WardsCard from '@/components/WardsCard.vue'
import WeeklyCard from '@/components/WeeklyCard.vue'
import { num, percent, rank, signed } from '@/format'

const period = ref<Period>('20')
const role = ref<string | null>(null)
// null = every queue (solo/duo + flex); the Platinum comparison stays solo/duo.
const queue = ref<number | null>(null)
const periods: { value: Period; label: string }[] = [
  { value: '20', label: '20 parties' },
  { value: '50', label: '50 parties' },
  { value: 'season', label: 'Saison' },
]

const me = useQuery({ queryKey: ['me'], queryFn: api.me })
const ml = useQuery({ queryKey: ['ml'], queryFn: api.ml })
const dashboard = useQuery({
  queryKey: computed(() => ['dashboard', period.value, role.value, queue.value]),
  queryFn: () => api.dashboard(period.value, role.value, queue.value),
  enabled: computed(() => me.isSuccess.value),
  placeholderData: (previous) => previous,
})
// Same query as GoalsSection's (shared cache): the CS/min goal, if any, gives the KPI its note.
const goals = useQuery({
  queryKey: computed(() => ['goals', role.value, queue.value]),
  queryFn: () => api.goals(role.value, queue.value),
  enabled: computed(() => me.isSuccess.value),
  placeholderData: (previous) => previous,
})
const csGoal = computed(() => goals.data.value?.goals.find((g) => g.stat === 'cs_per_min'))

const noData = computed(() => me.error.value instanceof ApiError && me.error.value.status === 404)
const kpis = computed(() => {
  const d = dashboard.data.value
  if (!d) return []
  const k = d.kpis
  return [
    { label: 'Victoires', value: percent(k.winrate), note: `${k.wins} V · ${k.losses} D` },
    { label: 'CS / minute', value: num(k.cs_per_min, 1), note: csGoal.value ? `Objectif ${num(csGoal.value.target, 1)}` : 'Moyenne par partie' },
    { label: "Écart d'or à 15 min", value: signed(k.gold_diff_15), note: 'Face à ton adversaire direct' },
    { label: 'Morts avant 15 min', value: num(k.deaths_pre15, 1), note: `Moyenne sur ${d.games} partie(s)` },
  ]
})
const hotspot = computed(() => {
  const h = dashboard.data.value?.deaths_map.hotspot
  return h ? `Point chaud : ${h.zone}, entre ${h.from_min} et ${h.to_min} min.` : 'Aucune mort avant 15 min.'
})
</script>

<template>
  <div v-if="noData" class="card p-8 text-center">
    <h1 class="m-0 font-display text-2xl font-bold">Aucune partie importée</h1>
    <p class="text-muted">Renseigne ta clé API puis lance une synchronisation.</p>
    <RouterLink to="/cle-api" class="btn-primary !text-bg">Aller à la page Clé API</RouterLink>
  </div>

  <p v-else-if="me.error.value" class="text-loss" role="alert">{{ me.error.value.message }}</p>

  <template v-else-if="me.data.value">
    <section class="flex flex-wrap items-end justify-between gap-3">
      <div>
        <div class="text-[13px] text-muted">
          {{ me.data.value.riot_id }}<template v-if="me.data.value.main_role"> · {{ me.data.value.main_role }}</template>
        </div>
        <h1 class="m-0 mt-1 font-display text-[34px] font-bold tracking-tight">
          {{ rank(me.data.value.tier, me.data.value.division, me.data.value.lp) }}
        </h1>
      </div>
      <div class="flex flex-wrap gap-2">
        <QueueFilter v-model="queue" :queues="me.data.value.queues" />
        <div class="flex gap-2" role="group" aria-label="Rôle">
          <button
            v-for="r in [{ value: null, label: 'Tous les rôles' }, ...me.data.value.roles]"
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
        <div class="flex gap-2" role="group" aria-label="Période">
          <button
            v-for="p in periods"
            :key="p.value"
            type="button"
            class="h-11 cursor-pointer rounded-lg border bg-transparent px-3.5 text-[13px] font-medium"
            :class="period === p.value ? 'border-accent text-text' : 'border-line text-muted'"
            :aria-pressed="period === p.value"
            @click="period = p.value"
          >
            {{ p.label }}
          </button>
        </div>
      </div>
    </section>

    <template v-if="dashboard.data.value">
      <section class="grid grid-cols-[repeat(auto-fit,minmax(220px,1fr))] gap-4">
        <KpiCard v-for="k in kpis" :key="k.label" v-bind="k" />
      </section>

      <section class="flex flex-wrap items-start gap-4">
        <div class="flex min-w-0 flex-[999_1_560px] flex-col gap-4">
          <WeeklyCard />

          <RankCard />

          <GoalsSection :role="role" :queue="queue" :roles="me.data.value.roles" />

          <BenchmarkCard :benchmark="dashboard.data.value.benchmark" />

          <WardsCard :period="period" :role="role" />

          <div class="card px-5 pb-3 pt-2">
            <h2 class="card-title mb-2 mt-3">Dernières parties</h2>
            <MatchRow v-for="m in dashboard.data.value.recent" :key="m.match_id" :match="m" />
            <p v-if="!dashboard.data.value.recent.length" class="text-muted">Aucune partie pour ce filtre.</p>
          </div>
        </div>

        <aside class="flex min-w-0 flex-[1_1_340px] flex-col gap-4">
          <div class="card flex flex-col gap-3.5 p-5">
            <div>
              <h2 class="card-title">Ce qui fait gagner tes parties</h2>
              <p class="m-0 mt-1 text-xs text-muted">Importance des facteurs (modèle entraîné sur tes parties)</p>
            </div>
            <template v-if="ml.data.value?.run">
              <FactorBars :factors="ml.data.value.run.factors" :limit="3" />
              <p class="m-0 text-xs text-muted">
                Corrélations sur {{ ml.data.value.run.n_games }} parties, pas des causes ·
                <RouterLink to="/analyses">voir les analyses</RouterLink>
              </p>
            </template>
            <p v-else-if="ml.isSuccess.value" class="m-0 rounded-lg border border-dashed border-line p-4 text-[13px] text-muted">
              Modèle pas encore entraîné : <RouterLink to="/analyses">Analyses ML</RouterLink>.
            </p>
          </div>

          <div class="card flex flex-col gap-3.5 p-5">
            <div>
              <h2 class="card-title">Où tu meurs avant 15 min</h2>
              <p class="m-0 mt-1 text-xs text-muted">
                {{ dashboard.data.value.deaths_map.total }} morts sur la carte, {{ dashboard.data.value.games }} parties
              </p>
            </div>
            <DeathGrid :grid="dashboard.data.value.deaths_map.grid" />
            <p class="m-0 text-[13px] text-muted">{{ hotspot }}</p>
          </div>
        </aside>
      </section>
    </template>
    <p v-else-if="dashboard.error.value" class="text-loss" role="alert">{{ dashboard.error.value.message }}</p>
  </template>
</template>
