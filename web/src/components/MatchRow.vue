<script setup lang="ts">
import type { RecentMatch } from '@/api'
import { champion, minutes, num, signed } from '@/format'

defineProps<{ match: RecentMatch }>()
</script>

<template>
  <RouterLink
    :to="{ name: 'match', params: { id: match.match_id } }"
    class="grid grid-cols-[8px_1.4fr_1fr_1fr_1fr_0.8fr] items-center gap-3.5 border-t border-line py-3 !text-text hover:bg-line/30"
  >
    <div class="h-8 w-2 rounded" :class="match.win ? 'bg-win' : 'bg-loss'" />
    <div>
      <div class="font-semibold">{{ champion(match.champion) }}</div>
      <div class="text-xs text-muted">{{ match.win ? 'Victoire' : 'Défaite' }} · {{ match.role ?? '–' }}</div>
    </div>
    <div><div class="text-xs text-muted">KDA</div>{{ match.kills }} / {{ match.deaths }} / {{ match.assists }}</div>
    <div><div class="text-xs text-muted">CS/min</div>{{ num(match.cs_per_min, 1) }}</div>
    <div><div class="text-xs text-muted">Or @15</div>{{ signed(match.gold_diff_15) }}</div>
    <div class="text-right text-muted">{{ minutes(match.duration_s) }}</div>
  </RouterLink>
</template>
