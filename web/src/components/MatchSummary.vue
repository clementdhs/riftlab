<script setup lang="ts">
defineProps<{ sentences: string[] }>()
</script>

<template>
  <section v-if="sentences.length" class="card p-5" aria-labelledby="match-summary-title">
    <h2 id="match-summary-title" class="card-title mb-2">Résumé</h2>
    <p class="m-0 leading-relaxed">
      <template v-for="(s, i) in sentences" :key="i">{{ i ? ' ' : '' }}{{ s }}</template>
    </p>
    <p class="m-0 mt-2 text-xs text-muted">
      Construit à partir des écarts face à ton adversaire, du coût de tes morts et de l'écart d'or.
    </p>
  </section>
</template>
