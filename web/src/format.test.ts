import { describe, expect, it } from 'vitest'
import { champion, clock, num, percent, rank, rankStep, signed, thousands, timeAgo } from './format'

describe('French formatting', () => {
  it('uses a comma and a real minus sign', () => {
    expect(num(6.4, 1)).toBe('6,4')
    expect(signed(-320)).toBe('−320')
    expect(signed(540)).toBe('+540')
    expect(signed(0)).toBe('0')
    expect(num(null)).toBe('–')
  })

  it('formats percents, thousands and clocks', () => {
    expect(percent(0.55)).toBe('55 %')
    expect(thousands(21400)).toBe('21,4 k')
    expect(clock(460_000)).toBe('7:40')
  })

  it('formats rank, champion names and relative times', () => {
    expect(rank('GOLD', 'II', 54)).toBe('Or II · 54 LP')
    expect(rank('MASTER', 'I', 120)).toBe('Maître · 120 LP')
    expect(rank(null, null, null)).toBe('Non classé')
    expect(rankStep(1200)).toBe('Or IV')
    expect(rankStep(1599)).toBe('Or I')
    expect(rankStep(2800)).toBe('Maître')
    expect(champion('TwistedFate')).toBe('Twisted Fate')
    expect(champion('MonkeyKing')).toBe('Wukong')
    expect(timeAgo(0, 2 * 3_600_000)).toBe('il y a 2 h')
  })
})
