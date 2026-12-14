import { useCallback, useEffect, useRef, useState } from 'react'

import { streamMessage, type StreamCallbacks } from '@/features/chat/api'

export interface ChatStreamResult {
  aborted: boolean
}

/** Drive one SSE answer with an abortable controller. */
export function useChatStream() {
  const [streaming, setStreaming] = useState(false)
  const controllerRef = useRef<AbortController | null>(null)

  useEffect(() => {
    return () => {
      controllerRef.current?.abort()
      controllerRef.current = null
    }
  }, [])

  const start = useCallback(
    async (
      sessionId: string,
      content: string,
      callbacks: StreamCallbacks,
    ): Promise<ChatStreamResult> => {
      controllerRef.current?.abort()
      const controller = new AbortController()
      controllerRef.current = controller
      setStreaming(true)
      try {
        await streamMessage(sessionId, content, controller.signal, callbacks)
        return { aborted: controller.signal.aborted }
      } finally {
        if (controllerRef.current === controller) {
          controllerRef.current = null
          setStreaming(false)
        }
      }
    },
    [],
  )

  const stop = useCallback(() => {
    controllerRef.current?.abort()
  }, [])

  return { streaming, start, stop }
}
