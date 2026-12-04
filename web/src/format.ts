/** French number formatting used everywhere in the UI. */

const MINUS = '−'

export function num(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '–'
  return value
    .toLocaleString('fr-FR', { minimumFractionDigits: digits, maximumFractionDigits: digits })
    .replace('-', MINUS)
}

export function signed(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined) return '–'
  const text = num(Math.abs(value), digits)
  if (Math.round(value * 10 ** digits) === 0) return text
  return (value > 0 ? '+' : MINUS) + text
}

export function percent(ratio: number | null | undefined): string {
  return ratio === null || ratio === undefined ? '–' : `${num(ratio * 100)} %`
}

export function thousands(value: number): string {
  return value >= 1_000 ? `${num(value / 1000, 1)} k` : num(value)
}

export function minutes(seconds: number): string {
  return `${Math.round(seconds / 60)} min`
}

export function clock(ms: number): string {
  const total = Math.floor(ms / 1000)
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`
}

export function timeAgo(epochMs: number, now = Date.now()): string {
  const minutesAgo = Math.max(0, Math.round((now - epochMs) / 60_000))
  if (minutesAgo < 60) return `il y a ${minutesAgo} min`
  const hours = Math.round(minutesAgo / 60)
  if (hours < 24) return `il y a ${hours} h`
  const days = Math.round(hours / 24)
  return days === 1 ? 'hier' : `il y a ${days} j`
}

/** Day and month of a game, e.g. « 3 déc. ». */
export function shortDate(epochMs: number): string {
  return new Date(epochMs).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })
}

export function timeUntil(epochMs: number, now = Date.now()): string | null {
  const diff = epochMs - now
  if (diff <= 0) return null
  const hours = Math.floor(diff / 3_600_000)
  return hours >= 1 ? `${hours} h` : `${Math.max(1, Math.round(diff / 60_000))} min`
}

const TIERS: Record<string, string> = {
  IRON: 'Fer', BRONZE: 'Bronze', SILVER: 'Argent', GOLD: 'Or', PLATINUM: 'Platine', EMERALD: 'Émeraude',
  DIAMOND: 'Diamant', MASTER: 'Maître', GRANDMASTER: 'Grand maître', CHALLENGER: 'Challenger',
}

export function rank(tier: string | null, division: string | null, lp: number | null): string {
  if (!tier) return 'Non classé'
  const apex = ['MASTER', 'GRANDMASTER', 'CHALLENGER'].includes(tier)
  return `${TIERS[tier] ?? tier}${apex || !division ? '' : ` ${division}`} · ${lp ?? 0} LP`
}

const LADDER = ['IRON', 'BRONZE', 'SILVER', 'GOLD', 'PLATINUM', 'EMERALD', 'DIAMOND']
const DIVISIONS = ['IV', 'III', 'II', 'I']

/** Short rank name of a rank-history score (see RankPoint.score): 1 200 → « Or IV », 2 800 → « Maître ». */
export function rankStep(score: number): string {
  const apexStart = LADDER.length * 400
  if (score >= apexStart) return TIERS.MASTER!
  const step = Math.max(0, Math.floor(score / 100))
  return `${TIERS[LADDER[Math.floor(step / 4)]!]} ${DIVISIONS[step % 4]}`
}

const CHAMPION_NAMES: Record<string, string> = {
  MonkeyKing: 'Wukong', DrMundo: 'Dr. Mundo', JarvanIV: 'Jarvan IV', Nunu: 'Nunu et Willump',
  KogMaw: "Kog'Maw", RekSai: "Rek'Sai", KSante: "K'Sante", Chogath: "Cho'Gath", Khazix: "Kha'Zix",
  Velkoz: "Vel'Koz", Kaisa: "Kai'Sa", Belveth: "Bel'Veth", Leblanc: 'LeBlanc', FiddleSticks: 'Fiddlesticks',
}

/** Riot's championName has no spaces ("TwistedFate"): make it readable. */
export function champion(name: string): string {
  return CHAMPION_NAMES[name] ?? name.replace(/([a-z])([A-Z])/g, '$1 $2')
}
