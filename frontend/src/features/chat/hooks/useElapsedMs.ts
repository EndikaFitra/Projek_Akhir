import { useEffect, useState } from 'react'

const TICK_INTERVAL_MS = 100

function computeElapsed(origin: number): number {
  return Math.max(0, performance.now() - origin)
}

/** Track elapsed milliseconds while `active` is true, preserving past `startedAt` on mount. */
export function useElapsedMs(active: boolean, startedAt?: number): number {
  const [sample, setSample] = useState<{ origin: number | undefined; elapsed: number }>(() => ({
    origin: startedAt,
    elapsed: active && startedAt !== undefined ? computeElapsed(startedAt) : 0,
  }))

  useEffect(() => {
    if (!active) return
    const origin = startedAt ?? performance.now()
    const tick = () => {
      setSample({
        origin: startedAt,
        elapsed: computeElapsed(origin),
      })
    }
    const immediateId = startedAt !== undefined ? window.setTimeout(tick, 0) : undefined
    const intervalId = window.setInterval(tick, TICK_INTERVAL_MS)
    return () => {
      if (immediateId !== undefined) window.clearTimeout(immediateId)
      window.clearInterval(intervalId)
    }
  }, [active, startedAt])

  return sample.origin === startedAt ? sample.elapsed : 0
}
