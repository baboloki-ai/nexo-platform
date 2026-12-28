import { useState } from 'react'

import { Button } from '../../components/Button'
import { Card } from '../../components/Card'
import { LoadingState } from '../../components/LoadingState'
import { usePassenger } from '../../passenger/usePassenger'
import { formatWhen } from '../../utils/format'

const PAGE_SIZE = 20

function eventLabel(eventType: string) {
  return eventType
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (letter) => letter.toUpperCase())
}

export function PassengerNotificationsPage() {
  const {
    notifications,
    unreadNotificationCount,
    notificationsLoading,
    refreshNotifications,
    markNotificationAsRead,
    markAllAsRead,
    setError,
    setInfo,
  } = usePassenger()

  const [offset, setOffset] = useState(0)

  const loadPage = async (nextOffset: number) => {
    try {
      await refreshNotifications(PAGE_SIZE, nextOffset)
      setOffset(nextOffset)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load notifications.')
    }
  }

  const handleMarkRead = async (notificationId: number) => {
    try {
      await markNotificationAsRead(notificationId)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to update notification.')
    }
  }

  const handleMarkAllRead = async () => {
    try {
      await markAllAsRead()
      setInfo('All notifications marked as read.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to update notifications.')
    }
  }

  if (notificationsLoading && notifications.length === 0) {
    return <LoadingState message="Loading notifications..." />
  }

  return (
    <Card>
      <div className="section-head">
        <div>
          <p className="eyebrow">Passenger</p>
          <h2>Notifications</h2>
          <p className="muted">
            Stay updated on your rides and payments.
          </p>
        </div>

        <Button
          variant="secondary"
          disabled={unreadNotificationCount === 0 || notificationsLoading}
          onClick={() => void handleMarkAllRead()}
        >
          Mark all as read
        </Button>
      </div>

      <p className="muted">
        {unreadNotificationCount} unread notification(s)
      </p>

      {notifications.length === 0 ? (
        <div className="empty-state">
          <h3>You're all caught up!</h3>
          <p className="muted">
            New ride and payment updates will appear here.
          </p>
        </div>
      ) : (
        <ul className="ride-list notification-list">
          {notifications.map((notification) => (
            <li
              key={notification.id}
              className={notification.is_read ? '' : 'notification-unread'}
            >
              <div className="notification-item">
                <div>
                  <strong>{eventLabel(notification.event_type)}</strong>
                  <p>{notification.message}</p>
                  <span className="meta">
                    {formatWhen(notification.created_at)}
                  </span>
                </div>

                {!notification.is_read ? (
                  <Button
                    variant="ghost"
                    onClick={() => void handleMarkRead(notification.id)}
                  >
                    Mark as read
                  </Button>
                ) : (
                  <span className="muted">Read</span>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}

      <div className="notification-pagination">
        <Button
          variant="secondary"
          disabled={offset === 0 || notificationsLoading}
          onClick={() => void loadPage(Math.max(0, offset - PAGE_SIZE))}
        >
          Previous
        </Button>

        <span className="muted">
          Page {Math.floor(offset / PAGE_SIZE) + 1}
        </span>

        <Button
          variant="secondary"
          disabled={notifications.length < PAGE_SIZE || notificationsLoading}
          onClick={() => void loadPage(offset + PAGE_SIZE)}
        >
          Next
        </Button>
      </div>
    </Card>
  )
}