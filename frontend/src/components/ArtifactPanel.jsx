import {
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Database,
  ExternalLink,
  Hash,
  Layers,
  Plug,
  Table2,
} from 'lucide-react'
import { useMemo } from 'react'
import { useVyapari } from '../context/VyapariContext'

function ArtifactIcon({ type }) {
  if (type === 'metric') return <Hash size={15} />
  if (type === 'bar') return <BarChart3 size={15} />
  if (type === 'table') return <Table2 size={15} />
  if (type === 'changes') return <CheckCircle2 size={15} />
  if (type === 'connect_prompt' || type === 'connector_result' || type === 'connector_search') {
    return <Plug size={15} />
  }
  return <Layers size={15} />
}

function ArtifactBody({ artifact, onConnect }) {
  if (artifact.type === 'metric') {
    return (
      <div className="metric-display">
        <div className="metric-value tabular-nums">{artifact.value}</div>
        <div className="metric-label">{artifact.label}</div>
      </div>
    )
  }

  if (artifact.type === 'bar') {
    const max = Math.max(...(artifact.values || [1]), 1)
    return (
      <div className="bar-list">
        {(artifact.labels || []).map((label, idx) => {
          const val = Number(artifact.values?.[idx] ?? 0)
          const pct = Math.max(4, Math.round((val / max) * 100))
          return (
            <div key={`${label}-${idx}`} className="bar-row">
              <div className="bar-row-meta">
                <span>{label}</span>
                <span className="tabular-nums">{val}</span>
              </div>
              <div className="bar-track">
                <div className="bar-fill" style={{ width: `${pct}%` }} />
              </div>
            </div>
          )
        })}
      </div>
    )
  }

  if (artifact.type === 'table') {
    return (
      <div style={{ overflowX: 'auto' }}>
        <table className="ledger-table">
          <thead>
            <tr>
              {(artifact.columns || []).map((col) => (
                <th key={col}>{col}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(artifact.rows || []).map((row, rIdx) => (
              <tr key={rIdx}>
                {row.map((cell, cIdx) => (
                  <td key={cIdx} className={typeof cell === 'number' ? 'tabular-nums' : ''}>
                    {cell === null || cell === undefined ? '—' : String(cell)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    )
  }

  if (artifact.type === 'changes') {
    return (
      <div className="changes-list">
        {(artifact.items || []).map((item, idx) => (
          <div key={idx} className="change-row">
            <div>
              <strong>{item.item}</strong>
              <span style={{ color: 'var(--text-muted)', marginLeft: 8, fontSize: 12 }}>
                {item.what}
              </span>
            </div>
            <div className="tabular-nums" style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
              {item.before !== undefined && (
                <>
                  <span>{item.before}</span>
                  <ArrowRight size={13} />
                </>
              )}
              <strong>
                {item.after} {item.unit || ''}
              </strong>
            </div>
          </div>
        ))}
      </div>
    )
  }

  if (artifact.type === 'connect_prompt') {
    return (
      <div style={{ padding: 18, display: 'flex', flexDirection: 'column', gap: 12 }}>
        <p style={{ margin: 0, fontSize: 13.5, color: 'var(--text-secondary)', lineHeight: 1.5 }}>
          {artifact.message || `Authorize ${artifact.name} so Vyapari AI can complete this action.`}
        </p>
        {artifact.auth_url && (
          <div>
            <button type="button" className="btn-primary" onClick={() => onConnect(artifact.connector)}>
              <ExternalLink size={14} />
              <span>Authorize {artifact.name}</span>
            </button>
          </div>
        )}
      </div>
    )
  }

  if (artifact.type === 'connector_search') {
    return (
      <div className="changes-list">
        {(artifact.connectors || []).map((conn) => (
          <div key={conn.slug} className="action-row">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <strong>{conn.name}</strong>
              <span className={`badge ${conn.connected ? 'write' : ''}`}>
                {conn.connected ? 'Connected' : 'Not connected'}
              </span>
            </div>
            <div className="action-row-desc">{conn.description}</div>
          </div>
        ))}
      </div>
    )
  }

  if (artifact.type === 'connector_result') {
    const data = artifact.data
    return (
      <div style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 12 }}>
        <div style={{ fontSize: 13.5, fontWeight: 600, color: 'var(--status-success)' }}>
          {artifact.summary}
        </div>
        {data?.url && (
          <div>
            <a
              href={data.url}
              target="_blank"
              rel="noreferrer"
              className="btn-ghost"
              style={{ textDecoration: 'none' }}
            >
              <ExternalLink size={14} />
              <span>Open in Google Sheets</span>
            </a>
          </div>
        )}
        {data && (
          <pre className="sql-code" style={{ background: '#faf8f4', padding: 12, borderRadius: 8 }}>
            {JSON.stringify(data, null, 2)}
          </pre>
        )}
      </div>
    )
  }

  return (
    <pre className="sql-code" style={{ padding: 16 }}>
      {JSON.stringify(artifact, null, 2)}
    </pre>
  )
}

export function ArtifactPanel() {
  const { turns, selectedArtifact, setSelectedArtifact, connectApp } = useVyapari()

  const allArtifacts = useMemo(() => {
    const list = []
    for (const turn of turns) {
      turn.artifacts.forEach((artifact, index) => {
        list.push({ turnId: turn.id, index, artifact, sql: turn.sql })
      })
    }
    return list
  }, [turns])

  const active = selectedArtifact || allArtifacts[allArtifacts.length - 1] || null

  return (
    <aside className="artifact-panel" aria-label="Artifacts inspector">
      <div className="artifact-header">
        <div className="artifact-header-title">
          <Layers size={16} />
          <span>Ledger Artifacts</span>
        </div>
        <span className="badge tabular-nums">{allArtifacts.length}</span>
      </div>

      {allArtifacts.length > 0 && (
        <div className="artifact-tabs">
          {allArtifacts.map((entry, idx) => {
            const isActive = active?.turnId === entry.turnId && active?.index === entry.index
            return (
              <button
                key={`${entry.turnId}-${entry.index}`}
                type="button"
                className={`artifact-tab ${isActive ? 'active' : ''}`}
                onClick={() => setSelectedArtifact(entry)}
              >
                {entry.artifact.title || `${entry.artifact.type} #${idx + 1}`}
              </button>
            )
          })}
        </div>
      )}

      <div className="artifact-body">
        {!active ? (
          <div className="artifact-empty">
            <div>
              <Database size={26} style={{ marginBottom: 10, opacity: 0.55 }} />
              <div style={{ fontWeight: 600, fontSize: 14, color: 'var(--text-secondary)' }}>
                No artifacts yet
              </div>
              <p style={{ fontSize: 12.5, maxWidth: 260, margin: '6px auto 0', lineHeight: 1.5 }}>
                Ask for stock levels, sales charts, udhaar ledgers, or record a sale to inspect live structured results here.
              </p>
            </div>
          </div>
        ) : (
          <>
            <div className="artifact-card">
              <div className="artifact-card-head">
                <h3>{active.artifact.title || 'Result'}</h3>
                <span className="badge">
                  <ArtifactIcon type={active.artifact.type} />
                  <span>{active.artifact.type}</span>
                </span>
              </div>
              <ArtifactBody artifact={active.artifact} onConnect={connectApp} />
            </div>

            {active.sql && active.sql.length > 0 && (
              <details className="sql-drawer">
                <summary>Executed SQL ({active.sql.length})</summary>
                <pre className="sql-code">{active.sql.join('\n\n')}</pre>
              </details>
            )}
          </>
        )}
      </div>
    </aside>
  )
}
