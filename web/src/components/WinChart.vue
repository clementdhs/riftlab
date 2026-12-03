<script setup lang="ts">
import { computed } from 'vue'
import VChart from 'vue-echarts'
import type { MatchDetail, WinPoint } from '@/api'
import { axisLabel, colors, tooltip } from '@/charts'
import { num, percent, signed } from '@/format'

const props = defineProps<{ curve: WinPoint[]; deaths: MatchDetail['my_deaths'] }>()

/** Win probability at a fractional minute, read on the per-minute curve. */
function pAt(minute: number): number {
  const before = props.curve[Math.floor(minute)]
  const after = props.curve[Math.ceil(minute)] ?? before
  if (!before || !after) return 0.5
  return before.p + (after.p - before.p) * (minute - Math.floor(minute))
}

/** Change of the curve over the death's minute (7:23 → from 7:00 to 8:00), as on the Analyses screen. */
function deathCost(minute: number): string {
  const after = props.curve.find((p) => p.minute === Math.ceil(minute))
  const before = props.curve.find((p) => p.minute === Math.ceil(minute) - 1)
  return after && before ? ` · ${signed((after.p - before.p) * 100)} pts sur la minute` : ''
}

const option = computed(() => ({
  grid: { left: 52, right: 16, top: 12, bottom: 28 },
  tooltip: {
    ...tooltip,
    trigger: 'item',
    formatter: (p: { seriesIndex: number; value: [number, number] }) =>
      p.seriesIndex === 1
        ? `Mort à ${Math.floor(p.value[0])}:${String(Math.round((p.value[0] % 1) * 60)).padStart(2, '0')} · ${percent(p.value[1])}${deathCost(p.value[0])}`
        : `${p.value[0]} min : ${percent(p.value[1])} de chances de gagner`,
  },
  xAxis: {
    type: 'value',
    min: 0,
    max: props.curve.length ? props.curve[props.curve.length - 1]!.minute : 1,
    interval: 5,
    axisLabel: { ...axisLabel, formatter: (v: number) => `${v} min` },
    axisLine: { lineStyle: { color: colors.line } },
    splitLine: { show: false },
  },
  yAxis: {
    type: 'value',
    min: 0,
    max: 1,
    interval: 0.25,
    splitLine: { lineStyle: { color: colors.line, type: [4, 6] } },
    axisLabel: { ...axisLabel, formatter: (v: number) => percent(v) },
  },
  series: [
    {
      type: 'line',
      data: props.curve.map((p) => [p.minute, p.p]),
      showSymbol: false,
      lineStyle: { color: colors.win, width: 2.5 },
      itemStyle: { color: colors.win },
      markLine: {
        silent: true,
        symbol: 'none',
        label: { show: false },
        lineStyle: { color: colors.muted, type: [4, 4], width: 1 },
        data: [{ yAxis: 0.5 }],
      },
    },
    {
      type: 'scatter',
      data: props.deaths.map((d) => [d.minute, pAt(d.minute)]),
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
    :aria-label="`Probabilité de victoire de ton équipe au fil de la partie, de ${percent(curve[0]?.p)} à ${percent(curve[curve.length - 1]?.p)}, ${num(deaths.length)} morts marquées`"
  >
    <VChart :option="option" autoresize />
  </div>
</template>
