import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  BookUser,
  IndianRupee,
  Package,
  RefreshCw,
  Wallet,
} from 'lucide-react'
import { useVyapari } from '../context/VyapariContext'

function formatINR(value) {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 2,
  }).format(Number(value || 0))
}

export function OverviewDashboard() {
  const { overview, refreshDashboard } = useVyapari()

  if (!overview) {
    return (
      <div className="dashboard-page">
        <p style={{ color: 'var(--text-muted)' }}>Loading shop ledger...</p>
      </div>
    )
  }

  const maxDay = Math.max(...(overview.sales_last_7_days || []).map((d) => d.total), 1)

  return (
    <div className="dashboard-page">
      <div className="page-header">
        <div>
          <h1>Daily Khata Overview</h1>
          <p>Real-time shop performance maintained from your voice ledger</p>
        </div>
        <button type="button" className="btn-ghost" onClick={refreshDashboard}>
          <RefreshCw size={14} />
          <span>Refresh</span>
        </button>
      </div>

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-title">
            <span>Today Sales</span>
            <ArrowUpRight size={15} color="#15803d" />
          </div>
          <div className="kpi-number tabular-nums">{formatINR(overview.today_sales_total)}</div>
          <div className="kpi-sub">{overview.today_sales_count} bills recorded today</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-title">
            <span>Today Expenses</span>
            <ArrowDownRight size={15} color="#b91c1c" />
          </div>
          <div className="kpi-number tabular-nums">{formatINR(overview.today_expenses_total)}</div>
          <div className="kpi-sub">{overview.today_expenses_count} expense entries</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-title">
            <span>Pending Udhaar</span>
            <BookUser size={15} color="#b45309" />
          </div>
          <div className="kpi-number tabular-nums">{formatINR(overview.total_pending_credit)}</div>
          <div className="kpi-sub">Across {overview.total_customers} customers</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-title">
            <span>Low Stock Alerts</span>
            <AlertTriangle size={15} color={overview.low_stock_count > 0 ? '#b45309' : '#15803d'} />
          </div>
          <div className="kpi-number tabular-nums">{overview.low_stock_count}</div>
          <div className="kpi-sub">{overview.total_products} total catalog items</div>
        </div>
      </div>

      <div className="two-col">
        <div className="artifact-card">
          <div className="artifact-card-head">
            <h3>Today Payment Split</h3>
            <Wallet size={15} color="#78716c" />
          </div>
          <div className="bar-list">
            {[
              { label: 'Cash', val: overview.today_payment_breakdown?.cash || 0 },
              { label: 'UPI', val: overview.today_payment_breakdown?.upi || 0 },
              { label: 'Credit (Udhaar)', val: overview.today_payment_breakdown?.credit || 0 },
            ].map((row) => {
              const total = Math.max(overview.today_sales_total, 1)
              const pct = Math.round((row.val / total) * 100)
              return (
                <div key={row.label} className="bar-row">
                  <div className="bar-row-meta">
                    <span>{row.label}</span>
                    <span className="tabular-nums">{formatINR(row.val)}</span>
                  </div>
                  <div className="bar-track">
                    <div className="bar-fill" style={{ width: `${Math.max(row.val > 0 ? 6 : 0, pct)}%` }} />
                  </div>
                </div>
              )
            })}
          </div>
        </div>

        <div className="artifact-card">
          <div className="artifact-card-head">
            <h3>Last 7 Days Sales</h3>
            <IndianRupee size={15} color="#78716c" />
          </div>
          {overview.sales_last_7_days?.length ? (
            <div className="bar-list">
              {overview.sales_last_7_days.map((d) => (
                <div key={d.day} className="bar-row">
                  <div className="bar-row-meta">
                    <span>{d.day}</span>
                    <span className="tabular-nums">{formatINR(d.total)}</span>
                  </div>
                  <div className="bar-track">
                    <div
                      className="bar-fill"
                      style={{ width: `${Math.max(6, Math.round((d.total / maxDay) * 100))}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p style={{ padding: 16, margin: 0, fontSize: 13, color: 'var(--text-muted)' }}>
              Speak a sale in the Voice Desk to see your 7-day trend.
            </p>
          )}
        </div>
      </div>

      {overview.low_stock_items?.length > 0 && (
        <div className="artifact-card" style={{ marginTop: 16 }}>
          <div className="artifact-card-head">
            <h3>Items to Reorder</h3>
            <Package size={15} color="#b45309" />
          </div>
          <table className="ledger-table">
            <thead>
              <tr>
                <th>Product</th>
                <th>Remaining</th>
                <th>Reorder Level</th>
                <th>Sell Price</th>
              </tr>
            </thead>
            <tbody>
              {overview.low_stock_items.map((item) => (
                <tr key={item.id}>
                  <td><strong>{item.name}</strong></td>
                  <td className="tabular-nums" style={{ color: 'var(--status-danger)', fontWeight: 600 }}>
                    {item.stock_qty} {item.unit}
                  </td>
                  <td className="tabular-nums">{item.reorder_level} {item.unit}</td>
                  <td className="tabular-nums">{formatINR(item.sell_price)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

export function InventoryDashboard() {
  const { inventory, refreshDashboard } = useVyapari()

  return (
    <div className="dashboard-page">
      <div className="page-header">
        <div>
          <h1>Stock & Inventory</h1>
          <p>Live product stock, reorder thresholds, and recent stock movements</p>
        </div>
        <button type="button" className="btn-ghost" onClick={refreshDashboard}>
          <RefreshCw size={14} />
          <span>Refresh</span>
        </button>
      </div>

      <div className="artifact-card">
        <div className="artifact-card-head">
          <h3>Product Catalog</h3>
          <span className="badge tabular-nums">{inventory?.products?.length || 0} items</span>
        </div>
        <div style={{ overflowX: 'auto' }}>
          <table className="ledger-table">
            <thead>
              <tr>
                <th>Product</th>
                <th>Local Names</th>
                <th>In Stock</th>
                <th>Reorder At</th>
                <th>Cost</th>
                <th>Sell Price</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {(inventory?.products || []).map((p) => {
                const isLow = Number(p.stock_qty) <= Number(p.reorder_level)
                return (
                  <tr key={p.id}>
                    <td><strong>{p.name}</strong></td>
                    <td style={{ color: 'var(--text-secondary)', fontSize: 12.5 }}>{p.aliases || '—'}</td>
                    <td className="tabular-nums"><strong>{p.stock_qty} {p.unit}</strong></td>
                    <td className="tabular-nums">{p.reorder_level} {p.unit}</td>
                    <td className="tabular-nums">{p.cost_price ? formatINR(p.cost_price) : '—'}</td>
                    <td className="tabular-nums">{p.sell_price ? formatINR(p.sell_price) : '—'}</td>
                    <td>
                      <span className={`badge ${isLow ? 'error' : 'write'}`}>
                        {isLow ? 'Low Stock' : 'Healthy'}
                      </span>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>

      {inventory?.recent_movements?.length > 0 && (
        <div className="artifact-card" style={{ marginTop: 16 }}>
          <div className="artifact-card-head">
            <h3>Recent Stock Movements</h3>
          </div>
          <table className="ledger-table">
            <thead>
              <tr>
                <th>Product</th>
                <th>Change</th>
                <th>Reason</th>
                <th>Time</th>
              </tr>
            </thead>
            <tbody>
              {inventory.recent_movements.map((m) => (
                <tr key={m.id}>
                  <td><strong>{m.product_name}</strong></td>
                  <td
                    className="tabular-nums"
                    style={{ color: m.delta > 0 ? 'var(--status-success)' : 'var(--status-danger)', fontWeight: 600 }}
                  >
                    {m.delta > 0 ? `+${m.delta}` : m.delta} {m.unit}
                  </td>
                  <td><span className="badge">{m.reason}</span></td>
                  <td style={{ color: 'var(--text-muted)', fontSize: 12 }}>{m.created_at}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

export function CreditsDashboard() {
  const { credits, refreshDashboard } = useVyapari()

  return (
    <div className="dashboard-page">
      <div className="page-header">
        <div>
          <h1>Customer Udhaar (Credit Khata)</h1>
          <p>Outstanding customer balances and repayment ledger</p>
        </div>
        <button type="button" className="btn-ghost" onClick={refreshDashboard}>
          <RefreshCw size={14} />
          <span>Refresh</span>
        </button>
      </div>

      <div className="two-col">
        <div className="artifact-card">
          <div className="artifact-card-head">
            <h3>Customer Balances</h3>
            <span className="badge read tabular-nums">Total: {formatINR(credits?.total_pending)}</span>
          </div>
          <table className="ledger-table">
            <thead>
              <tr>
                <th>Customer</th>
                <th>Phone</th>
                <th>Pending Balance</th>
              </tr>
            </thead>
            <tbody>
              {(credits?.customers || []).map((c) => (
                <tr key={c.id}>
                  <td><strong>{c.name}</strong></td>
                  <td className="tabular-nums" style={{ color: 'var(--text-secondary)' }}>{c.phone || '—'}</td>
                  <td
                    className="tabular-nums"
                    style={{ fontWeight: 700, color: c.credit_balance > 0 ? 'var(--status-warn)' : 'var(--status-success)' }}
                  >
                    {formatINR(c.credit_balance)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="artifact-card">
          <div className="artifact-card-head">
            <h3>Credit Ledger History</h3>
          </div>
          {credits?.ledger?.length ? (
            <table className="ledger-table">
              <thead>
                <tr>
                  <th>Customer</th>
                  <th>Amount</th>
                  <th>Type</th>
                  <th>Note</th>
                </tr>
              </thead>
              <tbody>
                {credits.ledger.map((row) => (
                  <tr key={row.id}>
                    <td><strong>{row.customer_name}</strong></td>
                    <td
                      className="tabular-nums"
                      style={{ color: row.amount > 0 ? 'var(--status-warn)' : 'var(--status-success)', fontWeight: 600 }}
                    >
                      {row.amount > 0 ? `+${formatINR(row.amount)}` : formatINR(row.amount)}
                    </td>
                    <td><span className="badge">{row.kind}</span></td>
                    <td style={{ color: 'var(--text-secondary)', fontSize: 12.5 }}>{row.note || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p style={{ padding: 16, margin: 0, fontSize: 13, color: 'var(--text-muted)' }}>
              No credit transactions yet. Speak a credit sale or payment in Voice Desk.
            </p>
          )}
        </div>
      </div>
    </div>
  )
}

export function LedgerDashboard() {
  const { transactions, refreshDashboard } = useVyapari()

  return (
    <div className="dashboard-page">
      <div className="page-header">
        <div>
          <h1>Sales & Expenses</h1>
          <p>Recent bills and shop expenditures</p>
        </div>
        <button type="button" className="btn-ghost" onClick={refreshDashboard}>
          <RefreshCw size={14} />
          <span>Refresh</span>
        </button>
      </div>

      <div className="two-col">
        <div className="artifact-card">
          <div className="artifact-card-head">
            <h3>Recent Sales</h3>
          </div>
          {transactions?.sales?.length ? (
            <table className="ledger-table">
              <thead>
                <tr>
                  <th>Customer</th>
                  <th>Items</th>
                  <th>Mode</th>
                  <th>Total</th>
                </tr>
              </thead>
              <tbody>
                {transactions.sales.map((s) => (
                  <tr key={s.id}>
                    <td><strong>{s.customer_name}</strong></td>
                    <td style={{ fontSize: 12.5, color: 'var(--text-secondary)' }}>
                      {(s.items || []).map((i) => `${i.product_name} (${i.qty} ${i.unit})`).join(', ') || '—'}
                    </td>
                    <td><span className="badge">{s.payment_mode}</span></td>
                    <td className="tabular-nums"><strong>{formatINR(s.total)}</strong></td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p style={{ padding: 16, margin: 0, fontSize: 13, color: 'var(--text-muted)' }}>
              No sales recorded yet.
            </p>
          )}
        </div>

        <div className="artifact-card">
          <div className="artifact-card-head">
            <h3>Recent Expenses</h3>
          </div>
          {transactions?.expenses?.length ? (
            <table className="ledger-table">
              <thead>
                <tr>
                  <th>Category</th>
                  <th>Note</th>
                  <th>Amount</th>
                </tr>
              </thead>
              <tbody>
                {transactions.expenses.map((e) => (
                  <tr key={e.id}>
                    <td><strong>{e.category}</strong></td>
                    <td style={{ fontSize: 12.5, color: 'var(--text-secondary)' }}>{e.note || '—'}</td>
                    <td className="tabular-nums" style={{ color: 'var(--status-danger)', fontWeight: 600 }}>
                      {formatINR(e.amount)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p style={{ padding: 16, margin: 0, fontSize: 13, color: 'var(--text-muted)' }}>
              No expenses recorded yet.
            </p>
          )}
        </div>
      </div>
    </div>
  )
}
