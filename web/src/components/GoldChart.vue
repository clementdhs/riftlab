<script setup lang="ts">
import { computed } from 'vue'
import VChart from 'vue-echarts'
import type { MatchDetail } from '@/api'
import { axisLabel, colors, tooltip } from '@/charts'
import { num, signed } from '@/format'

const props = defineProps<{ curve: MatchDetail['gold_curve']; deaths: MatchDetail['my_deaths'] }>()

/** Team gold difference at a fractional minute, read on the per-minute curve. */
function diffAt(minute: number): number {
  const before = props.curve[Math.floor(minute)]
  const after = props.curve[Math.ceil(minute)] ?? before
  if (!before || !after) return 0
  return before.diff + (after.diff - before.diff) * (minute - Math.floor(minute))
}

const option = computed(() => ({
  grid: { left: 52, right: 16, top: 12, bottom: 28 },
  tooltip: {
    ...tooltip,
    trigger: 'item',
    formatter: (p: { seriesIndex: number; value: [number, number] }) =>
      p.seriesIndex === 1
        ? `Mort à ${Math.floor(p.value[0])}:${String(Math.round((p.value[0] % 1) * 60)).padStart(2, '0')}`
        : `${p.value[0]} min : ${signed(p.value[1])} or`,
  },
  xAxis: {
    type: 'value',
    min: 0,
    max: props.curve.length ? props.curve.length - 1 : 1,
    interval: 5,
    axisLabel: { ...axisLabel, formatter: (v: number) => `${v} min` },
    axisLine: { lineStyle: { color: colors.line } },
    splitLine: { show: false },
  },
  yAxis: {
    type: 'value',
    splitLine: { lineStyle: { color: colors.line, type: [4, 6] } },
    axisLabel: { ...axisLabel, formatter: (v: number) => (v === 0 ? '0' : `${signed(v / 1000)} k`) },
  },
  series: [
    {
      type: 'line',
      data: props.curve.map((p) => [p.minute, p.diff]),
      showSymbol: false,
      lineStyle: { color: colors.accent, width: 2.5 },
      itemStyle: { color: colors.accent },
      areaStyle: { color: colors.accent, opacity: 0.06 },
    },
    {
      type: 'scatter',
      data: props.deaths.map((d) => [d.minute, Math.round(diffAt(d.minute))]),
      symbolSize: 10,
      itemStyle: { color: colors.loss },
      z: 3,
    },
  ],
}))
</script>

<template>
  <div
    class="mt-4 h-[200px] w-full"
    role="img"
    :aria-label="`Écart d'or entre les équipes au fil de la partie, ${num(deaths.length)} morts marquées`"
  >
    <VChart :option="option" autoresize />
  </div>
</template>
