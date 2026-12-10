import { useEffect, useState } from 'react'

const TICK_INTERVAL_MS = 100

/** Track elapsed milliseconds while `active` is true, resetting cleanly on a new `startedAt`. */
export function useElapsedMs(active: boolean, startedAt?: number): number {
  const [sample, setSample] = useState<{ origin: number | undefined; elapsed: number }>({
    origin: startedAt,
    elapsed: 0,
  })

  useEffect(() => {
    if (!active) return
    const origin = startedAt ?? performance.now()
    const id = window.setInterval(() => {
      setSample({
        origin: startedAt,
        elapsed: Math.max(0, performance.now() - origin),
      })
    }, TICK_INTERVAL_MS)
    return () => window.clearInterval(id)
  }, [active, startedAt])

  return sample.origin === startedAt ? sample.elapsed : 0
}
