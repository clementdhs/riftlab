<script setup lang="ts">
/** "Toutes les files · Classée solo/duo · Classée flex": shown only when my games span several queues. */
defineProps<{ queues: { value: number; label: string; games: number }[] }>()
const queue = defineModel<number | null>({ required: true })
</script>

<template>
  <div v-if="queues.length > 1" class="flex flex-wrap gap-2" role="group" aria-label="File">
    <button
      v-for="q in [{ value: null, label: 'Toutes les files' }, ...queues]"
      :key="q.label"
      type="button"
      class="h-11 cursor-pointer rounded-lg border bg-transparent px-3.5 text-[13px] font-medium"
      :class="queue === q.value ? 'border-accent text-text' : 'border-line text-muted'"
      :aria-pressed="queue === q.value"
      @click="queue = q.value"
    >
      {{ q.label }}
    </button>
  </div>
</template>
