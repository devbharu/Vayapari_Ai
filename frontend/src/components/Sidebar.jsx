import {
  BookUser,
  LayoutDashboard,
  Mic,
  Package,
  Plug,
  ReceiptText,
  Store,
} from 'lucide-react'
import { useVyapari } from '../context/VyapariContext'

function formatINR(value) {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(Number(value || 0))
}

export function Sidebar() {
  const { activeView, setActiveView, overview, connectors, health } = useVyapari()
  const connectedCount = connectors.filter((c) => c.connected).length

  const navItems = [
    { id: 'desk', label: 'Voice Desk', icon: Mic, badge: null },
    { id: 'overview', label: 'Daily Khata', icon: LayoutDashboard, badge: null },
    {
      id: 'inventory',
      label: 'Stock & Inventory',
      icon: Package,
      badge: overview?.low_stock_count > 0 ? overview.low_stock_count : null,
    },
    { id: 'credits', label: 'Customer Udhaar', icon: BookUser, badge: null },
    { id: 'ledger', label: 'Sales & Expenses', icon: ReceiptText, badge: null },
    {
      id: 'connectors',
      label: 'Connected Apps',
      icon: Plug,
      badge: connectedCount > 0 ? connectedCount : null,
    },
  ]

  return (
    <aside className="sidebar">
      <div>
        <div className="brand-block">
          <div className="brand-mark">
            <Store size={19} strokeWidth={2.2} />
          </div>
          <div>
            <div className="brand-title">Vyapari AI</div>
            <div className="brand-subtitle">Kirana Voice Ledger</div>
          </div>
        </div>

        <div className="sidebar-section-label">Shop Desk</div>
        <nav className="nav-list" aria-label="Kirana navigation">
          {navItems.map((item) => {
            const Icon = item.icon
            return (
              <button
                key={item.id}
                type="button"
                className={`nav-item ${activeView === item.id ? 'active' : ''}`}
                onClick={() => setActiveView(item.id)}
              >
                <span className="nav-item-left">
                  <Icon size={16} strokeWidth={2} />
                  <span>{item.label}</span>
                </span>
                {item.badge !== null && <span className="nav-badge tabular-nums">{item.badge}</span>}
              </button>
            )
          })}
        </nav>

        <div className="sidebar-pulse">
          <div className="pulse-row">
            <span className="pulse-label">Today Sales</span>
            <span className="pulse-value tabular-nums">{formatINR(overview?.today_sales_total)}</span>
          </div>
          <div className="pulse-row">
            <span className="pulse-label">Pending Udhaar</span>
            <span className="pulse-value tabular-nums">{formatINR(overview?.total_pending_credit)}</span>
          </div>
          <div className="pulse-row">
            <span className="pulse-label">Low Stock Items</span>
            <span className={`pulse-value tabular-nums ${overview?.low_stock_count > 0 ? 'warn' : ''}`}>
              {overview?.low_stock_count ?? 0}
            </span>
          </div>
        </div>
      </div>

      <div className="sidebar-footer">
        <div className="status-pill">
          <span className={`status-dot ${health.status === 'ok' ? '' : 'off'}`} />
          <span>Backend: {health.status === 'ok' ? 'Connected' : 'Offline'}</span>
        </div>
        <div className="status-pill">
          <span className={`status-dot ${health.speech ? '' : 'off'}`} />
          <span>Sarvam Voice: {health.speech ? 'Ready' : 'Key Required'}</span>
        </div>
      </div>
    </aside>
  )
}
