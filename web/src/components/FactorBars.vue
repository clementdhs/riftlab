<script setup lang="ts">
import { computed } from 'vue'
import type { MlFactor } from '@/api'
import { percent } from '@/format'

const props = defineProps<{ factors: MlFactor[]; limit?: number }>()

const rows = computed(() => {
  const shown = props.limit ? props.factors.slice(0, props.limit) : props.factors
  const max = Math.max(...props.factors.map((f) => f.importance), 1e-9)
  return shown.map((f) => ({ ...f, width: `${(f.importance / max) * 100}%` }))
})
</script>

<template>
  <ul class="m-0 flex list-none flex-col gap-3 p-0">
    <li
      v-for="f in rows"
      :key="f.feature"
      class="grid grid-cols-[minmax(0,190px)_1fr_44px] items-center gap-3.5 text-[13px]"
    >
      <span class="min-w-0">
        {{ f.label }}
        <span
          v-if="f.unexpected"
          class="ml-1 cursor-help text-xs text-muted underline decoration-dotted"
          title="Sens contraire à l'intuition : avec peu de parties, c'est sans doute du hasard."
          >sens inattendu</span
        >
      </span>
      <div class="h-2.5 rounded-full bg-line">
        <div
          class="h-2.5 rounded-full"
          :class="f.direction === 'win' ? 'bg-win' : 'bg-loss'"
          :style="{ width: f.width }"
          :aria-label="`${f.direction === 'win' ? 'fait gagner' : 'fait perdre'} quand ça augmente`"
        />
      </div>
      <span class="text-right text-muted">{{ percent(f.importance) }}</span>
    </li>
  </ul>
</template>
