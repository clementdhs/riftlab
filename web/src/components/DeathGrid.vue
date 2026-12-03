<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ grid: number[][] }>()

const cells = computed(() => {
  const max = Math.max(1, ...props.grid.flat())
  return props.grid.flatMap((row, r) =>
    row.map((count, c) => ({ key: `${r}-${c}`, count, opacity: 0.06 + 0.89 * (count / max) })),
  )
})
</script>

<template>
  <div
    class="grid aspect-square grid-cols-8 gap-[3px]"
    role="img"
    aria-label="Grille de densité des morts avant 15 minutes : la base bleue est en bas à gauche, la base rouge en haut à droite"
  >
    <div
      v-for="cell in cells"
      :key="cell.key"
      class="rounded-[3px] bg-accent"
      :style="{ opacity: cell.opacity }"
      :title="`${cell.count} mort(s)`"
    />
  </div>
</template>
