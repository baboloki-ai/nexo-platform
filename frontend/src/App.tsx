import { AuthProvider } from './auth/AuthContext'
import { useAuth } from './auth/useAuth'
import { Button } from './components/Button'
import { AppRouter } from './router'

function BootScreen() {
  const { ready, restoreError, retryRestore } = useAuth()

  if (!ready) {
    return (
      <div className="boot-screen">
        <span className="brand-mark">N</span>
        <p className="brand-name">NURU</p>
        <p>Restoring your NURU session…</p>
      </div>
    )
  }

  if (restoreError) {
    return (
      <div className="boot-screen">
        <span className="brand-mark">N</span>
        <p className="brand-name">NURU</p>
        <p>{restoreError}</p>
        <Button onClick={retryRestore}>Retry</Button>
      </div>
    )
  }

  return <AppRouter />
}

export default function App() {
  return (
    <AuthProvider>
      <BootScreen />
    </AuthProvider>
  )
}

