// Item purchases and builds (issue #14). Kept apart from api.ts so that file changes little.
import { request } from '@/api'

export type ItemKind = 'core' | 'boots' | 'consumable' | 'other'

export interface Purchase {
  timestamp_ms: number
  item_id: number
  gold: number | null
  name: string
  kind: ItemKind
}

export interface ShopVisit {
  timestamp_ms: number
  gold: number
  first_back: boolean
  items: Purchase[]
}

export interface MatchPurchases {
  match_id: string
  visits: ShopVisit[]
  first_back: { timestamp_ms: number; gold: number; items: number[] } | null
  core: { item_id: number; name: string; timestamp_ms: number }[]
  completed_15: boolean
  rules: { first_back_after_s: number; group_gap_s: number }
}

export interface SlotItem {
  item_id: number
  name: string
  games: number
  share: number
  minute: number | null
}

export interface BuildSide {
  games: number
  first_back: { games: number; minute: number | null; gold: number | null }
  completed_15: { games: number; count: number; rate: number | null }
  core_slots: { slot: number; games: number; items: SlotItem[] }[]
}

export interface Builds {
  role: string
  champion: string | null
  champions: { value: string; mine: number; platinum: number }[]
  missing_purchases: number
  rules: { first_back_after_s: number; group_gap_s: number; core_min_gold: number; completed_by_min: number }
  mine: BuildSide
  platinum: BuildSide
}

export const buildsApi = {
  matchPurchases: (id: string) => request<MatchPurchases>(`/matches/${encodeURIComponent(id)}/purchases`),
  builds: (role: string, champion: string | null) => {
    const q = new URLSearchParams({ role })
    if (champion) q.set('champion', champion)
    return request<Builds>(`/builds?${q}`)
  },
}
