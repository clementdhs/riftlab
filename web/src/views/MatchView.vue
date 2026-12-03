<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'
import { api, type VersusRow } from '@/api'
import GoldChart from '@/components/GoldChart.vue'
import { champion, clock, minutes, num, thousands, timeAgo } from '@/format'

const props = defineProps<{ id: string }>()

const match = useQuery({
  queryKey: computed(() => ['match', props.id]),
  queryFn: () => api.match(props.id),
})

const chips = computed(() => {
  const s = match.data.value?.stats
  if (!s) return []
  return [
    { label: 'KDA', value: `${s.kills}/${s.deaths}/${s.assists}` },
    { label: 'CS/min', value: num(s.cs_per_min, 1) },
    { label: 'Vision', value: num(s.vision_score) },
    { label: 'Dégâts', value: thousands(s.damage_champs) },
  ]
})

function formatVersus(row: VersusRow, value: number | null): string {
  if (value === null) return '–'
  if (row.unit === '%') return `${num(value)} %`
  return row.label.startsWith('Dégâts') ? thousands(value) : num(value)
}

const verdictClass = { good: 'text-accent', bad: 'text-loss', neutral: 'text-text' }
</script>

<template>
  <p v-if="match.error.value" class="text-loss" role="alert">{{ match.error.value.message }}</p>

  <template v-else-if="match.data.value">
    <section class="flex flex-wrap items-end justify-between gap-4">
      <div>
        <RouterLink to="/" class="inline-block py-1.5 text-[13px]">← Retour aux parties</RouterLink>
        <h1 class="m-0 mt-1 font-display text-[34px] font-bold tracking-tight">
          {{ champion(match.data.value.champion) }} ·
          <span :class="match.data.value.is_remake ? 'text-muted' : match.data.value.win ? 'text-win' : 'text-loss'">
            {{ match.data.value.is_remake ? 'Remake' : match.data.value.win ? 'Victoire' : 'Défaite' }}
          </span>
        </h1>
        <div class="mt-1.5 text-muted">
          {{ match.data.value.queue }} · {{ minutes(match.data.value.duration_s) }} ·
          {{ timeAgo(match.data.value.game_start) }}
          <template v-if="match.data.value.opponent"> · face à {{ champion(match.data.value.opponent.champion) }}</template>
        </div>
      </div>
      <div class="grid min-w-0 flex-[0_1_560px] grid-cols-4 gap-3">
        <div v-for="c in chips" :key="c.label" class="rounded-[10px] border border-line bg-card px-3.5 py-3">
          <div class="text-xs text-muted">{{ c.label }}</div>
          <div class="mt-0.5 font-display text-[22px] font-bold">{{ c.value }}</div>
        </div>
      </div>
    </section>

    <section class="card p-5">
      <div class="flex flex-wrap items-baseline justify-between gap-2">
        <h2 class="card-title">Écart d'or entre les équipes</h2>
        <span class="text-xs text-muted">Points orange : tes morts · la probabilité de victoire arrive à l'étape 6</span>
      </div>
      <GoldChart :curve="match.data.value.gold_curve" :deaths="match.data.value.my_deaths" />
    </section>

    <section class="flex flex-wrap items-start gap-4">
      <div class="card flex min-w-0 flex-[999_1_560px] flex-col gap-1 p-5">
        <h2 class="card-title mb-2">Moments clés</h2>
        <div
          v-for="(m, i) in match.data.value.moments"
          :key="i"
          class="grid grid-cols-[64px_1fr] gap-4 border-t border-line py-3.5"
        >
          <div class="font-display font-bold" :class="m.kind === 'good' ? 'text-accent' : 'text-loss'">
            {{ clock(m.time_ms) }}
          </div>
          <div>
            <div class="font-semibold">{{ m.title }}</div>
            <div v-if="m.text" class="mt-1 leading-normal text-muted">{{ m.text }}</div>
          </div>
        </div>
        <p v-if="!match.data.value.moments.length" class="text-muted">Aucun moment marquant.</p>
      </div>

      <div class="card min-w-0 flex-[1_1_340px] p-5">
        <h2 class="card-title mb-3">Toi face à ton adversaire</h2>
        <template v-if="match.data.value.opponent">
          <div class="grid grid-cols-[1fr_70px_70px] gap-2.5 pb-2 text-xs text-muted">
            <span>Statistique</span><span class="text-right">Toi</span>
            <span class="text-right">{{ champion(match.data.value.opponent.champion) }}</span>
          </div>
          <div
            v-for="v in match.data.value.versus"
            :key="v.label"
            class="grid grid-cols-[1fr_70px_70px] gap-2.5 border-t border-line py-[11px]"
          >
            <span>{{ v.label }}</span>
            <span class="text-right font-semibold" :class="verdictClass[v.verdict]">{{ formatVersus(v, v.me) }}</span>
            <span class="text-right text-muted">{{ formatVersus(v, v.opp) }}</span>
          </div>
        </template>
        <p v-else class="text-muted">Adversaire de lane introuvable pour cette partie.</p>
      </div>
    </section>
  </template>
</template>
