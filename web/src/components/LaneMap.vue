<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { LanePhase } from '@/api'
import { num } from '@/format'

const props = defineProps<{ phase: LanePhase }>()

// Game coordinates go from 0 to ~15 000 with the blue base bottom-left; SVG y grows downward.
const S = computed(() => props.phase.map_size)
const px = (x: number) => x
const py = (y: number) => S.value - y

const lastMinute = computed(() => props.phase.track.at(-1)?.minute ?? props.phase.minutes)
const minute = ref(lastMinute.value)
watch(lastMinute, (m) => (minute.value = m))

// Older minutes are paler, so the direction of the path reads without arrows.
const shade = (m: number) => 0.25 + 0.75 * (m / Math.max(1, lastMinute.value))

const segments = computed(() =>
  props.phase.track.slice(1).map((p, i) => {
    const a = props.phase.track[i]!
    return { key: p.minute, x1: px(a.x), y1: py(a.y), x2: px(p.x), y2: py(p.y), minute: p.minute }
  }),
)
const current = computed(() => props.phase.track.find((p) => p.minute === minute.value))
const deaths = computed(() => props.phase.deaths.filter((d) => d.x !== null && d.y !== null))
const shown = (m: number) => m <= minute.value

const WARD_COLORS: Record<string, string> = {
  YELLOW_TRINKET: 'var(--color-accent)',
  SIGHT_WARD: 'var(--color-win)',
  CONTROL_WARD: 'var(--color-text)',
  BLUE_TRINKET: 'var(--color-muted)',
}
const wardCounts = computed(() => {
  const counts = new Map<string, { label: string; type: string; n: number }>()
  for (const w of props.phase.wards) {
    const c = counts.get(w.type) ?? { label: w.label, type: w.type, n: 0 }
    c.n += 1
    counts.set(w.type, c)
  }
  return [...counts.values()]
})
const pct = (m: number) => `${(100 * m) / props.phase.minutes}%`
const mmss = (m: number) => `${Math.floor(m)}:${String(Math.round((m % 1) * 60)).padStart(2, '0')}`
</script>

<template>
  <div class="flex flex-wrap items-start gap-6">
    <svg
      :viewBox="`0 0 ${S} ${S}`"
      class="aspect-square w-full max-w-[420px] flex-[1_1_280px] rounded-lg"
      role="img"
      :aria-label="`Carte de la Faille : tes positions minute par minute de 0 à ${lastMinute} min et tes morts ; base bleue en bas à gauche`"
    >
      <!-- Simplified Summoner's Rift: bases, river, three lanes. -->
      <clipPath id="lane-map-clip"><rect :width="S" :height="S" rx="500" /></clipPath>
      <g clip-path="url(#lane-map-clip)">
        <rect :width="S" :height="S" fill="#111620" />
        <circle cx="0" :cy="S" r="3600" fill="var(--color-win)" opacity="0.14" />
        <circle :cx="S" cy="0" r="3600" fill="var(--color-loss)" opacity="0.14" />
      </g>
      <line
        x1="1600" y1="1600" :x2="S - 1600" :y2="S - 1600"
        stroke="var(--color-win)" stroke-opacity="0.1" stroke-width="1300" stroke-linecap="round"
      />
      <g fill="none" stroke="var(--color-line)" stroke-width="900" stroke-linejoin="round" stroke-linecap="round">
        <polyline points="1250,12000 1250,1250 12000,1250" />
        <polyline points="3000,13750 13750,13750 13750,3000" />
        <line x1="2800" y1="12200" x2="12200" y2="2800" />
      </g>
      <g font-size="560" fill="var(--color-muted)" font-family="Inter, sans-serif">
        <text x="2500" y="7400" text-anchor="middle" transform="rotate(-90 2500 7400)">Top</text>
        <text x="7500" y="12900" text-anchor="middle">Bot</text>
        <text x="8300" y="6200" text-anchor="middle" transform="rotate(-45 8300 6200)">Mid</text>
      </g>

      <!-- My path, minute by minute. -->
      <g stroke-linecap="round">
        <line
          v-for="s in segments"
          :key="s.key"
          :x1="s.x1" :y1="s.y1" :x2="s.x2" :y2="s.y2"
          stroke="var(--color-accent)"
          stroke-width="140"
          :opacity="shown(s.minute) ? shade(s.minute) : 0.08"
        />
      </g>
      <circle
        v-for="p in phase.track"
        :key="p.minute"
        :cx="px(p.x)" :cy="py(p.y)" r="190"
        fill="var(--color-accent)"
        :opacity="shown(p.minute) ? shade(p.minute) : 0.08"
      >
        <title>{{ `Minute ${p.minute} · ${p.zone}` }}</title>
      </circle>
      <circle
        v-if="current"
        :cx="px(current.x)" :cy="py(current.y)" r="420"
        fill="none" stroke="var(--color-text)" stroke-width="110"
      />

      <!-- My deaths before 15 min. -->
      <g
        v-for="(d, i) in deaths"
        :key="`d${i}`"
        :transform="`translate(${px(d.x!)} ${py(d.y!)})`"
        :opacity="shown(d.minute) ? 1 : 0.15"
        stroke="var(--color-loss)" stroke-width="170" stroke-linecap="round"
      >
        <title>{{ `Mort à ${mmss(d.minute)} · ${d.zone}` }}</title>
        <line x1="-330" y1="-330" x2="330" y2="330" />
        <line x1="-330" y1="330" x2="330" y2="-330" />
      </g>
    </svg>

    <div class="flex min-w-0 flex-[1_1_260px] flex-col gap-4">
      <label class="flex flex-col gap-2">
        <span class="flex items-baseline justify-between text-sm">
          <span class="font-semibold">Minute {{ minute }}</span>
          <span class="text-muted">{{ current?.zone ?? 'position inconnue' }}</span>
        </span>
        <input v-model.number="minute" type="range" min="0" :max="lastMinute" step="1" class="accent-accent" />
      </label>

      <div>
        <div class="mb-1.5 flex items-baseline justify-between text-xs text-muted">
          <span>Wards posées et morts, 0–{{ phase.minutes }} min</span>
          <span>{{ num(phase.wards.length) }} ward{{ phase.wards.length > 1 ? 's' : '' }}</span>
        </div>
        <div class="relative h-8 rounded-md bg-bg" role="img" :aria-label="`${phase.wards.length} wards posées et ${phase.deaths.length} morts avant ${phase.minutes} minutes`">
          <span
            v-for="(w, i) in phase.wards"
            :key="`w${i}`"
            class="absolute top-1.5 h-5 w-[3px] -translate-x-1/2 rounded-sm"
            :style="{ left: pct(w.minute), background: WARD_COLORS[w.type] }"
            :title="`${w.label} à ${mmss(w.minute)}`"
          />
          <span
            v-for="(d, i) in phase.deaths"
            :key="`dt${i}`"
            class="absolute top-0 -translate-x-1/2 text-sm font-bold leading-8 text-loss"
            :style="{ left: pct(d.minute) }"
            :title="`Mort à ${mmss(d.minute)}`"
          >×</span>
          <span class="absolute inset-y-0 w-px bg-text/60" :style="{ left: pct(minute) }" />
        </div>
        <div class="mt-1 flex justify-between text-[11px] text-muted"><span>0</span><span>5</span><span>10</span><span>15</span></div>
      </div>

      <ul class="m-0 flex list-none flex-col gap-1.5 p-0 text-xs text-muted">
        <li class="flex items-center gap-2"><span class="h-2.5 w-2.5 rounded-full bg-accent" />Ta position à chaque minute (plus pâle = plus tôt)</li>
        <li class="flex items-center gap-2"><span class="w-2.5 text-center font-bold text-loss">×</span>Tes morts avant 15 min</li>
        <li v-for="c in wardCounts" :key="c.type" class="flex items-center gap-2">
          <span class="h-2.5 w-[3px] rounded-sm" :style="{ background: WARD_COLORS[c.type] }" />{{ c.label }} : {{ num(c.n) }}
        </li>
      </ul>
      <p class="m-0 text-xs leading-normal text-muted">
        Riot ne donne pas la position des wards : seul le moment où tu les poses est connu, d'où la frise plutôt que la carte.
      </p>
    </div>
  </div>
</template>
