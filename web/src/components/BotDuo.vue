<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed, ref } from 'vue'
import { api, type DuoStats } from '@/api'
import { champion, num, percent, signed } from '@/format'

const props = defineProps<{ queue: number | null }>()

const data = useQuery({
  queryKey: computed(() => ['duos', props.queue]),
  queryFn: () => api.duos(props.queue),
  placeholderData: (previous) => previous,
})

const ENEMIES_SHOWN = 8
const showAll = ref(false)
const enemies = computed(() => {
  const list = data.data.value?.against ?? []
  return showAll.value ? list : list.slice(0, ENEMIES_SHOWN)
})
const sections = computed(() => {
  const d = data.data.value
  if (!d) return []
  return [
    {
      title: 'Avec mon support',
      note: 'Tes parties ADC selon le champion de ton support.',
      rows: d.with_support.map((r) => ({ key: r.support, label: `+ ${champion(r.support)}`, stats: r })),
      empty: 'Aucune partie ADC avec un support connu.',
    },
    {
      title: 'Contre les duos adverses',
      note: "ADC et support d'en face. La plupart ne se croisent qu'une fois : lis-les comme des indices.",
      rows: enemies.value.map((r) => ({
        key: `${r.adc}|${r.support}`,
        label: `vs ${champion(r.adc)} + ${champion(r.support)}`,
        stats: r,
      })),
      empty: 'Aucun duo adverse connu.',
    },
  ]
})

const plural = (n: number, word: string) => `${n} ${word}${n > 1 ? 's' : ''}`
const lowWarning = (s: DuoStats) => `Seulement ${plural(s.games, 'partie')} : chiffre peu fiable`
const goldClass = (v: number | null) => (v === null || Math.round(v) === 0 ? '' : v > 0 ? 'text-win' : 'text-loss')
</script>

<template>
  <section class="card px-5 pb-4 pt-2">
    <h2 class="card-title mb-0 mt-3">Mon duo en bot lane</h2>
    <p class="m-0 mt-1 text-xs text-muted">
      Parties ADC seulement. Stats à 15 min : écart d'or avec l'ADC adverse, CS et morts avant 15 min.
      <span class="text-loss" aria-hidden="true">⚠</span> signale moins de {{ data.data.value?.min_games ?? '…' }} parties.
    </p>

    <p v-if="data.error.value" class="text-loss" role="alert">{{ data.error.value.message }}</p>
    <p v-else-if="data.data.value && !data.data.value.games" class="mb-0 text-[13px] text-muted">
      Aucune partie ADC pour cette file.
    </p>

    <template v-else-if="data.data.value">
      <div v-for="s in sections" :key="s.title" class="mt-4 overflow-x-auto">
        <h3 class="m-0 text-sm font-semibold">{{ s.title }}</h3>
        <p class="m-0 mb-1 text-xs text-muted">{{ s.note }}</p>
        <table v-if="s.rows.length" class="w-full border-collapse text-left">
          <thead>
            <tr class="text-xs text-muted">
              <th scope="col" class="pb-2 font-medium">Duo</th>
              <th scope="col" class="pb-2 text-right font-medium">Parties</th>
              <th scope="col" class="pb-2 text-right font-medium">Victoires</th>
              <th scope="col" class="pb-2 text-right font-medium">Or à 15 min</th>
              <th scope="col" class="pb-2 text-right font-medium">CS à 15 min</th>
              <th scope="col" class="pb-2 text-right font-medium">Morts avant 15 min</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in s.rows" :key="r.key" class="border-t border-line" :class="r.stats.low_sample && 'text-muted'">
              <th scope="row" class="py-2.5 font-semibold" :class="r.stats.low_sample ? 'text-muted' : 'text-text'">
                {{ r.label }}
                <span
                  v-if="r.stats.low_sample"
                  class="ml-1 cursor-help text-loss"
                  :title="lowWarning(r.stats)"
                  role="img"
                  :aria-label="lowWarning(r.stats)"
                >⚠</span>
              </th>
              <td class="py-2.5 text-right tabular-nums">{{ r.stats.games }}</td>
              <td class="py-2.5 text-right tabular-nums">
                <span :class="(r.stats.winrate ?? 0) >= 0.5 ? 'text-win' : 'text-loss'">{{ percent(r.stats.winrate) }}</span>
                <div class="text-xs text-muted">{{ r.stats.wins }} V · {{ r.stats.games - r.stats.wins }} D</div>
              </td>
              <td class="py-2.5 text-right tabular-nums">
                <span :class="goldClass(r.stats.gold_diff_15)">{{ signed(r.stats.gold_diff_15) }}</span>
                <div v-if="r.stats.games_15 < r.stats.games" class="text-xs text-muted">
                  sur {{ plural(r.stats.games_15, 'partie') }}
                </div>
              </td>
              <td class="py-2.5 text-right tabular-nums">{{ num(r.stats.cs_at_15) }}</td>
              <td class="py-2.5 text-right tabular-nums">{{ num(r.stats.deaths_pre15, 1) }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="m-0 text-[13px] text-muted">{{ s.empty }}</p>
      </div>

      <button
        v-if="data.data.value.against.length > ENEMIES_SHOWN"
        type="button"
        class="mt-2 h-11 cursor-pointer rounded-lg border border-line bg-transparent px-3.5 text-[13px] text-muted"
        @click="showAll = !showAll"
      >
        {{ showAll ? 'Réduire' : `Voir les ${data.data.value.against.length} duos adverses` }}
      </button>
    </template>
  </section>
</template>
