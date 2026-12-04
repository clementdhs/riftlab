<script setup lang="ts">
import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'
import { buildsApi, type ItemKind } from '@/buildsApi'
import { clock, num } from '@/format'

const props = defineProps<{ matchId: string }>()

const data = useQuery({
  queryKey: computed(() => ['match-purchases', props.matchId]),
  queryFn: () => buildsApi.matchPurchases(props.matchId),
})
const p = computed(() => data.data.value)

const kindClass: Record<ItemKind, string> = {
  core: 'border-accent text-text font-semibold',
  boots: 'border-line text-text',
  consumable: 'border-line text-muted',
  other: 'border-line text-text',
}
const kindLabel: Record<ItemKind, string> = {
  core: 'objet principal', boots: 'bottes', consumable: 'consommable', other: 'composant ou objet de départ',
}
</script>

<template>
  <section class="card p-5">
    <div class="mb-3 flex flex-wrap items-baseline justify-between gap-2">
      <h2 class="card-title">Tes achats</h2>
      <span v-if="p" class="text-xs text-muted">
        Premier retour : premier passage en boutique après {{ clock(p.rules.first_back_after_s * 1000) }}
      </span>
    </div>

    <p v-if="data.error.value" class="m-0 text-loss" role="alert">{{ data.error.value.message }}</p>
    <p v-else-if="p && !p.visits.length" class="m-0 rounded-lg border border-dashed border-line p-4 text-[13px] text-muted">
      Aucun achat enregistré pour cette partie (importée avant les achats : relance un import avec --rebuild).
    </p>

    <template v-else-if="p">
      <dl class="m-0 mb-4 grid grid-cols-[repeat(auto-fit,minmax(180px,1fr))] gap-3">
        <div>
          <dt class="text-xs text-muted">Premier retour</dt>
          <dd class="m-0 tabular-nums">
            <template v-if="p.first_back">{{ clock(p.first_back.timestamp_ms) }} · {{ num(p.first_back.gold) }} or</template>
            <template v-else>–</template>
          </dd>
        </div>
        <div>
          <dt class="text-xs text-muted">Objets principaux</dt>
          <dd class="m-0">
            <template v-if="p.core.length">
              <span v-for="(c, i) in p.core" :key="c.item_id">
                {{ i ? ' → ' : '' }}{{ c.name }} <span class="text-muted tabular-nums">({{ clock(c.timestamp_ms) }})</span>
              </span>
            </template>
            <template v-else>aucun</template>
          </dd>
        </div>
        <div>
          <dt class="text-xs text-muted">Objet terminé à 15 min</dt>
          <dd class="m-0" :class="p.completed_15 ? 'text-win' : 'text-loss'">{{ p.completed_15 ? 'Oui' : 'Non' }}</dd>
        </div>
      </dl>

      <ol class="m-0 flex list-none flex-col gap-2 p-0" aria-label="Passages en boutique">
        <li
          v-for="v in p.visits"
          :key="v.timestamp_ms"
          class="grid grid-cols-[56px_1fr_auto] items-start gap-3 border-t border-line pt-2"
          :data-first-back="v.first_back || undefined"
        >
          <span class="tabular-nums text-muted">{{ clock(v.timestamp_ms) }}</span>
          <div class="flex flex-wrap gap-1.5">
            <span v-if="v.first_back" class="rounded-md bg-accent px-2 py-0.5 text-xs font-semibold text-bg">Premier retour</span>
            <span
              v-for="(it, i) in v.items"
              :key="i"
              class="rounded-md border px-2 py-0.5 text-[13px]"
              :class="kindClass[it.kind]"
              :title="kindLabel[it.kind]"
            >{{ it.name }}</span>
          </div>
          <span class="whitespace-nowrap text-right tabular-nums text-[13px]">{{ num(v.gold) }} or</span>
        </li>
      </ol>
    </template>
  </section>
</template>
