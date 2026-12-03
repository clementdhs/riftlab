<script setup lang="ts">
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { computed, reactive, ref, watch } from 'vue'
import { api, type SettingsIn } from '@/api'
import { timeAgo, timeUntil } from '@/format'
import { useSync } from '@/useSync'

const queryClient = useQueryClient()
const settings = useQuery({ queryKey: ['settings'], queryFn: api.settings })
const { status: sync, running, start } = useSync()

const form = reactive<SettingsIn>({
  riot_id: '', platform: 'euw1', key_type: 'dev', queues: [420], history: '200', auto_sync: true,
})
const newKey = ref('')
const showKey = ref(false)

watch(
  () => settings.data.value,
  (s) => {
    if (!s) return
    Object.assign(form, {
      riot_id: s.riot_id, platform: s.platform, key_type: s.key_type, queues: [...s.queues], history: s.history,
      auto_sync: s.auto_sync,
    })
  },
  { immediate: true },
)

const save = useMutation({
  mutationFn: () => api.saveSettings({ ...form, api_key: newKey.value.trim() || undefined }),
  onSuccess: (data) => {
    queryClient.setQueryData(['settings'], data)
    newKey.value = ''
    showKey.value = false
  },
})
const test = useMutation({ mutationFn: api.testConnection })

// Saved at once, from the stored settings: fields being edited elsewhere on the page stay unsaved.
const saveAutoSync = useMutation({
  mutationFn: (auto_sync: boolean) => {
    const s = settings.data.value!
    return api.saveSettings({
      riot_id: s.riot_id, platform: s.platform, key_type: s.key_type, queues: s.queues, history: s.history, auto_sync,
    })
  },
  onSuccess: (data) => queryClient.setQueryData(['settings'], data),
  onError: () => { form.auto_sync = !form.auto_sync },
})
const lastSync = computed(() => {
  const at = settings.data.value?.last_sync_at
  return at ? timeAgo(Date.parse(at)) : null
})

async function saveAndSync() {
  await save.mutateAsync()
  start.mutate()
}

const keyBadge = computed(() => {
  const s = settings.data.value
  if (!s?.key_hint) return { text: 'Aucune clé', ok: false }
  if (s.key_type === 'personal') return { text: 'Clé personnelle', ok: true }
  if (!s.key_expires_at) return { text: 'Clé enregistrée · expiration inconnue', ok: true }
  const left = timeUntil(Date.parse(s.key_expires_at))
  return left ? { text: `Enregistrée · expire dans ${left}`, ok: true } : { text: 'Expirée', ok: false }
})

const progress = computed(() => {
  const s = sync.data.value
  if (!s || s.status === 'idle') return null
  const pct = s.total ? Math.round((100 * s.done) / s.total) : 0
  const remaining = s.total ? Math.ceil(((s.total - s.done) * 2 * 1.2) / 60) : null
  return { ...s, pct, remaining }
})

const tips = [
  { title: 'La clé de développement expire après 24 h', text: 'Régénère-la sur le portail Riot puis colle-la ici.' },
  { title: 'Ta clé reste sur ton ordinateur', text: "Elle est stockée dans le fichier .env et n'est envoyée qu'à Riot. Cette page n'en affiche que les 4 derniers caractères." },
  { title: 'Limite de requêtes', text: "20 requêtes par seconde et 100 toutes les 2 minutes : l'import est volontairement progressif (environ 2,4 s par partie)." },
  { title: 'Clé personnelle', text: 'Pour ne plus renouveler la clé, demande une clé personnelle en décrivant ton projet sur le portail.' },
]
</script>

<template>
  <div>
    <h1 class="m-0 font-display text-[34px] font-bold tracking-tight">Clé API et synchronisation</h1>
    <p class="m-0 mt-1.5 text-muted">Relie l'appli à ton compte Riot pour récupérer tes parties.</p>
  </div>

  <section class="flex flex-wrap items-start gap-4">
    <div class="flex min-w-0 flex-[999_1_560px] flex-col gap-4">
      <form class="card flex flex-col gap-5 p-6" @submit.prevent="save.mutate()">
        <h2 class="card-title">Compte</h2>
        <div class="grid grid-cols-[repeat(auto-fit,minmax(220px,1fr))] gap-4">
          <label class="flex flex-col gap-1.5 text-[13px] text-muted">
            Riot ID
            <input v-model="form.riot_id" type="text" class="field" placeholder="NomDeJeu#TAG" required />
          </label>
          <label class="flex flex-col gap-1.5 text-[13px] text-muted">
            Serveur
            <select v-model="form.platform" class="field">
              <option v-for="p in settings.data.value?.platforms" :key="p.value" :value="p.value">{{ p.label }}</option>
            </select>
          </label>
        </div>

        <div class="flex flex-col gap-2">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <label for="cle-api" class="text-[13px] text-muted">Clé API Riot</label>
            <span
              class="rounded-full border px-2.5 py-0.5 text-xs font-semibold"
              :class="keyBadge.ok ? 'border-accent text-accent' : 'border-loss text-loss'"
            >
              {{ keyBadge.text }}
            </span>
          </div>
          <div class="flex gap-2">
            <input
              id="cle-api"
              v-model="newKey"
              :type="showKey ? 'text' : 'password'"
              class="field min-w-0 flex-1 font-mono text-[13px]"
              :placeholder="settings.data.value?.key_hint ? `${settings.data.value.key_hint} (laisser vide pour la garder)` : 'RGAPI-…'"
              autocomplete="off"
              spellcheck="false"
            />
            <button type="button" class="btn-ghost" :disabled="!newKey" @click="showKey = !showKey">
              {{ showKey ? 'Masquer' : 'Afficher' }}
            </button>
          </div>
          <fieldset class="m-0 mt-1 flex flex-wrap gap-5 border-0 p-0">
            <legend class="mb-2 text-[13px] text-muted">Type de clé</legend>
            <label class="flex min-h-11 items-center gap-2">
              <input v-model="form.key_type" type="radio" value="dev" class="size-[18px] accent-accent" />
              Développement (24 h)
            </label>
            <label class="flex min-h-11 items-center gap-2">
              <input v-model="form.key_type" type="radio" value="personal" class="size-[18px] accent-accent" />
              Personnelle (permanente)
            </label>
          </fieldset>
        </div>

        <div class="flex flex-wrap items-center gap-2.5">
          <button type="submit" class="btn-primary" :disabled="save.isPending.value">Enregistrer</button>
          <button type="button" class="btn-ghost" :disabled="test.isPending.value" @click="test.mutate()">
            {{ test.isPending.value ? 'Test en cours…' : 'Tester la connexion' }}
          </button>
          <span v-if="save.isSuccess.value" class="text-[13px] text-accent" role="status">Enregistré.</span>
          <span v-if="save.error.value" class="text-[13px] text-loss" role="alert">{{ save.error.value.message }}</span>
        </div>
        <p
          v-if="test.data.value"
          class="m-0 text-[13px]"
          :class="test.data.value.ok ? 'text-accent' : 'text-loss'"
          role="status"
        >
          {{ test.data.value.message }}
        </p>
      </form>

      <form class="card flex flex-col gap-4 p-6" @submit.prevent="saveAndSync">
        <h2 class="card-title">Synchronisation</h2>
        <fieldset class="m-0 flex flex-wrap gap-5 border-0 p-0">
          <legend class="mb-2 text-[13px] text-muted">Files d'attente à récupérer</legend>
          <label v-for="q in settings.data.value?.queues_available" :key="q.value" class="flex min-h-11 items-center gap-2">
            <input v-model="form.queues" type="checkbox" :value="q.value" class="size-[18px] accent-accent" />
            {{ q.label }}
          </label>
        </fieldset>
        <label class="flex max-w-80 flex-col gap-1.5 text-[13px] text-muted">
          Historique à importer
          <select v-model="form.history" class="field">
            <option value="200">200 dernières parties</option>
            <option value="100">100 dernières parties</option>
            <option value="season">Toute la saison</option>
          </select>
        </label>

        <div class="flex flex-col gap-1">
          <label class="flex min-h-11 items-center gap-2">
            <input
              v-model="form.auto_sync"
              type="checkbox"
              class="size-[18px] accent-accent"
              :disabled="!settings.data.value || saveAutoSync.isPending.value"
              @change="saveAutoSync.mutate(form.auto_sync)"
            />
            Actualiser mes parties automatiquement à l'ouverture de l'appli
          </label>
          <p class="m-0 text-[13px] text-muted">
            Au plus une fois toutes les 30 minutes, seulement si la clé est valide et qu'aucun autre import ne tourne.
            <template v-if="lastSync">Dernière synchro réussie : {{ lastSync }}.</template>
          </p>
          <p v-if="saveAutoSync.error.value" class="m-0 text-[13px] text-loss" role="alert">
            {{ saveAutoSync.error.value.message }}
          </p>
        </div>

        <div v-if="progress" class="flex flex-col gap-2">
          <div class="flex justify-between text-[13px]">
            <span v-if="progress.status === 'running'">
              Import en cours<template v-if="progress.queue"> ({{ progress.queue }})</template> :
              {{ progress.done }} / {{ progress.total }} parties
            </span>
            <span v-else :class="progress.status === 'done' ? 'text-accent' : 'text-loss'">{{ progress.message }}</span>
            <span v-if="progress.status === 'running' && progress.remaining" class="text-muted">
              environ {{ progress.remaining }} min restantes
            </span>
          </div>
          <div v-if="progress.status !== 'skipped'" class="h-2 rounded bg-line">
            <div class="h-2 rounded bg-accent transition-all" :style="{ width: `${progress.status === 'running' ? progress.pct : 100}%` }" />
          </div>
        </div>

        <div>
          <button type="submit" class="btn-primary" :disabled="running || !form.queues.length">
            {{ running ? 'Synchronisation en cours…' : 'Enregistrer et synchroniser' }}
          </button>
        </div>
      </form>
    </div>

    <aside class="card flex min-w-0 flex-[1_1_340px] flex-col gap-4 p-6">
      <h2 class="card-title">Bon à savoir</h2>
      <div v-for="t in tips" :key="t.title" class="flex flex-col gap-1 border-t border-line pt-3.5">
        <div class="font-semibold">{{ t.title }}</div>
        <div class="leading-normal text-muted">{{ t.text }}</div>
      </div>
      <a href="https://developer.riotgames.com/" target="_blank" rel="noopener noreferrer" class="py-2.5 font-semibold !text-accent">
        Ouvrir le portail développeur Riot ↗
      </a>
    </aside>
  </section>
</template>
