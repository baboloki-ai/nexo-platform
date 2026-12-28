import { apiRequest } from './client'

export interface NexoNotification {
  id: number
  event_type: string
  message: string
  payload: unknown | null
  status: string
  attempts: number
  created_at: string
  sent_at: string | null
  is_read: boolean
  read_at: string | null
}

export interface NotificationListResponse {
  items: NexoNotification[]
  total: number
  limit: number
  offset: number
}

export interface NotificationUnreadCountResponse {
  unread_count: number
}

export interface NotificationReadResponse {
  message: string
  updated_count: number
}

export async function fetchNotifications(
  limit = 20,
  offset = 0,
): Promise<NotificationListResponse> {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  })

  return apiRequest<NotificationListResponse>(
    `/notifications?${params.toString()}`,
  )
}

export async function fetchUnreadNotificationCount(): Promise<NotificationUnreadCountResponse> {
  return apiRequest<NotificationUnreadCountResponse>(
    '/notifications/unread-count',
  )
}

export async function markNotificationRead(
  notificationId: number,
): Promise<NotificationReadResponse> {
  return apiRequest<NotificationReadResponse>(
    `/notifications/${notificationId}/read`,
    { method: 'PATCH' },
  )
}

export async function markAllNotificationsRead(): Promise<NotificationReadResponse> {
  return apiRequest<NotificationReadResponse>(
    '/notifications/read-all',
    { method: 'PATCH' },
  )
}