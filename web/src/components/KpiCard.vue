<script setup lang="ts">
defineProps<{ label: string; value: string; note?: string }>()
</script>

<template>
  <div class="card flex flex-col gap-1.5 px-5 py-[18px]">
    <div class="text-[13px] text-muted">{{ label }}</div>
    <div class="font-display text-[30px] font-bold">{{ value }}</div>
    <div v-if="note" class="text-xs text-muted">{{ note }}</div>
  </div>
</template>
