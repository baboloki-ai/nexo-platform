import { Outlet } from 'react-router-dom'

import { AppHeader } from '../components/AppHeader'

export function AdminLayout() {
  return (
    <>
      <AppHeader
        title="Administrator"
        socketConnected={false}
        socketLabel=""
        showLiveStatus={false}
      />

      <main className="page">
        <Outlet />
      </main>
    </>
  )
}