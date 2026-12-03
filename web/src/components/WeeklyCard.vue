<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'
import { api, type WeekStat } from '@/api'
import { num, percent, signed } from '@/format'

const query = useQuery({ queryKey: ['week'], queryFn: api.week })

const current = computed(() => query.data.value?.weeks[0])
const previous = computed(() => query.data.value?.weeks[1])

/** « lun. 30 nov. – dim. 6 déc. » (the end bound is the next Monday, excluded). */
function range(start: number, end: number): string {
  const f = (ms: number) => new Date(ms).toLocaleDateString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' })
  return `${f(start)} – ${f(end - 1)}`
}

const VERDICTS: Record<WeekStat['verdict'], { text: string; cls: string }> = {
  better: { text: '▲ Amélioré', cls: 'text-win' },
  worse: { text: '▼ Régressé', cls: 'text-loss' },
  stable: { text: 'Stable', cls: 'text-muted' },
  unknown: { text: '–', cls: 'text-muted' },
}
</script>

<template>
  <section class="card flex flex-col gap-3.5 p-5">
    <div>
      <h2 class="card-title">Bilan de la semaine</h2>
      <p v-if="current && previous" class="m-0 mt-1 text-xs text-muted">
        {{ range(current.start, current.end) }}, comparée à la semaine d'avant ({{ range(previous.start, previous.end) }})
      </p>
    </div>

    <p v-if="query.error.value" class="m-0 text-loss" role="alert">{{ query.error.value.message }}</p>

    <template v-else-if="query.data.value && current && previous">
      <div class="grid grid-cols-2 gap-3">
        <div v-for="w in query.data.value.weeks" :key="w.label" class="rounded-lg border border-line p-3">
          <p class="m-0 text-xs text-muted">{{ w.label }}</p>
          <p class="m-0 mt-1 font-display text-xl font-bold">
            {{ w.games }} partie{{ w.games > 1 ? 's' : '' }}
          </p>
          <p class="m-0 text-[13px] text-muted">
            <template v-if="w.games">{{ w.wins }} V · {{ w.games - w.wins }} D · {{ percent(w.winrate) }}</template>
            <template v-else>Aucune partie</template>
          </p>
        </div>
      </div>

      <p v-if="!query.data.value.enough" class="m-0 rounded-lg border border-dashed border-line p-3 text-[13px] text-muted">
        Trop peu de parties pour conclure : il faut au moins {{ query.data.value.min_games }} parties ADC ou mid
        dans chaque semaine (ici {{ current.role_games }} et {{ previous.role_games }}). Les moyennes sont affichées
        sans verdict.
      </p>

      <table class="w-full border-collapse text-[13px]">
        <thead>
          <tr class="text-left text-xs text-muted">
            <th class="pb-1 font-normal">ADC et mid</th>
            <th class="pb-1 text-right font-normal">Sem. dernière</th>
            <th class="pb-1 text-right font-normal">Cette semaine</th>
            <th class="pb-1 text-right font-normal">Écart</th>
            <th class="pb-1 pl-3 text-right font-normal">Verdict</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="s in query.data.value.stats" :key="s.key" class="border-t border-line">
            <td class="py-1.5">{{ s.label }}</td>
            <td class="py-1.5 text-right text-muted">{{ num(s.previous, s.digits) }}</td>
            <td class="py-1.5 text-right">{{ num(s.current, s.digits) }}</td>
            <td class="py-1.5 text-right">{{ signed(s.diff, s.digits) }}</td>
            <td
              class="py-1.5 pl-3 text-right"
              :class="VERDICTS[s.verdict].cls"
              :title="s.threshold ? `Seuil : ${num(s.threshold, s.digits)} (moitié de l'écart habituel entre deux parties)` : undefined"
            >
              {{ VERDICTS[s.verdict].text }}
            </td>
          </tr>
        </tbody>
      </table>

      <div class="flex flex-col gap-2 text-[13px]">
        <p v-if="!query.data.value.loss_types_available" class="m-0 text-muted">
          Relance l'entraînement depuis <RouterLink to="/analyses">Analyses ML</RouterLink> pour rattacher les défaites
          de la semaine à leur type.
        </p>
        <template v-else>
          <div v-for="w in query.data.value.weeks" :key="w.label">
            <p v-if="w.games === w.wins" class="m-0 text-muted">{{ w.label }} : aucune défaite.</p>
            <template v-else>
              <p class="m-0">
                {{ w.label }}, défaite la plus fréquente :
                <template v-if="w.losses.top">
                  <strong>{{ w.losses.top.name }}</strong>
                  <span class="text-muted"> ({{ w.losses.top.count }} sur {{ w.games - w.wins }})</span>
                </template>
                <span v-else class="text-muted">aucune défaite classée</span>
              </p>
              <p v-if="w.losses.top" class="m-0 mt-0.5 text-muted">{{ w.losses.top.advice }}</p>
              <p v-if="w.losses.unclassified" class="m-0 mt-0.5 text-xs text-muted">
                {{ w.losses.unclassified }} défaite(s) non classée(s) : hors ADC et mid, ou jouée(s) après le dernier
                entraînement.
              </p>
            </template>
          </div>
        </template>
      </div>
    </template>

    <p class="m-0 text-xs text-muted">
      Semaine du lundi au dimanche. Une stat n'est dite améliorée ou en recul que si l'écart dépasse la moitié de sa
      variation habituelle d'une partie à l'autre.
    </p>
  </section>
</template>
