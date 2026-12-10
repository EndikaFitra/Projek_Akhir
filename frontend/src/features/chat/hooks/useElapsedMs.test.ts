import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useElapsedMs } from '@/features/chat/hooks/useElapsedMs'

describe('useElapsedMs', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('ticks every 100ms while active and stops when deactivated', () => {
    const start = performance.now()
    const { result, rerender } = renderHook(
      ({ active, startedAt }) => useElapsedMs(active, startedAt),
      { initialProps: { active: true, startedAt: start } },
    )

    expect(result.current).toBe(0)
    act(() => {
      vi.advanceTimersByTime(350)
    })
    expect(result.current).toBeGreaterThanOrEqual(300)

    const frozen = result.current
    rerender({ active: false, startedAt: start })
    act(() => {
      vi.advanceTimersByTime(500)
    })
    expect(result.current).toBe(frozen)
  })

  it('resets elapsed time when startedAt changes and clears interval on unmount', () => {
    const clearSpy = vi.spyOn(window, 'clearInterval')
    const start1 = performance.now()
    const { result, rerender, unmount } = renderHook(
      ({ active, startedAt }) => useElapsedMs(active, startedAt),
      { initialProps: { active: true, startedAt: start1 } },
    )

    act(() => {
      vi.advanceTimersByTime(1200)
    })
    expect(result.current).toBeGreaterThanOrEqual(1200)

    const start2 = performance.now()
    rerender({ active: true, startedAt: start2 })
    expect(result.current).toBe(0)

    act(() => {
      vi.advanceTimersByTime(350)
    })
    expect(result.current).toBeGreaterThanOrEqual(300)
    expect(result.current).toBeLessThan(1000)

    unmount()
    expect(clearSpy).toHaveBeenCalled()
    clearSpy.mockRestore()
  })

  it('initializes immediately from a past startedAt without flashing 0', () => {
    act(() => {
      vi.advanceTimersByTime(2000)
    })
    const pastStart = performance.now() - 1800
    const { result } = renderHook(() => useElapsedMs(true, pastStart))

    expect(result.current).toBeGreaterThanOrEqual(1800)
  })
})
