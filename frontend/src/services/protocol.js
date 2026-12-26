// WebSocket protocol. Must match backend/app/core/schemas.py and contracts/ws/.
export const PROTOCOL_VERSION = 1

export const MSG = {
  SESSION: 'session',
  DETECTIONS: 'detections',
  PONG: 'pong',
  ERROR: 'error',
}

// Binary frame packet: [uint32 big-endian client_frame_id][JPEG bytes]
export async function buildFramePacket(clientFrameId, jpegBlob) {
  const jpeg = new Uint8Array(await jpegBlob.arrayBuffer())
  const packet = new Uint8Array(4 + jpeg.length)
  new DataView(packet.buffer).setUint32(0, clientFrameId >>> 0, false)
  packet.set(jpeg, 4)
  return packet.buffer
}

export const ping = () => JSON.stringify({ type: 'ping', client_time_ms: Date.now() })
export const setAnnotate = (on) => JSON.stringify({ type: 'config', annotate: !!on })
