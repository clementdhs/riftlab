/** Typed client for the FastAPI backend (/api). */

export type Period = '20' | '50' | 'season'

export interface Me {
  riot_id: string
  tier: string | null
  division: string | null
  lp: number | null
  main_role: string | null
  main_role_value: string | null
  roles: { value: string; label: string; games: number }[]
  /** Queues of my games (420 solo/duo, 440 flex), for the queue filters. */
  queues: { value: number; label: string; games: number }[]
}

export interface RecentMatch {
  match_id: string
  champion: string
  role: string | null
  win: boolean
  kills: number
  deaths: number
  assists: number
  cs_per_min: number
  gold_diff_15: number | null
  duration_s: number
  game_start: number
  queue_id: number
  queue: string
}

export type MatchResult = 'win' | 'loss'

export interface HistoryFilters {
  champion: string | null
  result: MatchResult | null
  queue: number | null
}

export interface History {
  games: number
  wins: number
  losses: number
  matches: RecentMatch[]
  champions: { value: string; games: number }[]
  queues: { value: number; label: string; games: number }[]
}

export interface ChampionStats {
  champion: string
  games: number
  wins: number
  winrate: number | null
  kills: number | null
  deaths: number | null
  assists: number | null
  kda: number | null
  cs_per_min: number | null
  gold_diff_15: number | null
  low_sample: boolean
}

export interface Champions {
  games: number
  min_games: number
  matchup_min_games: number
  champions: ChampionStats[]
  best_matchups: ChampionStats[]
  worst_matchups: ChampionStats[]
  unranked_matchups: number
}

export interface BenchmarkStat {
  me: number | null
  ref: number | null
  diff: number | null
}

export interface Benchmark {
  tier: string
  role: string
  ref_players: number
  minutes: {
    minute: number
    my_games: number
    ref_games: number
    cs: BenchmarkStat
    gold: BenchmarkStat
    level: BenchmarkStat
  }[]
}

export interface Dashboard {
  games: number
  kpis: {
    wins: number
    losses: number
    winrate: number | null
    cs_per_min: number | null
    gold_diff_15: number | null
    deaths_pre15: number | null
  }
  recent: RecentMatch[]
  deaths_map: {
    grid: number[][]
    total: number
    hotspot: { zone: string; count: number; from_min: number; to_min: number } | null
  }
  benchmark: Benchmark
}

export interface ChampionBenchmarkRow {
  champion: string
  my_games: number
  ref_games: number
  my_low_sample: boolean
  ref_low_sample: boolean
  minutes: { minute: number; cs: BenchmarkStat; gold: BenchmarkStat; level: BenchmarkStat }[]
}

export interface WardStat {
  me: number | null
  ref: number | null
  diff: number | null
}

export interface WardBenchmark {
  tier: string
  role: string
  ref_players: number
  my_games: number
  ref_games: number
  min_games: number
  low_sample: boolean
  placed: WardStat
  by_type: (WardStat & { type: string })[]
  killed: WardStat
  pace: { minute: number; me: number | null; ref: number | null }[]
}

export interface ChampionBenchmark {
  tier: string
  role: string
  ref_players: number
  min_games: number
  ref_min_games: number
  champions: ChampionBenchmarkRow[]
}

export interface VersusRow {
  label: string
  me: number | null
  opp: number | null
  verdict: 'good' | 'bad' | 'neutral'
  unit: string
}

export interface MatchDetail {
  match_id: string
  queue: string
  game_start: number
  duration_s: number
  is_remake: boolean
  patch: string | null
  champion: string
  role: string | null
  win: boolean
  opponent: { champion: string; riot_id: string | null } | null
  stats: {
    kills: number
    deaths: number
    assists: number
    cs_per_min: number
    vision_score: number
    damage_champs: number
  }
  gold_curve: { minute: number; diff: number }[]
  my_deaths: { minute: number; x: number | null; y: number | null }[]
  moments: { time_ms: number; kind: 'good' | 'bad'; title: string; text: string; objective: string | null }[]
  versus: VersusRow[]
  lane_phase: LanePhase
  /** Two or three French sentences about the game (issue #19); one for a remake. */
  summary: string[]
}

export interface LanePhase {
  minutes: number
  map_size: number
  track: { minute: number; x: number; y: number; zone: string }[]
  deaths: { minute: number; x: number | null; y: number | null; zone: string }[]
  /** Riot gives no position for wards: only when they were placed. */
  wards: { minute: number; type: string; label: string }[]
}

export interface Settings {
  riot_id: string
  platform: string
  platforms: { value: string; label: string }[]
  key_hint: string | null
  key_type: 'dev' | 'personal'
  key_saved_at: string | null
  key_expires_at: string | null
  queues_available: { value: number; label: string }[]
  queues: number[]
  history: '100' | '200' | 'season'
  auto_sync: boolean
  last_sync_at: string | null
}

export interface SettingsIn {
  riot_id: string
  platform: string
  key_type: 'dev' | 'personal'
  queues: number[]
  history: '100' | '200' | 'season'
  auto_sync: boolean
  api_key?: string
}

export interface SyncState {
  /** skipped: the automatic sync at startup did not run (no key, expired key, other import). */
  status: 'idle' | 'running' | 'done' | 'error' | 'skipped'
  auto: boolean
  queue: string | null
  done: number
  total: number
  new: number
  message: string | null
  started_at: string | null
  finished_at: string | null
}

export interface MlFactor {
  feature: string
  label: string
  importance: number // share of the total, 0..1
  direction: 'win' | 'loss' // what a higher value does
  unexpected: boolean
}

export interface LossType {
  name: string
  advice: string
  count: number
  share: number
  profile: { feature: string; label: string; value: number; my_mean: number; behind: number }[]
}

export interface MlValidation {
  tested: number
  accuracy: number
  lightgbm_accuracy: number
  baseline_accuracy: number
  folds: { train: number; test: number }[]
}

// Same model trained on the Platinum reference players' games of one role.
export interface MlReferenceModel {
  role: string
  n_games: number
  n_wins: number
  n_players: number
  small_sample: boolean
  validation: MlValidation
  factors: MlFactor[]
}

export interface MlRun {
  trained_at: string
  model: string
  n_games: number
  n_wins: number
  roles: Record<string, number>
  /** Games per queue ("420" solo/duo, "440" flex); missing in runs saved before issue #8. */
  queues?: Record<string, number>
  small_sample: boolean
  validation: MlValidation
  factors: MlFactor[]
  platinum?: MlReferenceModel | null // absent in runs saved before issue #1
  simulator: {
    deaths: number[]
    cs: number[]
    win_rate: number[][]
    my_mean: { deaths_pre15: number; cs_at_15: number }
  }
  loss_types: LossType[]
}

export interface WinPoint {
  minute: number
  p: number
}

export interface WinCurve {
  curve: WinPoint[]
  model: {
    train_games: number
    test_games: number
    test: { minute: number; games: number; accuracy: number }[]
    my_games: { minute: number; games: number; accuracy: number }[]
  } | null
}

export interface CostlyDeath {
  match_id: string
  game_start: number
  champion: string
  role: string | null
  time_ms: number
  minute_before: number
  minute_after: number
  zone: string
  p_before: number
  p_after: number
  cost: number
  deaths: number
}

export interface CostlyDeaths {
  deaths: CostlyDeath[]
  counted: number
  avg_cost: number | null
  model: boolean
}

export interface WeekLossType {
  name: string
  advice: string
  count: number
}

export interface WeekSummary {
  label: string
  start: number
  end: number
  games: number
  wins: number
  winrate: number | null
  role_games: number
  losses: { types: WeekLossType[]; top: WeekLossType | null; unclassified: number }
}

export interface WeekStat {
  key: string
  label: string
  better: 'high' | 'low'
  digits: number
  current: number | null
  previous: number | null
  diff: number | null
  threshold: number | null
  verdict: 'better' | 'worse' | 'stable' | 'unknown'
}

export interface WeekReport {
  weeks: [WeekSummary, WeekSummary]
  stats: WeekStat[]
  enough: boolean
  min_games: number
  loss_types_available: boolean
}

/** One saved rank (issue #17): after a sync, per ranked queue. */
export interface RankPoint {
  recorded_at: string
  tier: string
  division: string | null
  lp: number
  wins: number | null
  losses: number | null
  /** 100 per division, 400 per tier, Iron IV 0 LP = 0 (Master and above: 2 800 + LP). */
  score: number
}

export interface RankQueue {
  queue_id: number
  label: string
  points: RankPoint[]
  current: RankPoint
  /** Score change from the first point to the last. */
  change: number
}

export interface RankHistory {
  queues: RankQueue[]
}

export interface MlState {
  run: MlRun | null
  min_games: number
  warn_games: number
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message)
  }
}

export type GoalDirection = 'at_least' | 'at_most'

export interface GoalIn {
  stat: string
  direction: GoalDirection
  target: number
  role: string | null
}

export interface Goal extends GoalIn {
  id: number
  label: string
  digits: number
  points: { match_id: string; game_start: number; champion: string; value: number; rolling: number; reached: boolean }[]
  check: { games: number; mean: number | null; hits: number; reached: boolean }
}

export interface Goals {
  goals: Goal[]
  stats: { key: string; label: string; direction: GoalDirection; digits: number }[]
  max_goals: number
  rolling_window: number
  check_games: number
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!response.ok) {
    let message = `Erreur ${response.status}`
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') message = body.detail
      else if (Array.isArray(body.detail)) message = 'Valeurs invalides.'
    } catch {
      /* no JSON body */
    }
    throw new ApiError(message, response.status)
  }
  return response.json() as Promise<T>
}

export interface CounterpickSource {
  games: number
  wins: number
  winrate: number | null
  gold_diff_15: number | null
  /** Games with a gold figure at 15 min (shorter games have none). */
  gold_games: number
}

export interface CounterpickRow {
  champion: string
  my_games_on_champion: number
  my_winrate_on_champion: number | null
  mine: CounterpickSource
  platinum: CounterpickSource
  games: number
  /** Pooled win rate pulled toward 50 % by prior_games games (ranked rows only). */
  score?: number
  gold_diff_15?: number | null
  gold_games?: number
}

export interface Counterpick {
  role: string
  opponent: string | null
  opponents: { value: string; mine: number; platinum: number }[]
  prior_games: number
  ranked: CounterpickRow[]
  no_data: CounterpickRow[]
}

/** Most frequent value among `games` games that have one (`count` of them). */
export interface SkillFrequent {
  value: string | null
  count: number
  games: number
}

export interface SkillSummary {
  games: number
  /** Max order of Q, W, E, e.g. "Q > E > W". */
  order: SkillFrequent
  /** Skills of the first three points, e.g. "Q W E". */
  opening: SkillFrequent
  level6_min: number | null
  level6_games: number
}

export interface SkillOrders {
  role: string
  tier: string
  champions: { champion: string; mine: SkillSummary; platinum: SkillSummary }[]
  /** My games in the role imported before skill data existed (until a rebuild). */
  missing_games: number
}

export interface DuoStats {
  games: number
  wins: number
  winrate: number | null
  gold_diff_15: number | null
  cs_at_15: number | null
  xp_diff_10: number | null
  deaths_pre15: number | null
  kill_diff_15: number | null
  /** Games that lasted 15 min (the 15-minute means rest on them). */
  games_15: number
  low_sample: boolean
}

export interface Duos {
  games: number
  overall: DuoStats
  min_games: number
  with_support: (DuoStats & { support: string })[]
  against: (DuoStats & { adc: string; support: string })[]
  unknown_support: number
  unknown_enemy: number
}

/** Query string from the filters that are set (null and '' are left out). */
function qs(params: Record<string, string | number | null>): string {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== null && v !== '') q.set(k, String(v))
  const s = q.toString()
  return s ? `?${s}` : ''
}

export const api = {
  me: () => request<Me>('/me'),
  dashboard: (period: Period, role: string | null, queue: number | null = null) =>
    request<Dashboard>(`/dashboard${qs({ period, role, queue })}`),
  history: (f: HistoryFilters) => {
    const q = new URLSearchParams()
    if (f.champion) q.set('champion', f.champion)
    if (f.result) q.set('result', f.result)
    if (f.queue !== null) q.set('queue', String(f.queue))
    return request<History>(`/matches?${q}`)
  },
  champions: (role: string | null, queue: number | null = null) =>
    request<Champions>(`/champions${qs({ role, queue })}`),
  wards: (period: Period, role: string | null) =>
    request<WardBenchmark>(`/wards?period=${period}${role ? `&role=${encodeURIComponent(role)}` : ''}`),
  duos: (queue: number | null) => request<Duos>(`/duos${qs({ queue })}`),
  counterpick: (role: string, opponent: string | null) =>
    request<Counterpick>(`/counterpick${qs({ role, opponent })}`),
  skillOrder: (role: string) => request<SkillOrders>(`/skill-order${qs({ role })}`),
  championBenchmark: (role: string) =>
    request<ChampionBenchmark>(`/champions/benchmark?role=${encodeURIComponent(role)}`),
  match: (id: string) => request<MatchDetail>(`/matches/${encodeURIComponent(id)}`),
  settings: () => request<Settings>('/settings'),
  saveSettings: (body: SettingsIn) => request<Settings>('/settings', { method: 'PUT', body: JSON.stringify(body) }),
  testConnection: () => request<{ ok: boolean; message: string }>('/settings/test', { method: 'POST' }),
  startSync: () => request<SyncState>('/sync', { method: 'POST' }),
  winCurve: (id: string) => request<WinCurve>(`/matches/${encodeURIComponent(id)}/win-curve`),
  costlyDeaths: () => request<CostlyDeaths>('/deaths/costly?limit=10'),
  week: () => request<WeekReport>('/week'),
  rank: () => request<RankHistory>('/rank'),
  ml: () => request<MlState>('/ml'),
  trainMl: () => request<MlState>('/ml/train', { method: 'POST' }),
  syncStatus: () => request<SyncState>('/sync/status'),
  goals: (role: string | null, queue: number | null = null) => request<Goals>(`/goals${qs({ role, queue })}`),
  createGoal: (body: GoalIn) => request<{ id: number }>('/goals', { method: 'POST', body: JSON.stringify(body) }),
  updateGoal: (id: number, body: GoalIn) =>
    request<{ id: number }>(`/goals/${id}`, { method: 'PUT', body: JSON.stringify(body) }),
  deleteGoal: (id: number) => request<{ id: number }>(`/goals/${id}`, { method: 'DELETE' }),
}
