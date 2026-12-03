<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import SyncButton from './SyncButton.vue'

const route = useRoute()
const links = [
  { to: '/', label: 'Tableau de bord', active: (name: unknown) => name === 'dashboard' },
  { to: '/parties', label: 'Parties', active: (name: unknown) => name === 'history' || name === 'match' },
  { to: '/cle-api', label: 'Clé API', active: (name: unknown) => name === 'settings' },
  { to: '/analyses', label: 'Analyses ML', active: (name: unknown) => name === 'ml' },
]
const current = computed(() => route.name)
</script>

<template>
  <header class="flex flex-wrap items-center justify-between gap-4">
    <div class="flex flex-wrap items-center gap-8">
      <RouterLink to="/" class="font-display text-xl font-bold tracking-tight !text-text">
        Rift<span class="text-accent">Lab</span>
      </RouterLink>
      <nav aria-label="Navigation principale" class="flex flex-wrap gap-[22px]">
        <RouterLink
          v-for="link in links.slice(0, 2)"
          :key="link.label"
          :to="link.to"
          :class="link.active(current) && 'font-semibold !text-text'"
          :aria-current="link.active(current) ? 'page' : undefined"
        >
          {{ link.label }}
        </RouterLink>
        <span class="cursor-not-allowed text-muted/50" title="Bientôt">Champions</span>
        <RouterLink
          v-for="link in [links[3]!, links[2]!]"
          :key="link.label"
          :to="link.to"
          :class="link.active(current) && 'font-semibold !text-text'"
          :aria-current="link.active(current) ? 'page' : undefined"
        >
          {{ link.label }}
        </RouterLink>
      </nav>
    </div>
    <SyncButton v-if="current !== 'settings'" />
  </header>
</template>
