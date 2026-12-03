<script setup lang="ts">
import type { RecentMatch } from '@/api'
import { champion, minutes, num, shortDate, signed } from '@/format'

/** `detailed` adds the queue and the date (history screen). */
defineProps<{ match: RecentMatch; detailed?: boolean }>()
</script>

<template>
  <RouterLink
    :to="{ name: 'match', params: { id: match.match_id } }"
    class="grid grid-cols-[8px_1.4fr_1fr_1fr_1fr_0.8fr] items-center gap-3.5 border-t border-line py-3 !text-text hover:bg-line/30"
  >
    <div class="h-8 w-2 rounded" :class="match.win ? 'bg-win' : 'bg-loss'" />
    <div>
      <div class="font-semibold">{{ champion(match.champion) }}</div>
      <div class="text-xs text-muted">
        {{ match.win ? 'Victoire' : 'Défaite' }} · {{ match.role ?? '–' }}<template v-if="detailed"> · {{ match.queue }}</template>
      </div>
    </div>
    <div><div class="text-xs text-muted">KDA</div>{{ match.kills }} / {{ match.deaths }} / {{ match.assists }}</div>
    <div><div class="text-xs text-muted">CS/min</div>{{ num(match.cs_per_min, 1) }}</div>
    <div><div class="text-xs text-muted">Or @15</div>{{ signed(match.gold_diff_15) }}</div>
    <div class="text-right text-muted">
      <div v-if="detailed" class="text-xs">{{ shortDate(match.game_start) }}</div>
      {{ minutes(match.duration_s) }}
    </div>
  </RouterLink>
</template>
