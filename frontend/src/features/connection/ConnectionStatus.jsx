const LABELS = {
  idle: 'Ready',
  connecting: 'Connecting…',
  open: 'Connected',
  reconnecting: 'Reconnecting…',
  closed: 'Stopped',
}

export default function ConnectionStatus({ status }) {
  return (
    <div className="status" role="status" aria-live="polite">
      <span className={`dot dot-${status}`} aria-hidden="true" />
      <span>{LABELS[status] ?? status}</span>
    </div>
  )
}
