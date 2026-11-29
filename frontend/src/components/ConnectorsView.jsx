import {
  CheckCircle2,
  ExternalLink,
  FileSpreadsheet,
  Mail,
  Plug,
  RefreshCw,
  Unplug,
} from 'lucide-react'
import { useState } from 'react'
import { useVyapari } from '../context/VyapariContext'

function ConnectorIcon({ slug }) {
  if (slug === 'gmail') return <Mail size={19} />
  if (slug === 'google_sheets') return <FileSpreadsheet size={19} />
  return <Plug size={19} />
}

export function ConnectorsView() {
  const { connectors, connectApp, disconnectApp, refreshConnectors, executeConnectorAction, overview } =
    useVyapari()
  const [syncResult, setSyncResult] = useState(null)
  const [busySlug, setBusySlug] = useState(null)

  const handleSyncToSheet = async () => {
    setBusySlug('google_sheets')
    setSyncResult(null)
    try {
      const created = await executeConnectorAction('google_sheets', 'create_spreadsheet', {
        title: `Vyapari Daily Khata ${new Date().toISOString().slice(0, 10)}`,
        headers: ['Metric', 'Value'],
      })
      if (created.ok && created.data?.spreadsheet_id && overview) {
        await executeConnectorAction('google_sheets', 'append_rows', {
          spreadsheet_id: created.data.spreadsheet_id,
          range: 'Sheet1!A1',
          rows: [
            ['Today Sales Total', overview.today_sales_total],
            ['Today Expenses Total', overview.today_expenses_total],
            ['Pending Customer Udhaar', overview.total_pending_credit],
            ['Low Stock Items', overview.low_stock_count],
          ],
        })
      }
      setSyncResult(created)
    } catch (err) {
      setSyncResult({ ok: false, error: err.message })
    } finally {
      setBusySlug(null)
    }
  }

  return (
    <div className="dashboard-page">
      <div className="page-header">
        <div>
          <h1>Connected Apps</h1>
          <p>
            Custom Composio-style OAuth connector framework with encrypted token storage and LLM meta-tools
            (search, connect, execute)
          </p>
        </div>
        <button type="button" className="btn-ghost" onClick={refreshConnectors}>
          <RefreshCw size={14} />
          <span>Refresh Status</span>
        </button>
      </div>

      {syncResult && (
        <div
          className="artifact-card"
          style={{
            marginBottom: 16,
            padding: '12px 16px',
            borderColor: syncResult.ok ? '#bbf7d0' : '#fecaca',
            background: syncResult.ok ? 'var(--status-success-bg)' : 'var(--status-danger-bg)',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
            <span style={{ fontSize: 13.5, fontWeight: 600 }}>
              {syncResult.ok ? syncResult.summary : syncResult.error}
            </span>
            {syncResult.data?.url && (
              <a
                href={syncResult.data.url}
                target="_blank"
                rel="noreferrer"
                className="btn-ghost"
                style={{ textDecoration: 'none' }}
              >
                <ExternalLink size={14} />
                <span>Open Sheet</span>
              </a>
            )}
          </div>
        </div>
      )}

      <div className="connector-grid">
        {connectors.map((conn) => (
          <div key={conn.slug} className="connector-card">
            <div className="connector-card-top">
              <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
                <div className="connector-icon-box">
                  <ConnectorIcon slug={conn.slug} />
                </div>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <h3 style={{ margin: 0, fontSize: 16 }}>{conn.name}</h3>
                    <span className={`badge ${conn.connected ? 'write' : ''}`}>
                      {conn.connected ? 'Connected' : 'Disconnected'}
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 2 }}>
                    {conn.account_email
                      ? `Signed in as ${conn.account_email}`
                      : conn.configured
                        ? 'Google OAuth2 ready'
                        : 'Set GOOGLE_CLIENT_ID & GOOGLE_CLIENT_SECRET in backend/.env'}
                  </div>
                </div>
              </div>

              <div style={{ display: 'flex', gap: 8 }}>
                {conn.connected ? (
                  <button
                    type="button"
                    className="btn-ghost"
                    onClick={() => disconnectApp(conn.slug)}
                  >
                    <Unplug size={14} />
                    <span>Disconnect</span>
                  </button>
                ) : (
                  <button
                    type="button"
                    className="btn-primary"
                    disabled={!conn.configured}
                    onClick={() => connectApp(conn.slug)}
                  >
                    <Plug size={14} />
                    <span>Connect</span>
                  </button>
                )}
              </div>
            </div>

            <p style={{ margin: 0, fontSize: 13, color: 'var(--text-secondary)', lineHeight: 1.5 }}>
              {conn.description}
            </p>

            {conn.slug === 'google_sheets' && conn.connected && (
              <div>
                <button
                  type="button"
                  className="btn-ghost"
                  disabled={busySlug === 'google_sheets'}
                  onClick={handleSyncToSheet}
                >
                  <CheckCircle2 size={14} />
                  <span>{busySlug === 'google_sheets' ? 'Exporting...' : 'Export Daily Summary to Sheet'}</span>
                </button>
              </div>
            )}

            <div className="action-list">
              <div style={{ fontSize: 11.5, fontWeight: 700, textTransform: 'uppercase', color: 'var(--text-muted)' }}>
                Registered Actions ({conn.actions?.length || 0})
              </div>
              {(conn.actions || []).map((action) => (
                <div key={action.slug} className="action-row">
                  <div className="action-row-name">{action.slug}</div>
                  <div className="action-row-desc">{action.description}</div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
