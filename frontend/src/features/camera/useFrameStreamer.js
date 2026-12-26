import { useCallback, useEffect, useRef, useState } from 'react'
import { buildFramePacket } from '../../services/protocol.js'

// Sends camera frames at up to targetFps, with at most maxInFlight frames awaiting a reply.
// When the PC is slower than the camera, this slows sending down instead of filling queues.
export function useFrameStreamer({ captureJpeg, send, socketRef, capture }) {
  const [running, setRunning] = useState(false)
  const [stats, setStats] = useState({ rttMs: 0, sentFps: 0 })
  const state = useRef({ nextId: 1, inFlight: new Map(), timer: null, sentTimes: [] })

  const tick = useCallback(async () => {
    const s = state.current
    const now = performance.now()
    for (const [id, t] of s.inFlight) if (now - t > capture.inFlightTimeoutMs) s.inFlight.delete(id)

    const ws = socketRef.current
    const congested = ws && ws.bufferedAmount > 256 * 1024
    if (s.inFlight.size < capture.maxInFlight && !congested) {
      const blob = await captureJpeg(capture.jpegQuality)
      if (blob) {
        const id = s.nextId++ >>> 0
        if (send(await buildFramePacket(id, blob))) {
          s.inFlight.set(id, performance.now())
          s.sentTimes.push(now)
        }
      }
    }
    s.timer = setTimeout(tick, 1000 / capture.targetFps)
  }, [captureJpeg, send, socketRef, capture])

  const start = useCallback(() => {
    const s = state.current
    clearTimeout(s.timer)
    s.inFlight.clear()
    setRunning(true)
    tick()
  }, [tick])

  const stop = useCallback(() => {
    clearTimeout(state.current.timer)
    state.current.inFlight.clear()
    setRunning(false)
  }, [])

  // Call with each 'detections' message.
  const ack = useCallback((clientFrameId) => {
    const s = state.current
    const sentAt = s.inFlight.get(clientFrameId)
    if (sentAt === undefined) return
    s.inFlight.delete(clientFrameId)
    const now = performance.now()
    s.sentTimes = s.sentTimes.filter((t) => now - t < 2000)
    setStats({ rttMs: Math.round(now - sentAt), sentFps: +(s.sentTimes.length / 2).toFixed(1) })
  }, [])

  useEffect(() => () => clearTimeout(state.current.timer), [])

  return { running, start, stop, ack, stats }
}
