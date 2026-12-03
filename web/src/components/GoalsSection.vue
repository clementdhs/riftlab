<script setup lang="ts">
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { computed, ref } from 'vue'
import { api, type Goal, type GoalIn } from '@/api'
import GoalChart from '@/components/GoalChart.vue'
import GoalFields from '@/components/GoalFields.vue'
import { num } from '@/format'

const props = defineProps<{ role: string | null; queue: number | null; roles: { value: string; label: string }[] }>()

const queryClient = useQueryClient()
const goals = useQuery({
  queryKey: computed(() => ['goals', props.role, props.queue]),
  queryFn: () => api.goals(props.role, props.queue),
  placeholderData: (previous) => previous,
})

// The goal being edited: its id, or 'new'. One form at a time.
const editing = ref<number | 'new' | null>(null)
const form = ref<GoalIn>({ stat: 'cs_per_min', direction: 'at_least', target: 7, role: null })
const formError = ref<string | null>(null)

function edit(goal: Goal | null) {
  formError.value = null
  if (goal) {
    form.value = { stat: goal.stat, direction: goal.direction, target: goal.target, role: goal.role }
    editing.value = goal.id
  } else {
    const used = new Set(goals.data.value?.goals.map((g) => g.stat))
    const stat = goals.data.value?.stats.find((s) => !used.has(s.key)) ?? goals.data.value?.stats[0]
    if (!stat) return
    form.value = { stat: stat.key, direction: stat.direction, target: 0, role: null }
    editing.value = 'new'
  }
}


const done = {
  onSuccess: () => {
    editing.value = null
    queryClient.invalidateQueries({ queryKey: ['goals'] })
  },
  onError: (e: Error) => (formError.value = e.message),
}
const save = useMutation({
  mutationFn: () =>
    editing.value === 'new' ? api.createGoal(form.value) : api.updateGoal(editing.value as number, form.value),
  ...done,
})
const remove = useMutation({ mutationFn: (id: number) => api.deleteGoal(id), ...done })

const roleLabel = (value: string | null) => props.roles.find((r) => r.value === value)?.label ?? value
const sentence = (g: Goal) => `${g.direction === 'at_least' ? 'Au moins' : 'Au plus'} ${num(g.target, g.digits)}`
</script>

<template>
  <template v-if="goals.data.value">
    <div v-for="g in goals.data.value.goals" :key="g.id" class="card p-5">
      <div class="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h2 class="card-title">{{ g.label }} — {{ sentence(g) }}</h2>
          <p class="m-0 mt-1 text-xs text-muted">
            {{ g.points.length }} dernières parties<template v-if="g.role"> en {{ roleLabel(g.role) }}</template> ·
            points bleus : objectif tenu · trait : moyenne sur {{ goals.data.value.rolling_window }} · pointillés : cible
          </p>
        </div>
        <div class="flex items-center gap-2">
          <span
            v-if="g.check.games"
            class="rounded-full border px-2.5 py-0.5 text-xs font-medium"
            :class="g.check.reached ? 'border-win text-win' : 'border-loss text-loss'"
          >
            {{ g.check.reached ? 'Atteint' : 'Pas encore' }}
          </span>
          <button type="button" class="btn-ghost" @click="edit(g)">Modifier</button>
        </div>
      </div>
      <p v-if="g.check.games" class="m-0 mt-2 text-[13px] text-muted">
        Sur les {{ g.check.games }} dernières parties : moyenne {{ num(g.check.mean, g.digits) }},
        objectif tenu {{ g.check.hits }} fois sur {{ g.check.games }}.
      </p>
      <GoalChart v-if="g.points.length" :goal="g" :window="goals.data.value.rolling_window" />
      <p v-else class="text-muted">Aucune partie pour ce filtre.</p>

      <form v-if="editing === g.id" class="mt-4" @submit.prevent="save.mutate()">
        <GoalFields v-model="form" :stats="goals.data.value.stats" :roles="roles" />
        <p v-if="formError" class="text-loss" role="alert">{{ formError }}</p>
        <div class="mt-3 flex flex-wrap gap-2">
          <button type="submit" class="btn-primary" :disabled="save.isPending.value">Enregistrer</button>
          <button type="button" class="btn-ghost" @click="editing = null">Annuler</button>
          <button type="button" class="btn-ghost ml-auto" @click="remove.mutate(g.id)">Supprimer l'objectif</button>
        </div>
      </form>
    </div>

    <div v-if="goals.data.value.goals.length < goals.data.value.max_goals" class="card p-5">
      <button v-if="editing !== 'new'" type="button" class="btn-ghost" @click="edit(null)">
        Ajouter un objectif ({{ goals.data.value.goals.length }} sur {{ goals.data.value.max_goals }})
      </button>
      <form v-else @submit.prevent="save.mutate()">
        <h2 class="card-title mb-3">Nouvel objectif</h2>
        <GoalFields v-model="form" :stats="goals.data.value.stats" :roles="roles" />
        <p v-if="formError" class="text-loss" role="alert">{{ formError }}</p>
        <div class="mt-3 flex gap-2">
          <button type="submit" class="btn-primary" :disabled="save.isPending.value">Ajouter</button>
          <button type="button" class="btn-ghost" @click="editing = null">Annuler</button>
        </div>
      </form>
    </div>
  </template>
  <p v-else-if="goals.error.value" class="text-loss" role="alert">{{ goals.error.value.message }}</p>
</template>
