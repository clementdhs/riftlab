<script setup lang="ts">
import { computed } from 'vue'
import VChart from 'vue-echarts'
import type { Goal } from '@/api'
import { axisLabel, colors, tooltip } from '@/charts'
import { champion, num } from '@/format'

const props = defineProps<{ goal: Goal; window: number }>()

const option = computed(() => {
  const { points, target, digits } = props.goal
  const pad = Math.max(...points.map((p) => Math.abs(p.value)), Math.abs(target), 1) * 0.1
  return {
    grid: { left: 44, right: 12, top: 12, bottom: 24 },
    tooltip: {
      ...tooltip,
      trigger: 'axis',
      formatter: (items: { dataIndex: number }[]) => {
        const p = points[items[0]?.dataIndex ?? -1]
        if (!p) return ''
        return `${champion(p.champion)}<br/>Partie : <b>${num(p.value, digits)}</b><br/>Moyenne sur ${props.window} : ${num(p.rolling, digits)}`
      },
    },
    xAxis: {
      type: 'category',
      data: points.map((_, i) => String(i + 1)),
      axisLabel: { ...axisLabel, show: false },
      axisLine: { lineStyle: { color: colors.line } },
      axisTick: { show: false },
    },
    yAxis: {
      type: 'value',
      // Counts like deaths never go below 0: no negative axis for them.
      min: (v: { min: number }) => {
        const low = Math.floor(Math.min(v.min, target) - pad)
        return v.min >= 0 && target >= 0 ? Math.max(0, low) : low
      },
      max: (v: { max: number }) => Math.ceil(Math.max(v.max, target) + pad),
      splitLine: { show: false },
      axisLabel: { ...axisLabel, formatter: (v: number) => num(v) },
    },
    series: [
      {
        name: 'Partie',
        type: 'scatter',
        data: points.map((p) => ({
          value: p.value,
          itemStyle: { color: p.reached ? colors.win : colors.loss },
        })),
        symbolSize: 7,
      },
      {
        name: 'Moyenne glissante',
        type: 'line',
        data: points.map((p) => p.rolling),
        symbol: 'none',
        lineStyle: { color: colors.accent, width: 2.5 },
        markLine: {
          silent: true,
          symbol: 'none',
          label: { show: false },
          lineStyle: { color: colors.muted, type: [4, 6] },
          data: [{ yAxis: target }],
        },
      },
    ],
  }
})
</script>

<template>
  <!-- vue-echarts' own CSS sets height: 100%, so the height lives on a wrapper. -->
  <div
    class="mt-4 h-[170px] w-full"
    role="img"
    :aria-label="`${goal.label} sur ${goal.points.length} parties, moyenne glissante sur ${window} parties, cible ${num(goal.target, goal.digits)}`"
  >
    <VChart :option="option" autoresize />
  </div>
</template>
