<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'
import VChart from 'vue-echarts'
import { api, type Period, type WardStat } from '@/api'
import { axisLabel, colors, tooltip } from '@/charts'
import { num, signed } from '@/format'

const props = defineProps<{ period: Period; role: string | null }>()

const TIER_LABELS: Record<string, string> = { PLATINUM: 'Platine' }
const ROLE_LABELS: Record<string, string> = {
  TOP: 'top', JUNGLE: 'jungle', MIDDLE: 'mid', BOTTOM: 'ADC', UTILITY: 'support',
}
const TYPE_LABELS: Record<string, string> = {
  YELLOW_TRINKET: 'Trinket jaune',
  SIGHT_WARD: 'Ward normale',
  CONTROL_WARD: 'Ward de contrôle',
  BLUE_TRINKET: 'Lentille (bleue)',
}

const query = useQuery({
  queryKey: computed(() => ['wards', props.period, props.role]),
  queryFn: () => api.wards(props.period, props.role),
})
const data = computed(() => query.data.value)

const tier = computed(() => (data.value ? TIER_LABELS[data.value.tier] ?? data.value.tier : ''))
const role = computed(() => (data.value ? ROLE_LABELS[data.value.role] ?? data.value.role : ''))
const command = computed(() =>
  data.value?.role === 'BOTTOM' ? 'python -m riftlab.compare' : `python -m riftlab.compare --role ${data.value?.role}`,
)

const rows = computed(() => {
  const d = data.value
  if (!d) return []
  return [
    { label: 'Wards posées', stat: d.placed, strong: true },
    ...d.by_type.map((t) => ({ label: `dont ${TYPE_LABELS[t.type] ?? t.type}`, stat: t, strong: false })),
    { label: 'Wards détruites', stat: d.killed, strong: true },
  ]
})

function diffClass(stat: WardStat): string {
  if (stat.diff === null || Math.round(stat.diff * 10) === 0) return 'text-muted'
  return stat.diff > 0 ? 'text-win' : 'text-loss'
}

const option = computed(() => {
  const pace = data.value?.pace ?? []
  const series = (name: string, key: 'me' | 'ref', color: string, dashed: boolean) => ({
    name,
    type: 'line',
    data: [[0, 0], ...pace.map((p) => [p.minute, p[key]])],
    showSymbol: false,
    lineStyle: { color, width: 2.5, type: dashed ? [6, 4] : 'solid' },
    itemStyle: { color },
  })
  return {
    grid: { left: 32, right: 12, top: 12, bottom: 28 },
    tooltip: {
      ...tooltip,
      trigger: 'axis',
      valueFormatter: (v: number) => num(v, 1),
      formatter: (ps: { seriesName: string; value: [number, number]; color: string }[]) =>
        `${ps[0]?.value[0]} min<br>` +
        ps.map((p) => `<span style="color:${p.color}">●</span> ${p.seriesName} : ${num(p.value[1], 1)}`).join('<br>'),
    },
    xAxis: {
      type: 'value',
      min: 0,
      max: 15,
      interval: 5,
      axisLabel: { ...axisLabel, formatter: (v: number) => `${v} min` },
      axisLine: { lineStyle: { color: colors.line } },
      splitLine: { show: false },
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      splitLine: { lineStyle: { color: colors.line, type: [4, 6] } },
      axisLabel: { ...axisLabel, formatter: (v: number) => num(v) },
    },
    series: [series('Moi', 'me', colors.accent, false), series(tier.value, 'ref', colors.muted, true)],
  }
})
</script>

<template>
  <div class="card flex flex-col gap-3.5 p-5">
    <div>
      <h2 class="card-title">Mes wards vs {{ tier || 'Platine' }} {{ role }}</h2>
      <p v-if="data" class="m-0 mt-1 text-xs text-muted">
        Avant 15 min, moyenne par partie · classée solo/duo · toi : {{ data.my_games }} partie(s) ·
        {{ tier }} : {{ data.ref_players }} joueurs, {{ data.ref_games }} parties
      </p>
    </div>

    <p v-if="query.error.value" class="m-0 text-[13px] text-loss" role="alert">{{ query.error.value.message }}</p>
    <p v-else-if="!data" class="m-0 text-[13px] text-muted">Chargement…</p>
    <p v-else-if="!data.ref_players" class="m-0 rounded-lg border border-dashed border-line p-4 text-[13px] text-muted">
      Aucun joueur {{ tier }} {{ role }} importé. Lance
      <code class="text-text">{{ command }}</code> (40 minutes environ).
    </p>
    <p v-else-if="!data.my_games" class="m-0 text-[13px] text-muted">Aucune partie {{ role }} pour ce filtre.</p>

    <template v-else>
      <p
        v-if="data.low_sample"
        class="m-0 rounded-lg border border-loss/40 px-3 py-2 text-[13px] text-loss"
        role="status"
      >
        ⚠ Moins de {{ data.min_games }} parties {{ role }} : ta moyenne est peu fiable.
      </p>

      <div class="flex flex-wrap gap-x-6 gap-y-4">
        <table class="min-w-[260px] flex-1 border-collapse text-[13px] tabular-nums">
          <caption class="sr-only">Wards avant 15 minutes, moi contre {{ tier }}</caption>
          <thead>
            <tr class="text-xs text-muted">
              <th scope="col" class="pb-1.5 text-left font-medium"><span class="sr-only">Mesure</span></th>
              <th scope="col" class="pb-1.5 pl-3 text-right font-medium">Moi</th>
              <th scope="col" class="pb-1.5 pl-3 text-right font-medium">{{ tier }}</th>
              <th scope="col" class="pb-1.5 pl-3 text-right font-medium">Écart</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rows" :key="r.label" class="border-t border-line">
              <th
                scope="row"
                class="py-2 text-left"
                :class="r.strong ? 'font-medium' : 'pl-3 font-normal text-muted'"
              >
                {{ r.label }}
              </th>
              <td class="py-2 pl-3 text-right">{{ num(r.stat.me, 1) }}</td>
              <td class="py-2 pl-3 text-right text-muted">{{ num(r.stat.ref, 1) }}</td>
              <td class="py-2 pl-3 text-right font-semibold" :class="diffClass(r.stat)">
                {{ signed(r.stat.diff, 1) }}
              </td>
            </tr>
          </tbody>
        </table>

        <figure class="m-0 min-w-[240px] flex-1">
          <figcaption class="pb-1 text-xs font-semibold text-text">
            Rythme de pose (cumul)
            <span class="ml-2 font-normal text-muted">
              <span class="text-accent">—</span> moi · <span>- -</span> {{ tier }}
            </span>
          </figcaption>
          <div
            class="h-[180px] w-full"
            role="img"
            :aria-label="`Wards posées cumulées minute par minute jusqu'à 15 min : moi ${num(data.placed.me, 1)}, ${tier} ${num(data.placed.ref, 1)}`"
          >
            <VChart :option="option" autoresize />
          </div>
        </figure>
      </div>

      <p class="m-0 text-xs text-muted">
        Riot ne donne pas la position des wards : seuls leur nombre, leur rythme et leur type sont comparés.
        Les champignons de Teemo et les wards de type inconnu ne sont pas comptés.
      </p>
    </template>
  </div>
</template>
