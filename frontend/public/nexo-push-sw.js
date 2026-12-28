self.addEventListener('install', () => {
  self.skipWaiting()
})

self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim())
})

self.addEventListener('push', (event) => {
  let data = {}
  try {
    data = event.data ? event.data.json() : {}
  } catch {
    data = {}
  }

  const title = data.title || 'NURU — New update'
  const body = data.message || 'Open NURU to view the update.'
  event.waitUntil(
    self.registration.showNotification(title, {
      body,
      data: {
        url: data.url || '/',
        type: data.type || 'notification',
        ride_id: data.ride_id,
      },
    }),
  )
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const targetUrl = new URL(
    (event.notification.data && event.notification.data.url) || '/',
    self.location.origin,
  ).href

  event.waitUntil(
    self.clients
      .matchAll({ type: 'window', includeUncontrolled: true })
      .then(async (clientList) => {
        const sameOriginClients = clientList.filter((client) => {
          try {
            return new URL(client.url).origin === self.location.origin
          } catch {
            return false
          }
        })

        const matchingClient = sameOriginClients.find(
          (client) => client.url === targetUrl,
        )
        if (matchingClient) return matchingClient.focus()

        const existingClient = sameOriginClients[0]
        if (existingClient) {
          if ('navigate' in existingClient) {
            const navigatedClient = await existingClient.navigate(targetUrl)
            return (navigatedClient || existingClient).focus()
          }
          return existingClient.focus()
        }

        if (self.clients.openWindow) {
          return self.clients.openWindow(targetUrl)
        }
        return undefined
      }),
  )
})
