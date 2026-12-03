<script setup lang="ts">
import { computed } from 'vue'
import { useSync } from '@/useSync'

const { status, running, start } = useSync()

const label = computed(() => {
  const s = status.data.value
  if (running.value && s) {
    const prefix = s.auto ? 'Synchro auto' : 'Import'
    return s.total ? `${prefix} : ${s.done} / ${s.total}` : `${prefix} : recherche des parties…`
  }
  return 'Actualiser mes parties'
})
const message = computed(() => {
  const s = status.data.value
  if (start.error.value) return start.error.value.message
  if (s && !running.value && ['done', 'error', 'skipped'].includes(s.status)) return s.message
  return null
})
</script>

<template>
  <div class="flex items-center gap-3">
    <span
      v-if="message"
      class="max-w-80 text-right text-xs"
      :class="['error', 'skipped'].includes(status.data.value?.status ?? '') ? 'text-loss' : 'text-muted'"
      role="status"
    >
      {{ message }}
    </span>
    <button type="button" class="btn-primary" :disabled="running || start.isPending.value" @click="start.mutate()">
      {{ label }}
    </button>
  </div>
</template>
