// Loading, error and empty states, in one look across the site.
export function Loading({ text = 'Loading…' }) {
  return <p className="status-line" role="status">{text}</p>
}

export function ErrorBox({ error, onRetry }) {
  if (!error) return null
  return (
    <div className="error-box" role="alert">
      <span>{error.message || String(error)}</span>
      {onRetry && <button type="button" className="clear-btn" onClick={onRetry}>Try again</button>}
    </div>
  )
}

export function EmptyState({ icon = '🔎', title, children }) {
  return (
    <div className="empty-state">
      <span>{icon}</span>
      <h3>{title}</h3>
      {children && <p>{children}</p>}
    </div>
  )
}
