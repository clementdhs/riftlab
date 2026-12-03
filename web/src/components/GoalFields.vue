<script setup lang="ts">
import type { GoalIn, Goals } from '@/api'

defineProps<{ stats: Goals['stats']; roles: { value: string; label: string }[] }>()
const form = defineModel<GoalIn>({ required: true })

function onStatChange(stats: Goals['stats']) {
  const stat = stats.find((s) => s.key === form.value.stat)
  if (stat) form.value.direction = stat.direction
}
</script>

<template>
  <div class="grid grid-cols-[repeat(auto-fit,minmax(150px,1fr))] gap-3">
    <label class="flex flex-col gap-1.5 text-[13px] text-muted">
      Statistique
      <select v-model="form.stat" class="field" @change="onStatChange(stats)">
        <option v-for="s in stats" :key="s.key" :value="s.key">{{ s.label }}</option>
      </select>
    </label>
    <label class="flex flex-col gap-1.5 text-[13px] text-muted">
      Sens
      <select v-model="form.direction" class="field">
        <option value="at_least">Au moins</option>
        <option value="at_most">Au plus</option>
      </select>
    </label>
    <label class="flex flex-col gap-1.5 text-[13px] text-muted">
      Cible
      <input v-model.number="form.target" type="number" step="any" class="field" required />
    </label>
    <label class="flex flex-col gap-1.5 text-[13px] text-muted">
      Rôle
      <select v-model="form.role" class="field">
        <option :value="null">Filtre du tableau de bord</option>
        <option v-for="r in roles" :key="r.value" :value="r.value">{{ r.label }}</option>
      </select>
    </label>
  </div>
</template>
