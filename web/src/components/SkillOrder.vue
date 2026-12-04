<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'
import { api, type SkillFrequent, type SkillSummary } from '@/api'
import { champion, num, signed } from '@/format'

const props = defineProps<{ role: string }>()

const data = useQuery({
  queryKey: computed(() => ['skill-order', props.role]),
  queryFn: () => api.skillOrder(props.role),
  placeholderData: (previous) => previous,
})

const plural = (n: number, word: string) => `${num(n)} ${word}${n > 1 ? 's' : ''}`
const share = (f: SkillFrequent) => `${num(f.count)} sur ${plural(f.games, 'partie')}`
const level6 = (s: SkillSummary) => (s.level6_min === null ? '—' : `${num(s.level6_min, 1)} min`)
/** My level 6 minus the Platinum one: later (positive) is the colour of a loss. */
function gap(mine: SkillSummary, plat: SkillSummary): { text: string; cls: string } | null {
  if (mine.level6_min === null || plat.level6_min === null) return null
  const d = mine.level6_min - plat.level6_min
  const cls = Math.round(d * 10) === 0 ? 'text-muted' : d > 0 ? 'text-loss' : 'text-win'
  return { text: `${signed(d, 1)} min`, cls }
}
</script>

<template>
  <section class="card px-5 pb-4 pt-2">
    <h2 class="card-title mb-0 mt-3">Ordre des sorts et niveau 6</h2>
    <p class="m-0 mt-1 text-xs text-muted">
      Ton ordre de montée le plus fréquent (sort monté en premier à 5 points, puis les autres) et la minute moyenne
      de ton niveau 6, à côté des joueurs {{ data.data.value?.tier === 'PLATINUM' ? 'Platine' : 'de référence' }}
      sur le même champion.
    </p>

    <p v-if="data.error.value" class="text-loss" role="alert">{{ data.error.value.message }}</p>
    <template v-else-if="data.data.value">
      <div v-if="data.data.value.champions.length" class="overflow-x-auto">
        <table class="mt-3 w-full border-collapse text-left">
          <thead>
            <tr class="text-xs text-muted">
              <th scope="col" class="pb-2 font-medium">Champion</th>
              <th scope="col" class="pb-2 font-medium">Ton ordre</th>
              <th scope="col" class="pb-2 font-medium">Ordre Platine</th>
              <th scope="col" class="pb-2 text-right font-medium">Ton niveau 6</th>
              <th scope="col" class="pb-2 text-right font-medium">Niveau 6 Platine</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in data.data.value.champions" :key="c.champion" class="border-t border-line align-top">
              <th scope="row" class="py-3 font-semibold">
                {{ champion(c.champion) }}
                <div class="text-xs font-normal text-muted">{{ plural(c.mine.games, 'partie') }}</div>
              </th>
              <td v-for="s in [c.mine, c.platinum]" :key="s === c.mine ? 'mine' : 'plat'" class="py-3">
                <template v-if="s.order.value">
                  <span class="font-semibold tabular-nums">{{ s.order.value }}</span>
                  <div class="text-xs text-muted">{{ share(s.order) }}</div>
                  <div v-if="s.opening.value" class="text-xs text-muted">début {{ s.opening.value }} ({{ share(s.opening) }})</div>
                </template>
                <span v-else class="text-muted">—<span class="block text-xs">{{ s.games ? 'aucun sort monté à 5' : 'aucune partie' }}</span></span>
              </td>
              <td class="py-3 text-right tabular-nums">
                {{ level6(c.mine) }}
                <div class="text-xs text-muted">sur {{ plural(c.mine.level6_games, 'partie') }}</div>
                <div v-if="gap(c.mine, c.platinum)" class="text-xs" :class="gap(c.mine, c.platinum)!.cls">
                  {{ gap(c.mine, c.platinum)!.text }} vs Platine
                </div>
              </td>
              <td class="py-3 text-right tabular-nums" :class="!c.platinum.level6_games && 'text-muted'">
                {{ level6(c.platinum) }}
                <div class="text-xs text-muted">sur {{ plural(c.platinum.level6_games, 'partie') }}</div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="text-[13px] text-muted">Aucune partie avec l'ordre des sorts pour ce rôle.</p>
      <p v-if="data.data.value.missing_games" class="m-0 mt-2 text-xs text-muted">
        {{ plural(data.data.value.missing_games, 'partie') }} importée{{ data.data.value.missing_games > 1 ? 's' : '' }}
        avant le suivi des sorts : relance <code>python -m riftlab.ingest --rebuild</code> pour les compter.
      </p>
    </template>
  </section>
</template>
