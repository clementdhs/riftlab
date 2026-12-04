<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed, ref, watch } from 'vue'
import { api, type CounterpickSource } from '@/api'
import { champion, percent, signed } from '@/format'

const props = defineProps<{ role: string }>()

const opponent = ref<string | null>(null)
watch(() => props.role, () => { opponent.value = null })

const data = useQuery({
  queryKey: computed(() => ['counterpick', props.role, opponent.value]),
  queryFn: () => api.counterpick(props.role, opponent.value),
  placeholderData: (previous) => previous,
})
const opponents = computed(() =>
  [...(data.data.value?.opponents ?? [])].sort((a, b) => champion(a.value).localeCompare(champion(b.value), 'fr')),
)
const result = computed(() => (data.data.value?.opponent === opponent.value ? data.data.value : undefined))

const plural = (n: number, word: string) => `${n} ${word}${n > 1 ? 's' : ''}`
const record = (s: CounterpickSource) => `${s.wins} V · ${s.games - s.wins} D`
const goldClass = (v: number | null | undefined) =>
  v === null || v === undefined || Math.round(v) === 0 ? '' : v > 0 ? 'text-win' : 'text-loss'
const goldNote = (n: number | undefined) => (n ? `sur ${plural(n, 'partie')}` : 'aucune partie à 15 min')
</script>

<template>
  <section class="card px-5 pb-4 pt-2">
    <div class="mt-3 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h2 class="card-title m-0">Quel champion jouer ?</h2>
        <p class="m-0 mt-1 text-xs text-muted">
          Tes champions de ce rôle classés contre l'adversaire de lane choisi, d'après tes parties et celles des
          joueurs Platine sur le même champion.
        </p>
      </div>
      <label class="flex flex-col gap-1 text-xs text-muted">
        Champion adverse
        <select v-model="opponent" class="h-11 rounded-lg border border-line bg-transparent px-3 text-[13px] text-text">
          <option :value="null">Choisir…</option>
          <option v-for="o in opponents" :key="o.value" :value="o.value">
            {{ champion(o.value) }} ({{ o.mine }} / {{ o.platinum }})
          </option>
        </select>
      </label>
    </div>

    <p v-if="data.error.value" class="text-loss" role="alert">{{ data.error.value.message }}</p>
    <p v-else-if="!opponents.length && data.data.value" class="text-[13px] text-muted">
      Aucun adversaire de lane connu pour ce rôle.
    </p>
    <p v-else-if="opponent === null" class="mb-0 text-[13px] text-muted">
      Choisis un champion adverse. Entre parenthèses : parties contre lui (les tiennes / celles des Platine).
    </p>

    <template v-else-if="result">
      <table v-if="result.ranked.length" class="mt-3 w-full border-collapse text-left">
        <thead>
          <tr class="text-xs text-muted">
            <th scope="col" class="pb-2 font-medium">Champion</th>
            <th scope="col" class="pb-2 text-right font-medium">Estimation</th>
            <th scope="col" class="pb-2 text-right font-medium">Toi contre lui</th>
            <th scope="col" class="pb-2 text-right font-medium">Platine contre lui</th>
            <th scope="col" class="pb-2 text-right font-medium">Or à 15 min</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(r, i) in result.ranked" :key="r.champion" class="border-t border-line align-top">
            <th scope="row" class="py-3 font-semibold">
              <span class="mr-2 text-muted">{{ i + 1 }}</span>{{ champion(r.champion) }}
              <div class="text-xs font-normal text-muted">
                {{ plural(r.my_games_on_champion, 'partie') }} au total · {{ percent(r.my_winrate_on_champion) }}
              </div>
            </th>
            <td class="py-3 text-right tabular-nums">
              <span :class="(r.score ?? 0) >= 0.5 ? 'text-win' : 'text-loss'">{{ percent(r.score) }}</span>
              <div class="text-xs text-muted">sur {{ plural(r.games, 'partie') }}</div>
            </td>
            <td class="py-3 text-right tabular-nums" :class="!r.mine.games && 'text-muted'">
              <template v-if="r.mine.games">
                {{ percent(r.mine.winrate) }}
                <div class="text-xs text-muted">{{ record(r.mine) }}</div>
              </template>
              <template v-else>—<div class="text-xs">aucune partie</div></template>
            </td>
            <td class="py-3 text-right tabular-nums" :class="!r.platinum.games && 'text-muted'">
              <template v-if="r.platinum.games">
                {{ percent(r.platinum.winrate) }}
                <div class="text-xs text-muted">{{ record(r.platinum) }}</div>
              </template>
              <template v-else>—<div class="text-xs">aucune partie</div></template>
            </td>
            <td class="py-3 text-right tabular-nums">
              <span :class="goldClass(r.gold_diff_15)">{{ signed(r.gold_diff_15) }}</span>
              <div class="text-xs text-muted">{{ goldNote(r.gold_games) }}</div>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else class="text-[13px] text-muted">
        Aucune partie contre {{ champion(result.opponent!) }} avec tes champions, ni chez toi ni chez les Platine.
      </p>
      <p v-if="result.no_data.length" class="m-0 mt-2 text-xs text-muted">
        Sans donnée contre {{ champion(result.opponent!) }} :
        {{ result.no_data.map((r) => champion(r.champion)).join(', ') }}.
      </p>
      <p class="m-0 mt-2 text-xs text-muted">
        Estimation : taux de victoire de tes parties et de celles des Platine réunies, ramené vers 50 % comme si on
        ajoutait {{ result.prior_games }} parties à 50 % ; avec peu de parties, elle reste proche de 50 %.
        Or à 15 min : écart moyen avec l'adversaire de lane, sur les mêmes parties.
      </p>
    </template>
  </section>
</template>
