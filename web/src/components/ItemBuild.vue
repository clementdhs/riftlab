<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed, ref, watch } from 'vue'
import { buildsApi, type BuildSide } from '@/buildsApi'
import { champion as championName, num, percent } from '@/format'

const props = defineProps<{ role: string }>()

const selected = ref<string | null>(null)
watch(() => props.role, () => { selected.value = null })

const data = useQuery({
  queryKey: computed(() => ['builds', props.role, selected.value]),
  queryFn: () => buildsApi.builds(props.role, selected.value),
  placeholderData: (previous) => previous,
})
const b = computed(() => data.data.value)

const plural = (n: number, word: string) => `${n} ${word}${n > 1 ? 's' : ''}`
const sides = computed(() =>
  b.value ? [{ key: 'mine', label: 'Toi', side: b.value.mine }, { key: 'platinum', label: 'Platine', side: b.value.platinum }] : [],
)
const minute = (v: number | null) => (v === null ? '–' : `${num(v, 1)} min`)
const firstBack = (s: BuildSide) => s.first_back
// One row per core slot, with the cell of each side (empty when a side has no such slot).
const slotRows = computed(() =>
  (b.value?.mine.core_slots ?? []).map((slot, i) => ({
    slot: slot.slot,
    cells: sides.value.map((s) => ({ key: s.key, ...(s.side.core_slots[i] ?? { slot: slot.slot, games: 0, items: [] }) })),
  })),
)</script>

<template>
  <section class="card px-5 pb-4 pt-2">
    <div class="mt-3 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h2 class="card-title m-0">Premier retour et build</h2>
        <p class="m-0 mt-1 text-xs text-muted">
          Tes achats comparés à ceux des joueurs Platine du rôle sur le même champion. Chaque chiffre donne son
          nombre de parties.
        </p>
      </div>
      <label v-if="b?.champions.length" class="flex flex-col gap-1 text-xs text-muted">
        Champion
        <select
          :value="b.champion"
          class="h-11 rounded-lg border border-line bg-transparent px-3 text-[13px] text-text"
          @change="selected = ($event.target as HTMLSelectElement).value"
        >
          <option v-for="c in b.champions" :key="c.value" :value="c.value">
            {{ championName(c.value) }} ({{ c.mine }} / {{ c.platinum }})
          </option>
        </select>
      </label>
    </div>

    <p v-if="data.error.value" class="text-loss" role="alert">{{ data.error.value.message }}</p>
    <p v-else-if="b && !b.champions.length" class="mb-0 text-[13px] text-muted">
      Aucun achat importé pour ce rôle. Après la mise à jour, relance un import complet
      (<code>python -m riftlab.ingest --rebuild</code>) pour lire les achats des parties déjà téléchargées.
    </p>

    <template v-else-if="b">
      <table class="mt-3 w-full border-collapse text-left">
        <thead>
          <tr>
            <th scope="col" class="pb-2 text-xs font-medium text-muted" />
            <th v-for="s in sides" :key="s.key" scope="col" class="pb-2 text-right text-xs font-medium text-muted">
              {{ s.label }} <span class="font-normal">({{ plural(s.side.games, 'partie') }})</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr class="border-t border-line">
            <th scope="row" class="py-3 font-medium">Premier retour</th>
            <td v-for="s in sides" :key="s.key" class="py-3 text-right tabular-nums" :data-side="s.key">
              {{ minute(firstBack(s.side).minute) }}
              <div class="text-xs text-muted">
                {{ num(firstBack(s.side).gold) }} or · {{ plural(firstBack(s.side).games, 'partie') }}
              </div>
            </td>
          </tr>
          <tr class="border-t border-line">
            <th scope="row" class="py-3 font-medium">Objet terminé à {{ b.rules.completed_by_min }} min</th>
            <td v-for="s in sides" :key="s.key" class="py-3 text-right tabular-nums">
              {{ percent(s.side.completed_15.rate) }}
              <div class="text-xs text-muted">{{ s.side.completed_15.count }} sur {{ plural(s.side.completed_15.games, 'partie') }}</div>
            </td>
          </tr>
          <tr v-for="row in slotRows" :key="row.slot" class="border-t border-line align-top">
            <th scope="row" class="py-3 font-medium">{{ row.slot === 1 ? '1er' : `${row.slot}e` }} objet principal</th>
            <td v-for="cell in row.cells" :key="cell.key" class="py-3 text-right">
              <template v-if="cell.items.length">
                <div v-for="it in cell.items" :key="it.item_id" class="text-[13px]">
                  {{ it.name }}
                  <span class="tabular-nums text-muted">{{ percent(it.share) }} · {{ minute(it.minute) }}</span>
                </div>
                <div class="text-xs text-muted">sur {{ plural(cell.games, 'partie') }}</div>
              </template>
              <span v-else class="text-muted">–</span>
            </td>
          </tr>
        </tbody>
      </table>
      <p class="mb-0 mt-3 text-xs text-muted">
        Premier retour : premier groupe d'achats après {{ b.rules.first_back_after_s }} s (objets de départ exclus),
        un groupe s'arrêtant après {{ b.rules.group_gap_s }} s sans achat ; minute et or dépensé moyens.
        Objets principaux : objets terminés d'au moins {{ num(b.rules.core_min_gold) }} or, hors bottes et
        consommables, dans l'ordre d'achat (part des parties et minute moyenne).
        <template v-if="b.missing_purchases">
          {{ plural(b.missing_purchases, 'partie') }} sans achats importés (à relire avec --rebuild).
        </template>
      </p>
    </template>
  </section>
</template>
