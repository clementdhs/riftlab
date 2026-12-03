<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { api } from '@/api'
import { champion, clock, percent, shortDate, signed } from '@/format'

const query = useQuery({ queryKey: ['costly-deaths'], queryFn: api.costlyDeaths })

/** A cost in percentage points: -0.083 → "−8 pts". */
function points(cost: number | null | undefined): string {
  return cost === null || cost === undefined ? '–' : `${signed(cost * 100)} pts`
}
</script>

<template>
  <section class="card flex flex-col gap-3.5 p-5">
    <div>
      <h2 class="card-title">Tes 10 morts les plus coûteuses</h2>
      <p class="m-0 mt-1 text-[13px] leading-relaxed text-muted">
        Pour chaque mort, la chance de victoire de ton équipe estimée juste avant et juste après. Le modèle ne voit
        la partie qu'une fois par minute : pour une mort à 7:23, on compare 7:00 et 8:00, donc tout ce qui se passe
        dans cette minute (un combat, un dragon) compte aussi.
        <template v-if="query.data.value?.avg_cost != null">
          En moyenne, une de tes morts coûte <strong class="text-text">{{ points(query.data.value.avg_cost) }}</strong>
          ({{ query.data.value.counted }} morts comptées).
        </template>
      </p>
    </div>

    <p v-if="query.error.value" class="m-0 text-loss" role="alert">{{ query.error.value.message }}</p>
    <p v-else-if="query.data.value && !query.data.value.model" class="m-0 text-muted">
      Le modèle de probabilité de victoire n'est pas encore entraîné.
    </p>
    <p v-else-if="query.data.value && !query.data.value.deaths.length" class="m-0 text-muted">Aucune mort à classer.</p>

    <ol v-else-if="query.data.value" class="m-0 flex list-none flex-col gap-1 p-0">
      <li v-for="(d, i) in query.data.value.deaths" :key="`${d.match_id}-${d.minute_after}`">
        <RouterLink
          :to="{ name: 'match', params: { id: d.match_id } }"
          class="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg px-3 py-2 text-[13px] text-text no-underline hover:bg-line/40"
        >
          <span class="w-5 text-muted">{{ i + 1 }}</span>
          <span class="min-w-[150px] flex-1">
            <strong>{{ champion(d.champion) }}</strong>
            <span class="text-muted"> · {{ d.role ?? '?' }} · {{ shortDate(d.game_start) }}</span>
          </span>
          <span class="min-w-[170px] flex-1">
            Mort à {{ clock(d.time_ms) }} · {{ d.zone }}
            <span v-if="d.deaths > 1" class="text-muted"> · {{ d.deaths }} morts dans la minute</span>
          </span>
          <span class="text-muted">{{ percent(d.p_before) }} → {{ percent(d.p_after) }}</span>
          <strong class="w-16 text-right text-loss">{{ points(d.cost) }}</strong>
        </RouterLink>
      </li>
    </ol>

    <p class="m-0 text-xs text-muted">
      Estimation d'un modèle appris sur les parties des joueurs Platine, jamais les tiennes. C'est une corrélation,
      pas une cause : une grosse baisse peut venir d'un combat perdu autour de ta mort, pas de la mort seule.
    </p>
  </section>
</template>
