<script setup lang="ts">
import { computed } from 'vue'
import VChart from 'vue-echarts'
import type { Dashboard } from '@/api'
import { axisLabel, colors, tooltip } from '@/charts'
import { num } from '@/format'

const props = defineProps<{ points: Dashboard['cs_curve']; target: number }>()

const option = computed(() => ({
  grid: { left: 36, right: 12, top: 12, bottom: 24 },
  tooltip: {
    ...tooltip,
    trigger: 'axis',
    valueFormatter: (v: number) => `${num(v, 1)} CS/min`,
  },
  xAxis: {
    type: 'category',
    data: props.points.map((_, i) => String(i + 1)),
    axisLabel: { ...axisLabel, show: false },
    axisLine: { lineStyle: { color: colors.line } },
    axisTick: { show: false },
  },
  yAxis: {
    type: 'value',
    min: (v: { min: number }) => Math.floor(Math.min(v.min, props.target) - 0.5),
    max: (v: { max: number }) => Math.ceil(Math.max(v.max, props.target) + 0.5),
    splitLine: { show: false },
    axisLabel: { ...axisLabel, formatter: (v: number) => num(v) },
  },
  series: [
    {
      type: 'line',
      data: props.points.map((p) => p.cs_per_min),
      smooth: false,
      symbol: 'circle',
      symbolSize: 5,
      lineStyle: { color: colors.accent, width: 2.5 },
      itemStyle: { color: colors.accent },
      markLine: {
        silent: true,
        symbol: 'none',
        label: { show: false },
        lineStyle: { color: colors.muted, type: [4, 6] },
        data: [{ yAxis: props.target }],
      },
    },
  ],
}))
</script>

<template>
  <!-- vue-echarts' own CSS sets height: 100%, so the height lives on a wrapper. -->
  <div
    class="mt-4 h-[170px] w-full"
    role="img"
    :aria-label="`Courbe du CS par minute sur ${points.length} parties, objectif ${num(target, 1)}`"
  >
    <VChart :option="option" autoresize />
  </div>
</template>
