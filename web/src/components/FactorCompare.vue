<script setup lang="ts">
import { computed } from 'vue'
import type { MlFactor } from '@/api'
import { percent } from '@/format'

// Two (or more) series of factors side by side, one row per variable, in the order of
// `orderBy` (the series with the most games: its ranking is the most reliable).
export interface FactorSeries {
  key: string
  title: string
  detail: string // e.g. "327 parties · précision 70 % · naïf 47 %"
  good: boolean // does the model beat the naive one?
  factors: MlFactor[]
}

const props = defineProps<{ series: FactorSeries[]; orderBy: string }>()

const rows = computed(() => {
  const order = props.series.find((s) => s.key === props.orderBy) ?? props.series[0]!
  return order.factors.map((ref) => ({
    feature: ref.feature,
    label: ref.label,
    cells: props.series.map((s) => {
      const max = Math.max(...s.factors.map((f) => f.importance), 1e-9)
      const f = s.factors.find((x) => x.feature === ref.feature)
      return f ? { ...f, width: `${(f.importance / max) * 100}%` } : null
    }),
  }))
})

const UNEXPECTED =
  "Sens contraire à l'intuition : soit du hasard (peu de parties), soit une variable liée à une autre plus " +
  "forte (tes morts sont déjà comptées dans l'écart de kills, par exemple)."
</script>

<template>
  <div class="overflow-x-auto">
    <table class="w-full min-w-[520px] border-collapse text-[13px]">
      <thead>
        <tr class="align-bottom">
          <th class="w-[34%] pb-3 text-left text-xs font-normal text-muted">Variable (avant 15 min)</th>
          <th v-for="s in series" :key="s.key" class="pb-3 pl-4 text-left font-normal">
            <div class="font-semibold text-text">{{ s.title }}</div>
            <div class="text-xs" :class="s.good ? 'text-muted' : 'text-loss'">{{ s.detail }}</div>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="r in rows" :key="r.feature" class="border-t border-line/60">
          <th scope="row" class="py-2 pr-2 text-left font-normal">{{ r.label }}</th>
          <td v-for="(c, i) in r.cells" :key="series[i]!.key" class="py-2 pl-4">
            <div v-if="c" class="grid grid-cols-[1fr_40px] items-center gap-2.5">
              <div class="h-2.5 rounded-full bg-line">
                <div
                  class="h-2.5 rounded-full"
                  :class="c.direction === 'win' ? 'bg-win' : 'bg-loss'"
                  :style="{ width: c.width }"
                  :aria-label="`${c.direction === 'win' ? 'fait gagner' : 'fait perdre'} quand ça augmente`"
                />
              </div>
              <span class="text-right text-muted">{{ percent(c.importance) }}</span>
            </div>
            <span
              v-if="c?.unexpected"
              class="cursor-help text-[11px] text-muted underline decoration-dotted"
              :title="UNEXPECTED"
              >sens inattendu</span
            >
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
