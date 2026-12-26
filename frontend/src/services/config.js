// Runtime configuration. Values come from VITE_* env vars or are derived from the page origin.

function defaultWsUrl() {
  const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
  return `${proto}://${window.location.host}/ws/stream`
}

export const config = {
  wsUrl: import.meta.env.VITE_BACKEND_WS_URL || defaultWsUrl(),
  apiBase: import.meta.env.VITE_BACKEND_API_URL || '',
  capture: {
    width: 640,
    height: 480,
    jpegQuality: 0.65,
    targetFps: 10,
    maxInFlight: 1, // frames sent but not yet answered; keeps latency low
    inFlightTimeoutMs: 2000, // stop waiting for a reply after this long
  },
}
