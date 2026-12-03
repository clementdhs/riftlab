<script setup lang="ts">
import { computed } from 'vue'
import { useSync } from '@/useSync'

const { status, running, start } = useSync()

const label = computed(() => {
  const s = status.data.value
  if (running.value && s) return s.total ? `Import : ${s.done} / ${s.total}` : 'Recherche des parties…'
  return 'Actualiser mes parties'
})
const message = computed(() => {
  const s = status.data.value
  if (start.error.value) return start.error.value.message
  if (s && !running.value && (s.status === 'done' || s.status === 'error')) return s.message
  return null
})
</script>

<template>
  <div class="flex items-center gap-3">
    <span
      v-if="message"
      class="max-w-80 text-right text-xs"
      :class="status.data.value?.status === 'error' ? 'text-loss' : 'text-muted'"
      role="status"
    >
      {{ message }}
    </span>
    <button type="button" class="btn-primary" :disabled="running || start.isPending.value" @click="start.mutate()">
      {{ label }}
    </button>
  </div>
</template>
