import { ArtifactPanel } from './components/ArtifactPanel'
import { ConnectorsView } from './components/ConnectorsView'
import {
  CreditsDashboard,
  InventoryDashboard,
  LedgerDashboard,
  OverviewDashboard,
} from './components/DashboardViews'
import { Sidebar } from './components/Sidebar'
import { VoiceDesk } from './components/VoiceDesk'
import { VyapariProvider, useVyapari } from './context/VyapariContext'

function WorkspaceShell() {
  const { activeView } = useVyapari()
  const isDesk = activeView === 'desk'

  return (
    <div className={`app-shell ${isDesk ? 'desk-open' : ''}`}>
      <Sidebar />

      {isDesk ? (
        <>
          <VoiceDesk />
          <ArtifactPanel />
        </>
      ) : activeView === 'overview' ? (
        <OverviewDashboard />
      ) : activeView === 'inventory' ? (
        <InventoryDashboard />
      ) : activeView === 'credits' ? (
        <CreditsDashboard />
      ) : activeView === 'ledger' ? (
        <LedgerDashboard />
      ) : (
        <ConnectorsView />
      )}
    </div>
  )
}

export default function App() {
  return (
    <VyapariProvider>
      <WorkspaceShell />
    </VyapariProvider>
  )
}
