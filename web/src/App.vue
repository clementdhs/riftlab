<script setup lang="ts">
import AppHeader from './components/AppHeader.vue'
</script>

<template>
  <div class="min-h-screen">
    <div class="mx-auto flex max-w-[1360px] flex-col gap-6 px-8 py-7">
      <AppHeader />
      <RouterView />
    </div>
  </div>
</template>
