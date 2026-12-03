<script setup lang="ts">
import { computed } from 'vue'
import type { BenchmarkStat, ChampionBenchmark, ChampionBenchmarkRow } from '@/api'
import { champion, num, signed } from '@/format'

const props = defineProps<{ data: ChampionBenchmark }>()

const TIER_LABELS: Record<string, string> = { PLATINUM: 'Platine' }
const ROLE_LABELS: Record<string, string> = {
  TOP: 'top', JUNGLE: 'jungle', MIDDLE: 'mid', BOTTOM: 'ADC', UTILITY: 'support',
}
const stats: { key: 'cs' | 'gold' | 'level'; label: string; digits: number }[] = [
  { key: 'cs', label: 'CS', digits: 1 },
  { key: 'gold', label: 'Or', digits: 0 },
  { key: 'level', label: 'Niveau', digits: 1 },
]
const minutes = computed(() => props.data.champions[0]?.minutes.map((m) => m.minute) ?? [10, 15])
const tier = computed(() => TIER_LABELS[props.data.tier] ?? props.data.tier)
const role = computed(() => ROLE_LABELS[props.data.role] ?? props.data.role)
const command = computed(() =>
  props.data.role === 'BOTTOM' ? 'python -m riftlab.compare' : `python -m riftlab.compare --role ${props.data.role}`,
)

function warning(r: ChampionBenchmarkRow): string | null {
  const parts: string[] = []
  if (r.my_low_sample) parts.push(`toi : ${r.my_games} partie${r.my_games > 1 ? 's' : ''}`)
  if (r.ref_games && r.ref_low_sample) parts.push(`${tier.value} : ${r.ref_games} partie${r.ref_games > 1 ? 's' : ''}`)
  return parts.length ? `Peu de parties (${parts.join(', ')}) : écart peu fiable` : null
}
function diffClass(stat: BenchmarkStat, digits: number): string {
  if (stat.diff === null || Math.round(stat.diff * 10 ** digits) === 0) return 'text-muted'
  return stat.diff > 0 ? 'text-win' : 'text-loss'
}
</script>

<template>
  <section class="card overflow-x-auto px-5 pb-3 pt-2">
    <h2 class="card-title mb-0 mt-3">Moi vs {{ tier }} par champion</h2>
    <p class="m-0 mb-2 mt-1 text-xs text-muted">
      Parties {{ role }} en classée solo/duo, à 10 et 15 min · écart = moi − moyenne des {{ tier }} sur le même champion ·
      <span class="text-loss" aria-hidden="true">⚠</span> sous {{ data.min_games }} parties pour toi
      ou {{ data.ref_min_games }} pour les {{ tier }}
    </p>

    <p v-if="!data.ref_players" class="m-0 my-2 rounded-lg border border-dashed border-line p-4 text-[13px] text-muted">
      Aucun joueur {{ tier }} {{ role }} importé. Lance <code class="text-text">{{ command }}</code> (40 minutes environ).
    </p>
    <p v-else-if="!data.champions.length" class="text-[13px] text-muted">Aucune partie {{ role }} en classée solo/duo.</p>

    <table v-else class="w-full border-collapse text-left text-[13px] tabular-nums">
      <thead>
        <tr class="text-xs text-muted">
          <th scope="col" rowspan="2" class="pb-1 align-bottom font-medium">Champion</th>
          <th v-for="m in minutes" :key="m" scope="colgroup" colspan="3" class="pb-1 pl-4 text-right font-semibold text-text">
            À {{ m }} min
          </th>
        </tr>
        <tr class="text-xs text-muted">
          <template v-for="m in minutes" :key="m">
            <th v-for="s in stats" :key="s.key" scope="col" class="pb-2 pl-4 text-right font-medium">{{ s.label }}</th>
          </template>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in data.champions" :key="r.champion" class="border-t border-line">
          <th scope="row" class="py-3 pr-2 font-semibold" :class="r.my_low_sample ? 'text-muted' : 'text-text'">
            {{ champion(r.champion) }}
            <span v-if="warning(r)" class="ml-1 cursor-help text-loss" :title="warning(r)!" role="img" :aria-label="warning(r)!">⚠</span>
            <div class="text-xs font-normal text-muted">
              {{ r.my_games }} / {{ r.ref_games }} parties
              <template v-if="!r.ref_games"> · aucune partie {{ tier }} sur ce champion</template>
            </div>
          </th>
          <template v-for="m in r.minutes" :key="m.minute">
            <td v-for="s in stats" :key="s.key" class="py-3 pl-4 text-right" :class="r.my_low_sample && 'opacity-70'">
              <div class="font-semibold" :class="diffClass(m[s.key], s.digits)">
                {{ m[s.key].diff === null ? '—' : signed(m[s.key].diff, s.digits) }}
              </div>
              <div class="whitespace-nowrap text-xs text-muted">
                {{ num(m[s.key].me, s.digits) }} vs {{ m[s.key].ref === null ? '—' : num(m[s.key].ref, s.digits) }}
              </div>
            </td>
          </template>
        </tr>
      </tbody>
    </table>
  </section>
</template>
