// Shows either the live camera or the server's annotated MJPEG stream.
// The <video> stays mounted in both modes because frames are captured from it.
export default function CameraView({ videoRef, mode, processedSrc }) {
  return (
    <div className="viewer">
      <video
        ref={videoRef}
        playsInline
        muted
        autoPlay
        className={mode === 'camera' ? '' : 'hidden'}
        aria-label="Live camera preview"
      />
      {mode === 'processed' && processedSrc && (
        <img src={processedSrc} alt="Processed detection view" />
      )}
    </div>
  )
}
