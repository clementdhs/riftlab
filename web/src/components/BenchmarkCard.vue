<script setup lang="ts">
import { computed } from 'vue'
import type { Benchmark, BenchmarkStat } from '@/api'
import { num, signed } from '@/format'

const props = defineProps<{ benchmark: Benchmark }>()

const TIER_LABELS: Record<string, string> = { PLATINUM: 'Platine' }
const ROLE_LABELS: Record<string, string> = {
  TOP: 'top', JUNGLE: 'jungle', MIDDLE: 'mid', BOTTOM: 'ADC', UTILITY: 'support',
}

const rows: { key: 'cs' | 'gold' | 'level'; label: string; digits: number }[] = [
  { key: 'cs', label: 'CS', digits: 1 },
  { key: 'gold', label: 'Or', digits: 0 },
  { key: 'level', label: 'Niveau', digits: 1 },
]

const tier = computed(() => TIER_LABELS[props.benchmark.tier] ?? props.benchmark.tier)
const role = computed(() => ROLE_LABELS[props.benchmark.role] ?? props.benchmark.role)
const command = computed(() =>
  props.benchmark.role === 'BOTTOM' ? 'python -m riftlab.compare' : `python -m riftlab.compare --role ${props.benchmark.role}`,
)
const myGames = computed(() => Math.max(0, ...props.benchmark.minutes.map((m) => m.my_games)))
const refGames = computed(() => Math.max(0, ...props.benchmark.minutes.map((m) => m.ref_games)))

function diffClass(stat: BenchmarkStat, digits: number): string {
  if (stat.diff === null || Math.round(stat.diff * 10 ** digits) === 0) return 'text-muted'
  return stat.diff > 0 ? 'text-win' : 'text-loss'
}
</script>

<template>
  <div class="card flex flex-col gap-3.5 p-5">
    <div>
      <h2 class="card-title">Moi vs moyenne {{ tier }} {{ role }}</h2>
      <p class="m-0 mt-1 text-xs text-muted">
        Parties {{ role }} en classée solo/duo · toi : {{ myGames }} partie(s) ·
        {{ tier }} : {{ benchmark.ref_players }} joueurs, {{ refGames }} parties
      </p>
    </div>

    <p v-if="!benchmark.ref_players" class="m-0 rounded-lg border border-dashed border-line p-4 text-[13px] text-muted">
      Aucun joueur {{ tier }} {{ role }} importé. Lance
      <code class="text-text">{{ command }}</code> (40 minutes environ).
    </p>
    <p v-else-if="!myGames" class="m-0 text-[13px] text-muted">Aucune partie {{ role }} pour ce filtre.</p>

    <div v-else class="flex flex-wrap gap-x-6 gap-y-4">
      <table
        v-for="m in benchmark.minutes"
        :key="m.minute"
        class="min-w-[230px] flex-1 border-collapse text-[13px] tabular-nums"
      >
        <caption class="pb-1 text-left text-xs font-semibold text-text">À {{ m.minute }} min</caption>
        <thead>
          <tr class="text-xs text-muted">
            <th scope="col" class="pb-1.5 text-left font-medium"><span class="sr-only">Stat</span></th>
            <th scope="col" class="pb-1.5 pl-3 text-right font-medium">Moi</th>
            <th scope="col" class="pb-1.5 pl-3 text-right font-medium">{{ tier }}</th>
            <th scope="col" class="pb-1.5 pl-3 text-right font-medium">Écart</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in rows" :key="r.key" class="border-t border-line">
            <th scope="row" class="py-2 text-left font-medium">{{ r.label }}</th>
            <td class="py-2 pl-3 text-right">{{ num(m[r.key].me, r.digits) }}</td>
            <td class="py-2 pl-3 text-right text-muted">{{ num(m[r.key].ref, r.digits) }}</td>
            <td class="py-2 pl-3 text-right font-semibold" :class="diffClass(m[r.key], r.digits)">
              {{ signed(m[r.key].diff, r.digits) }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
