import { createContext } from 'react'
import type {
  NexoNotification,
  NotificationListResponse,
  NotificationReadResponse,
} from '../api/notifications'
import type { GpsWatchStatus, MapPoint } from '../maps/types'
import type { Ride } from '../types/ride'
import type { Vehicle, VehicleCreate } from '../types/vehicle'
import type { DriverProfile } from '../types/driver'
import type { DriverOpenRequest } from '../types/marketplace'
import type { RideOfferEvent, SocketStatus } from '../types/websocket'
import type { GpsPermission } from '../utils/geolocation'

export type GpsSource = 'browser' | 'test' | 'none'
export type GpsMode = 'live' | 'demo'
export type LocationUpdateStatus = 'idle' | 'sending' | 'ok' | 'error'

export type DriverContextValue = {
  online: boolean
  latitude: string
  longitude: string
  setLatitude: (value: string) => void
  setLongitude: (value: string) => void
  gpsPermission: GpsPermission
  gpsSource: GpsSource
  gpsMode: GpsMode
  gpsConfirmed: boolean
  gpsWatchStatus: GpsWatchStatus
  gpsWatchError: string | null
  lastWatchPosition: MapPoint | null
  locationStatus: LocationUpdateStatus
  offer: RideOfferEvent | null
  requests: DriverOpenRequest[]
  ride: Ride | null
  nextRide: Ride | null
  vehicles: Vehicle[]
  profile: DriverProfile | null
  approved: boolean
  socketStatus: SocketStatus
  error: string | null
  info: string | null
  busy: boolean
  historyIds: number[]
  historyRides: Ride[]
  notifications: NexoNotification[]
  unreadNotificationCount: number
  notificationsLoading: boolean
  setError: (message: string | null) => void
  setInfo: (message: string | null) => void
  goOnlineNow: () => Promise<void>
  goOfflineNow: () => Promise<void>
  sendLocationNow: () => Promise<void>
  useLiveGps: () => void
  enableDemoGps: () => Promise<void>
  acceptOffer: () => Promise<Ride | null>
  acceptNextRequest: (rideId: number) => Promise<Ride | null>
  rejectOffer: () => Promise<void>
  runLifecycle: (
    action: (rideId: number) => Promise<Ride>,
    success: string,
  ) => Promise<Ride | null>
  arrive: () => Promise<Ride | null>
  markArrived: () => Promise<Ride | null>
  start: () => Promise<Ride | null>
  complete: () => Promise<Ride | null>
  cancelAssigned: () => Promise<Ride | null>
  addVehicle: (payload: VehicleCreate) => Promise<void>
  refreshTrip: (rideId: number) => Promise<Ride>
  loadHistoryTrip: (rideId: number) => Promise<Ride>
  refreshProfile: () => Promise<DriverProfile | null>
  loadHistory: () => Promise<Ride[]>
  refreshRequests: () => Promise<DriverOpenRequest[]>
  refreshNotifications: (limit?: number, offset?: number) => Promise<NotificationListResponse>
  markNotificationAsRead: (notificationId: number) => Promise<NotificationReadResponse>
  markAllAsRead: () => Promise<NotificationReadResponse>
}

export const DriverContext = createContext<DriverContextValue | null>(null)
