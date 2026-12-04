<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed, ref } from 'vue'
import { api } from '@/api'
import { num, percent, rank, signed } from '@/format'
import RankChart from './RankChart.vue'

const query = useQuery({ queryKey: ['rank'], queryFn: api.rank })

const chosen = ref<number | null>(null)
const queues = computed(() => query.data.value?.queues ?? [])
const shown = computed(() => queues.value.find((q) => q.queue_id === chosen.value) ?? queues.value[0])
const winrate = computed(() => {
  const p = shown.value?.current
  return p && p.wins !== null && p.losses !== null && p.wins + p.losses > 0 ? p.wins / (p.wins + p.losses) : null
})
</script>

<template>
  <section class="card flex flex-col gap-3.5 p-5">
    <div class="flex flex-wrap items-start justify-between gap-2">
      <div>
        <h2 class="card-title">Rang et LP</h2>
        <p class="m-0 mt-1 text-xs text-muted">Un point par synchro</p>
      </div>
      <div v-if="queues.length > 1" class="flex gap-1" role="group" aria-label="File">
        <button
          v-for="q in queues"
          :key="q.queue_id"
          type="button"
          class="rounded-md border border-line px-2.5 py-1 text-xs"
          :class="q.queue_id === shown?.queue_id ? 'bg-line text-text' : 'text-muted'"
          :aria-pressed="q.queue_id === shown?.queue_id"
          @click="chosen = q.queue_id"
        >
          {{ q.label }}
        </button>
      </div>
    </div>

    <p v-if="query.error.value" class="m-0 text-loss" role="alert">{{ query.error.value.message }}</p>

    <template v-else-if="shown">
      <div class="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <p class="m-0 font-display text-xl font-bold" data-test="current">
          {{ rank(shown.current.tier, shown.current.division, shown.current.lp) }}
        </p>
        <p v-if="shown.points.length > 1" class="m-0 text-[13px]" :class="shown.change >= 0 ? 'text-win' : 'text-loss'" data-test="change">
          {{ signed(shown.change) }} LP sur {{ num(shown.points.length) }} synchros
        </p>
        <p v-if="winrate !== null" class="m-0 text-[13px] text-muted">
          {{ shown.current.wins }} V · {{ shown.current.losses }} D · {{ percent(winrate) }}
        </p>
      </div>
      <RankChart v-if="shown.points.length > 1" :points="shown.points" />
      <p v-else class="m-0 rounded-lg border border-dashed border-line p-3 text-[13px] text-muted">
        La courbe apparaîtra après la prochaine synchro.
      </p>
    </template>

    <p v-else-if="query.isSuccess.value" class="m-0 rounded-lg border border-dashed border-line p-3 text-[13px] text-muted">
      Pas encore de rang enregistré : il est relevé à chaque synchro, dès que tu es classé.
    </p>
  </section>
</template>
