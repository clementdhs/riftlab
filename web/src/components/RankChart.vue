<script setup lang="ts">
import { computed } from 'vue'
import VChart from 'vue-echarts'
import type { RankPoint } from '@/api'
import { axisLabel, colors, tooltip } from '@/charts'
import { rank, rankStep } from '@/format'

const props = defineProps<{ points: RankPoint[] }>()

function when(iso: string): string {
  return new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

const option = computed(() => {
  const scores = props.points.map((p) => p.score)
  // Whole divisions around the points, so the axis labels fall on division boundaries.
  const low = Math.max(0, Math.floor(Math.min(...scores) / 100) * 100 - 100)
  const high = Math.ceil(Math.max(...scores) / 100) * 100 + 100
  return {
    grid: { left: 84, right: 12, top: 12, bottom: 24 },
    tooltip: {
      ...tooltip,
      trigger: 'axis',
      formatter: (items: { dataIndex: number }[]) => {
        const p = props.points[items[0]?.dataIndex ?? -1]
        if (!p) return ''
        return `${when(p.recorded_at)}<br/><b>${rank(p.tier, p.division, p.lp)}</b>`
      },
    },
    xAxis: {
      type: 'category',
      data: props.points.map((p) => when(p.recorded_at)),
      axisLabel: { ...axisLabel, show: false },
      axisLine: { lineStyle: { color: colors.line } },
      axisTick: { show: false },
    },
    yAxis: {
      type: 'value',
      min: low,
      max: high,
      interval: 100,
      splitLine: { lineStyle: { color: colors.line, type: [4, 6] } },
      axisLabel: { ...axisLabel, formatter: (v: number) => rankStep(v) },
    },
    series: [
      {
        name: 'LP',
        type: 'line',
        data: scores,
        symbolSize: 6,
        itemStyle: { color: colors.accent },
        lineStyle: { color: colors.accent, width: 2.5 },
      },
    ],
  }
})
</script>

<template>
  <!-- vue-echarts' own CSS sets height: 100%, so the height lives on a wrapper. -->
  <div class="h-[200px] w-full" role="img" :aria-label="`Rang et LP sur ${points.length} synchros`">
    <VChart :option="option" autoresize />
  </div>
</template>
