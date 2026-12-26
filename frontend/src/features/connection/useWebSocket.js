import { useCallback, useEffect, useRef, useState } from 'react'

// status: 'idle' | 'connecting' | 'open' | 'reconnecting' | 'closed'
export function useWebSocket(url, { onMessage, onOpen } = {}) {
  const wsRef = useRef(null)
  const wantedRef = useRef(false)
  const retryRef = useRef({ attempt: 0, timer: null })
  const handlers = useRef({ onMessage, onOpen })
  handlers.current = { onMessage, onOpen }
  const [status, setStatus] = useState('idle')

  const open = useCallback(() => {
    const ws = new WebSocket(url)
    ws.binaryType = 'arraybuffer'
    wsRef.current = ws
    setStatus(retryRef.current.attempt ? 'reconnecting' : 'connecting')

    ws.onopen = () => {
      retryRef.current.attempt = 0
      setStatus('open')
      handlers.current.onOpen?.()
    }
    ws.onmessage = (ev) => {
      if (typeof ev.data !== 'string') return
      try {
        handlers.current.onMessage?.(JSON.parse(ev.data))
      } catch (e) {
        console.warn('Bad message from server', e)
      }
    }
    ws.onclose = () => {
      wsRef.current = null
      if (!wantedRef.current) return setStatus('closed')
      // exponential backoff: 0.5s, 1s, 2s … capped at 5s
      const r = retryRef.current
      const delay = Math.min(5000, 500 * 2 ** r.attempt++)
      setStatus('reconnecting')
      r.timer = setTimeout(open, delay)
    }
  }, [url])

  const connect = useCallback(() => {
    wantedRef.current = true
    if (!wsRef.current) open()
  }, [open])

  const disconnect = useCallback(() => {
    wantedRef.current = false
    clearTimeout(retryRef.current.timer)
    retryRef.current.attempt = 0
    wsRef.current?.close()
    wsRef.current = null
    setStatus('closed')
  }, [])

  const send = useCallback((data) => {
    const ws = wsRef.current
    if (ws?.readyState !== WebSocket.OPEN) return false
    ws.send(data)
    return true
  }, [])

  // On unmount: close without touching state (StrictMode runs this once on mount in dev).
  useEffect(() => () => {
    wantedRef.current = false
    clearTimeout(retryRef.current.timer)
    wsRef.current?.close()
  }, [])

  return { status, connect, disconnect, send, socketRef: wsRef }
}
