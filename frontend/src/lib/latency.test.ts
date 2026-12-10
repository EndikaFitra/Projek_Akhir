import { describe, expect, it } from 'vitest'

import { buildLatencyBreakdown, formatLatency, parseLatency } from '@/lib/latency'

describe('parseLatency', () => {
  it('extracts valid total, retrieval, and generation numbers including zero', () => {
    expect(parseLatency({ retrieval: 210, generation: 3400, total: 3650 })).toEqual({
      retrieval: 210,
      generation: 3400,
      total: 3650,
    })
    expect(parseLatency({ retrieval: 45, generation: 0, total: 46 })).toEqual({
      retrieval: 45,
      generation: 0,
      total: 46,
    })
    expect(parseLatency({ total: 120 })).toEqual({ total: 120 })
  })

  it('returns null for missing or invalid total and ignores invalid stage fields', () => {
    expect(parseLatency(null)).toBeNull()
    expect(parseLatency(undefined)).toBeNull()
    expect(parseLatency({})).toBeNull()
    expect(parseLatency({ total: '120' })).toBeNull()
    expect(parseLatency({ total: -5 })).toBeNull()
    expect(parseLatency({ total: Number.NaN })).toBeNull()
    expect(parseLatency({ total: 1200, retrieval: -1, generation: 'bad' })).toEqual({ total: 1200 })
  })
})

describe('formatLatency', () => {
  it('formats milliseconds, seconds, and minutes in Indonesian locale', () => {
    expect(formatLatency(0)).toBe('0 ms')
    expect(formatLatency(210)).toBe('210 ms')
    expect(formatLatency(1000)).toBe('1,0 dtk')
    expect(formatLatency(3650)).toBe('3,7 dtk')
    expect(formatLatency(64_200)).toBe('1 mnt 4,2 dtk')
  })

  it('promotes units cleanly at rounding boundaries and clamps negative/NaN values', () => {
    expect(formatLatency(999.6)).toBe('1,0 dtk')
    expect(formatLatency(59_960)).toBe('1 mnt 0,0 dtk')
    expect(formatLatency(-10)).toBe('0 ms')
    expect(formatLatency(Number.NaN)).toBe('0 ms')
  })
})

describe('buildLatencyBreakdown', () => {
  it('returns empty array when no stage detail exists', () => {
    expect(buildLatencyBreakdown({ total: 120 })).toEqual([])
  })

  it('builds retrieval, generation, and total rows without rewrite when single-turn', () => {
    expect(
      buildLatencyBreakdown({ retrieval: 210, generation: 3400, total: 3650 }, null),
    ).toEqual([
      { key: 'retrieval', label: 'Pencarian dokumen', ms: 210 },
      { key: 'generation', label: 'Penyusunan jawaban', ms: 3400 },
      { key: 'total', label: 'Total', ms: 3650 },
    ])
  })

  it('includes rewrite estimate only when rewrittenQuery exists, both stages exist, and residual >= 50 ms', () => {
    expect(
      buildLatencyBreakdown(
        { retrieval: 200, generation: 3400, total: 5000 },
        'Bagaimana prosedur cuti akademik?',
      ),
    ).toEqual([
      { key: 'rewrite', label: 'Penulisan ulang query', ms: 1400 },
      { key: 'retrieval', label: 'Pencarian dokumen', ms: 200 },
      { key: 'generation', label: 'Penyusunan jawaban', ms: 3400 },
      { key: 'total', label: 'Total', ms: 5000 },
    ])
    expect(
      buildLatencyBreakdown({ retrieval: 200, generation: 3400, total: 3630 }, 'query'),
    ).toHaveLength(3)
    expect(
      buildLatencyBreakdown({ retrieval: 300, total: 1200 }, 'prosedur cuti akademik'),
    ).toEqual([
      { key: 'retrieval', label: 'Pencarian dokumen', ms: 300 },
      { key: 'total', label: 'Total', ms: 1200 },
    ])
  })
})
