import { useCallback, useRef, useState } from 'react'

// Rear-camera access and JPEG capture.
export function useCameraStream({ width = 640, height = 480 } = {}) {
  const videoRef = useRef(null)
  const canvasRef = useRef(null)
  const streamRef = useRef(null)
  const [active, setActive] = useState(false)
  const [error, setError] = useState(null)

  const start = useCallback(async () => {
    setError(null)
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      setError('Camera needs a secure (HTTPS) page. Open the https:// address shown by the dev server.')
      return false
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: width }, height: { ideal: height } },
        audio: false,
      })
      streamRef.current = stream
      const video = videoRef.current
      video.srcObject = stream
      await video.play()
      setActive(true)
      return true
    } catch (e) {
      setError(`Unable to access camera: ${e.message}`)
      return false
    }
  }, [width, height])

  const stop = useCallback(() => {
    streamRef.current?.getTracks().forEach((t) => t.stop())
    streamRef.current = null
    if (videoRef.current) videoRef.current.srcObject = null
    setActive(false)
  }, [])

  // Grab the current video frame as a JPEG Blob (null if no frame yet).
  const captureJpeg = useCallback(async (quality = 0.65) => {
    const video = videoRef.current
    if (!video || video.readyState < 2 || !video.videoWidth) return null
    let canvas = canvasRef.current
    if (!canvas) canvas = canvasRef.current = document.createElement('canvas')
    if (canvas.width !== video.videoWidth) canvas.width = video.videoWidth
    if (canvas.height !== video.videoHeight) canvas.height = video.videoHeight
    canvas.getContext('2d').drawImage(video, 0, 0)
    return new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', quality))
  }, [])

  return { videoRef, start, stop, active, error, captureJpeg }
}
