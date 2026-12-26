import { useCallback, useEffect, useState } from 'react'
import CameraView from '../features/camera/CameraView.jsx'
import { useCameraStream } from '../features/camera/useCameraStream.js'
import { useFrameStreamer } from '../features/camera/useFrameStreamer.js'
import ConnectionStatus from '../features/connection/ConnectionStatus.jsx'
import { useWebSocket } from '../features/connection/useWebSocket.js'
import { config } from '../services/config.js'
import { MSG, setAnnotate } from '../services/protocol.js'

const DIR_TEXT = { left: 'left', center: 'ahead', right: 'right' }

export default function HomePage() {
  const [sessionId, setSessionId] = useState(null)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const [view, setView] = useState('camera')

  const camera = useCameraStream(config.capture)
  const ws = useWebSocket(config.wsUrl, {
    onMessage: (msg) => handlers.onMessage(msg),
    onOpen: () => handlers.onOpen(),
  })
  const streamer = useFrameStreamer({
    captureJpeg: camera.captureJpeg,
    send: ws.send,
    socketRef: ws.socketRef,
    capture: config.capture,
  })

  const handlers = {
    onOpen: () => {
      ws.send(setAnnotate(view === 'processed'))
      streamer.start()
    },
    onMessage: (msg) => {
      switch (msg.type) {
        case MSG.SESSION:
          setSessionId(msg.session_id)
          break
        case MSG.DETECTIONS:
          streamer.ack(msg.client_frame_id)
          setResult(msg)
          break
        case MSG.ERROR:
          setError(`${msg.code}: ${msg.message}`)
          break
        default:
      }
    },
  }

  // Pause sending while the socket is down. onOpen starts it again after a reconnect.
  useEffect(() => {
    if (ws.status !== 'open' && streamer.running) streamer.stop()
  }, [ws.status, streamer])

  const start = useCallback(async () => {
    setError(null)
    if (await camera.start()) ws.connect()
  }, [camera, ws])

  const stop = useCallback(() => {
    streamer.stop()
    ws.disconnect()
    camera.stop()
    setResult(null)
    setSessionId(null)
  }, [streamer, ws, camera])

  const changeView = (v) => {
    setView(v)
    ws.send(setAnnotate(v === 'processed'))
  }

  const objects = result?.objects ?? []
  const processedSrc = sessionId ? `${config.apiBase}/api/stream/output/${sessionId}` : null

  return (
    <main className="page">
      <header>
        <h1>Spatial Assist</h1>
        <ConnectionStatus status={ws.status} />
      </header>

      <div className="toggle" role="tablist" aria-label="View">
        {['camera', 'processed'].map((v) => (
          <button key={v} role="tab" aria-selected={view === v}
                  className={view === v ? 'active' : ''} onClick={() => changeView(v)}>
            {v === 'camera' ? 'Camera' : 'Processed'}
          </button>
        ))}
      </div>

      <CameraView videoRef={camera.videoRef} mode={view} processedSrc={processedSrc} />

      {!camera.active ? (
        <button className="primary" onClick={start}>Start Assistant</button>
      ) : (
        <button className="primary stop" onClick={stop}>Stop Assistant</button>
      )}

      {(camera.error || error) && <p className="error" role="alert">{camera.error || error}</p>}

      {result && (
        <p className="stats">
          {result.processed_fps} FPS · detect {result.timing.detect_ms} ms · round trip {streamer.stats.rttMs} ms
          · dropped {result.dropped_frames}
        </p>
      )}

      <section aria-label="Objects in view">
        <h2>Objects in view</h2>
        {objects.length === 0 ? (
          <p className="empty">{camera.active ? 'No objects detected' : 'Not running'}</p>
        ) : (
          <ul className="objects">
            {objects.map((o, i) => (
              <li key={`${o.label}-${i}`} className={`obj ${o.proximity}`}>
                <strong>{o.label}</strong> · {DIR_TEXT[o.direction]} · {o.proximity}
                <span className="conf">{Math.round(o.confidence * 100)}%</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  )
}
