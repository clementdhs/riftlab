<script setup lang="ts">
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { computed, ref, watch } from 'vue'
import { ApiError, api, type MlRun } from '@/api'
import CostlyDeaths from '@/components/CostlyDeaths.vue'
import FactorBars from '@/components/FactorBars.vue'
import FactorCompare, { type FactorSeries } from '@/components/FactorCompare.vue'
import { num, percent } from '@/format'

const ROLE_LABELS: Record<string, string> = { BOTTOM: 'ADC', MIDDLE: 'mid' }

const queryClient = useQueryClient()
const ml = useQuery({ queryKey: ['ml'], queryFn: api.ml })
const train = useMutation({
  mutationFn: api.trainMl,
  onSuccess: (data) => {
    queryClient.setQueryData(['ml'], data)
    queryClient.invalidateQueries({ queryKey: ['costly-deaths'] })
  },
})

const run = computed<MlRun | null>(() => ml.data.value?.run ?? null)
const noData = computed(() => ml.error.value instanceof ApiError && ml.error.value.status === 404)

const trainedAt = computed(() =>
  run.value
    ? new Date(run.value.trained_at).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })
    : '',
)
const roles = computed(() =>
  run.value
    ? Object.entries(run.value.roles)
        .map(([role, n]) => `${n} ${ROLE_LABELS[role] ?? role}`)
        .join(', ')
    : '',
)
const v = computed(() => run.value?.validation)
const beatsBaseline = computed(() => !!v.value && v.value.accuracy > v.value.baseline_accuracy)

// --- Platinum model (same variables, trained on the reference players' games)
const plat = computed(() => run.value?.platinum ?? null)
const platRole = computed(() => (plat.value ? ROLE_LABELS[plat.value.role] ?? plat.value.role : ''))
const platBeats = computed(() => !!plat.value && plat.value.validation.accuracy > plat.value.validation.baseline_accuracy)
const series = computed<FactorSeries[]>(() => {
  const r = run.value
  const p = plat.value
  if (!r || !p) return []
  const detail = (n: number, acc: number, naive: number) =>
    `${n} parties · précision ${percent(acc)} · naïf ${percent(naive)}`
  return [
    {
      key: 'me',
      title: 'Toi',
      detail: detail(r.n_games, r.validation.accuracy, r.validation.baseline_accuracy),
      good: beatsBaseline.value,
      factors: r.factors,
    },
    {
      key: 'platinum',
      title: `${platRole.value} Platine`,
      detail: detail(p.n_games, p.validation.accuracy, p.validation.baseline_accuracy),
      good: platBeats.value,
      factors: p.factors,
    },
  ]
})

// --- simulator: sliders move over the grid precomputed by the backend
const deathsIdx = ref(0)
const csIdx = ref(0)
watch(
  run,
  (r) => {
    if (!r) return
    const s = r.simulator
    deathsIdx.value = Math.min(Math.round(s.my_mean.deaths_pre15), s.deaths.length - 1)
    csIdx.value = s.cs.reduce((best, c, i) => (Math.abs(c - s.my_mean.cs_at_15) < Math.abs(s.cs[best]! - s.my_mean.cs_at_15) ? i : best), 0)
  },
  { immediate: true },
)
const sim = computed(() => {
  const s = run.value?.simulator
  if (!s) return null
  return {
    deaths: s.deaths[deathsIdx.value]!,
    cs: s.cs[csIdx.value]!,
    winRate: s.win_rate[deathsIdx.value]![csIdx.value]!,
  }
})

function profileValue(feature: string, value: number): string {
  return feature.includes('diff') ? (value > 0 ? '+' : '') + num(value) : num(value, value < 10 ? 1 : 0)
}
</script>

<template>
  <div v-if="noData" class="card p-8 text-center">
    <h1 class="m-0 font-display text-2xl font-bold">Aucune partie importée</h1>
    <p class="text-muted">Lance une synchronisation depuis la page <RouterLink to="/cle-api">Clé API</RouterLink>.</p>
  </div>

  <div v-else class="flex flex-col gap-6">
    <section class="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="m-0 font-display text-[34px] font-bold tracking-tight">Analyses ML</h1>
        <p class="m-0 mt-1.5 text-muted">
          Ce que tes parties disent de tes victoires et de tes défaites, à côté de ce qui fait gagner les joueurs
          Platine.
        </p>
      </div>
      <div class="flex flex-wrap gap-3">
        <template v-if="run && v">
          <div class="card rounded-[10px] px-3.5 py-2.5">
            <div class="text-xs text-muted">Modèle</div>
            <div class="font-semibold">{{ run.model }}</div>
          </div>
          <div class="card rounded-[10px] px-3.5 py-2.5">
            <div class="text-xs text-muted">Entraîné sur</div>
            <div class="font-semibold">{{ run.n_games }} parties</div>
            <div v-if="run.queues?.['440']" class="text-xs text-muted">dont {{ run.queues['440'] }} en flex</div>
          </div>
          <div class="card rounded-[10px] px-3.5 py-2.5">
            <div class="text-xs text-muted">Précision (validation)</div>
            <div class="font-semibold">
              {{ percent(v.accuracy) }}
              <span class="text-xs font-normal text-muted">· modèle naïf {{ percent(v.baseline_accuracy) }}</span>
            </div>
          </div>
        </template>
        <button
          type="button"
          class="btn-primary h-11 self-center"
          :disabled="train.isPending.value"
          @click="train.mutate()"
        >
          {{ train.isPending.value ? 'Entraînement…' : 'Réentraîner' }}
        </button>
      </div>
    </section>

    <p v-if="train.error.value" class="m-0 text-loss" role="alert">{{ train.error.value.message }}</p>
    <p v-if="ml.error.value && !noData" class="m-0 text-loss" role="alert">{{ ml.error.value.message }}</p>

    <div v-if="ml.isSuccess.value && !run" class="card p-8 text-center text-muted">
      Le modèle n'a pas encore été entraîné. Clique sur « Réentraîner » (il faut au moins
      {{ ml.data.value?.min_games }} parties ADC ou mid).
    </div>

    <template v-if="run && v && sim">
      <div
        v-if="run.small_sample"
        class="rounded-xl border border-loss/50 bg-loss/10 px-5 py-3.5 text-[13px] leading-relaxed"
        role="note"
      >
        <strong>Seulement {{ run.n_games }} parties</strong> (moins de {{ ml.data.value?.warn_games }}) : les
        résultats ci-dessous changent beaucoup d'une partie à l'autre. Prends-les comme des pistes, pas comme des
        certitudes.
      </div>

      <section class="flex flex-wrap items-stretch gap-4">
        <div class="card flex min-w-0 flex-col gap-3.5 p-5" :class="plat ? 'flex-[999_1_700px]' : 'flex-[999_1_520px]'">
          <div>
            <h2 class="card-title">Facteurs de victoire (valeurs SHAP moyennes)</h2>
            <p class="m-0 mt-1 text-xs text-muted">
              <span class="text-win">Bleu</span> : fait gagner quand ça augmente ·
              <span class="text-loss">orange</span> : fait perdre quand ça augmente. Le pourcentage est le poids
              de la variable dans les prédictions.
            </p>
          </div>
          <template v-if="plat">
            <FactorCompare :series="series" order-by="platinum" />
            <p class="m-0 text-xs leading-normal text-muted">
              La colonne Platine montre ce qui compte en général pour un {{ platRole }} de ce niveau
              ({{ plat.n_players }} joueurs) ; la tienne, ce qui compte dans tes parties. Une variable qui pèse lourd
              chez les Platine et où tu es souvent en retard est une bonne piste de travail. La précision dit si le
              modèle devine mieux le résultat que le modèle naïf : sinon, ses facteurs sont fragiles.
            </p>
          </template>
          <FactorBars v-else :factors="run.factors" />
          <p class="m-0 mt-1 text-xs leading-normal text-muted">
            Corrélation n'est pas causalité : ces facteurs vont avec la victoire, ils ne la causent pas forcément.
            À utiliser comme pistes de travail.
          </p>
        </div>

        <div class="card flex min-w-0 flex-[1_1_360px] flex-col gap-[18px] !border-accent p-5">
          <div>
            <h2 class="card-title">Simulateur « et si… »</h2>
            <p class="m-0 mt-1 text-xs text-muted">
              Bouge les curseurs : les autres stats restent à ta moyenne.
            </p>
          </div>
          <label class="flex flex-col gap-2">
            <span class="flex justify-between"><span>Morts avant 15 min</span><strong>{{ sim.deaths }}</strong></span>
            <input
              v-model.number="deathsIdx"
              type="range"
              min="0"
              :max="run.simulator.deaths.length - 1"
              step="1"
              class="h-7 accent-accent"
            />
          </label>
          <label class="flex flex-col gap-2">
            <span class="flex justify-between"><span>CS à 15 min</span><strong>{{ sim.cs }}</strong></span>
            <input
              v-model.number="csIdx"
              type="range"
              min="0"
              :max="run.simulator.cs.length - 1"
              step="1"
              class="h-7 accent-accent"
            />
          </label>
          <div class="flex items-baseline justify-between gap-3 border-t border-line pt-4">
            <span class="text-muted">Victoires estimées</span>
            <span class="font-display text-[40px] font-bold text-accent">{{ percent(sim.winRate) }}</span>
          </div>
          <div class="text-xs text-muted">
            Aujourd'hui : {{ percent(run.n_wins / run.n_games) }} de victoires ·
            {{ num(run.simulator.my_mean.deaths_pre15, 1) }} morts · {{ num(run.simulator.my_mean.cs_at_15) }} CS
          </div>
          <p class="m-0 text-xs leading-normal text-muted">
            Estimation du modèle, pas une promesse : corrélation n'est pas causalité.
          </p>
        </div>
      </section>

      <section class="card flex flex-col gap-2 p-5 text-[13px] leading-relaxed">
        <h2 class="card-title">Le modèle est-il fiable ?</h2>
        <p class="m-0 text-muted">
          On l'entraîne sur tes parties les plus anciennes et on le teste sur les suivantes, comme s'il devait deviner
          des parties qu'il n'a jamais vues : {{ v.tested }} parties testées en {{ v.folds.length }} blocs.
          Il a trouvé le bon résultat dans <strong class="text-text">{{ percent(v.accuracy) }}</strong> des cas.
          Un modèle naïf qui répond toujours le résultat le plus fréquent fait
          <strong class="text-text">{{ percent(v.baseline_accuracy) }}</strong>, et LightGBM, un modèle plus
          complexe, {{ percent(v.lightgbm_accuracy) }}.
        </p>
        <p class="m-0" :class="beatsBaseline ? 'text-win' : 'text-loss'">
          {{
            beatsBaseline
              ? 'Le modèle fait mieux que le modèle naïf : les facteurs ont un peu de poids.'
              : 'Le modèle ne fait pas mieux que le modèle naïf : avec si peu de parties, les facteurs restent fragiles.'
          }}
        </p>
        <p v-if="plat" class="m-0 text-muted">
          Même test pour le modèle entraîné sur {{ plat.n_games }} parties {{ platRole }} de {{ plat.n_players }} joueurs
          Platine : <strong class="text-text">{{ percent(plat.validation.accuracy) }}</strong> de bons résultats,
          contre <strong class="text-text">{{ percent(plat.validation.baseline_accuracy) }}</strong> pour le modèle
          naïf (LightGBM {{ percent(plat.validation.lightgbm_accuracy) }}).
          <span :class="platBeats ? 'text-win' : 'text-loss'">{{
            platBeats
              ? 'Avec beaucoup plus de parties, ses facteurs sont plus solides que les tiens.'
              : 'Il ne fait pas mieux que le modèle naïf : ses facteurs restent fragiles.'
          }}</span>
        </p>
        <p class="m-0 text-xs text-muted">
          Parties {{ roles }}, stats mesurées avant 15 min uniquement · entraîné le {{ trainedAt }}.
        </p>
      </section>

      <CostlyDeaths />

      <section class="flex flex-col gap-3.5">
        <div>
          <h2 class="card-title">Tes {{ run.loss_types.length }} types de défaites</h2>
          <p class="m-0 mt-1 text-xs text-muted">
            Regroupement automatique (KMeans) de tes {{ run.n_games - run.n_wins }} défaites selon leurs stats à
            15 min, comparées à ta moyenne sur toutes tes parties.
          </p>
        </div>
        <div class="grid grid-cols-[repeat(auto-fit,minmax(280px,1fr))] gap-4">
          <article v-for="t in run.loss_types" :key="t.name" class="card flex flex-col gap-2.5 p-5">
            <div class="flex items-baseline justify-between">
              <span class="text-[15px] font-semibold">{{ t.name }}</span>
              <span class="font-display text-[22px] font-bold">{{ percent(t.share) }}</span>
            </div>
            <div class="h-1.5 rounded-full bg-line">
              <div class="h-1.5 rounded-full bg-loss" :style="{ width: `${t.share * 100}%` }" />
            </div>
            <ul class="m-0 flex list-none flex-col gap-1 p-0 text-[13px] text-muted">
              <li v-for="p in t.profile" :key="p.feature" class="flex justify-between gap-3">
                <span>{{ p.label }}</span>
                <span>
                  <strong :class="p.behind > 0 ? 'text-loss' : 'text-text'">{{ profileValue(p.feature, p.value) }}</strong>
                  · moy. {{ profileValue(p.feature, p.my_mean) }}
                </span>
              </li>
            </ul>
            <div class="text-[13px]"><span class="text-muted">À travailler : </span>{{ t.advice }}</div>
            <div class="text-xs text-muted">{{ t.count }} défaite{{ t.count > 1 ? 's' : '' }}</div>
          </article>
        </div>
        <p class="m-0 text-xs text-muted">
          Ces groupes décrivent des défaites qui se ressemblent ; ils ne disent pas pourquoi la partie a été perdue.
        </p>
      </section>
    </template>
  </div>
</template>
