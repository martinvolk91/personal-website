import { Spinner } from '../components/PhotoFrame'

export function LoadingScreen() {
  return (
    <div className="screen status-screen">
      <h1>Autoquiz</h1>
      <Spinner label="Fragen werden geladen …" />
    </div>
  )
}

export function ErrorScreen({ message, detail }: { message: string; detail?: string }) {
  return (
    <div className="screen status-screen" role="alert">
      <h1>Autoquiz</h1>
      <div className="card error-card">
        <h2>Der Fragenkatalog konnte nicht geladen werden.</h2>
        <p>{message}</p>
        <p className="muted small">Prüf deine Internetverbindung und versuch es noch einmal.</p>
        {detail && (
          <details className="muted small">
            <summary>Technische Details</summary>
            <code>{detail}</code>
          </details>
        )}
        <button type="button" className="button button-primary" onClick={() => window.location.reload()}>
          Neu laden
        </button>
      </div>
    </div>
  )
}
