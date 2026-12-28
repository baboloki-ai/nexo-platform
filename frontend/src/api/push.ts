import { apiRequest } from './client'

export type VapidPublicKeyResponse = {
  vapid_public_key: string
}

export type PushSubscriptionPayload = {
  endpoint: string
  keys: {
    p256dh: string
    auth: string
  }
}

export type PushSubscriptionResponse = {
  driver_id: number
  endpoint: string
}

export function getVapidPublicKey(): Promise<VapidPublicKeyResponse> {
  return apiRequest<VapidPublicKeyResponse>('/drivers/push/vapid-public-key')
}

export function registerPushSubscription(
  payload: PushSubscriptionPayload,
): Promise<PushSubscriptionResponse> {
  return apiRequest<PushSubscriptionResponse>('/drivers/push/subscriptions', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export type PassengerPushSubscriptionResponse = {
  user_id: number
  endpoint: string
}

export function getPassengerVapidPublicKey(): Promise<VapidPublicKeyResponse> {
  return apiRequest<VapidPublicKeyResponse>(
    "/passengers/push/vapid-public-key",
  )
}

export function registerPassengerPushSubscription(
  payload: PushSubscriptionPayload,
): Promise<PassengerPushSubscriptionResponse> {
  return apiRequest<PassengerPushSubscriptionResponse>(
    "/passengers/push/subscriptions",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  )
}
