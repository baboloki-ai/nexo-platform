import { createContext } from 'react'
import type {
  NexoNotification,
  NotificationListResponse,
  NotificationReadResponse,
} from '../api/notifications'
import type { Passenger } from '../types/passenger'
import type {
  DriverResponse,
  Ride,
  RideCreate,
} from '../types/ride'
import type { DriverLocationEvent, SocketStatus } from '../types/websocket'

export type PassengerContextValue = {
  profile: Passenger | null
  rides: Ride[]
  activeRide: Ride | null
  driverLocation: DriverLocationEvent | null
  socketStatus: SocketStatus
  error: string | null
  info: string | null
  loading: boolean
  busy: boolean
  setError: (message: string | null) => void
  setInfo: (message: string | null) => void
  refreshRides: () => Promise<Ride[]>
  refreshTrip: (rideId: number) => Promise<Ride>
  saveProfile: (firstName: string, lastName: string) => Promise<void>
  requestRide: (payload: RideCreate) => Promise<Ride>
  cancelRideById: (rideId: number) => Promise<Ride>
  responses: DriverResponse[]
  refreshResponses: (rideId: number) => Promise<DriverResponse[]>
  increaseOffer: (rideId: number, amount: number, version?: number) => Promise<Ride>
  maintainOffer: (rideId: number, version?: number) => Promise<Ride>
  selectDriverResponse: (rideId: number, responseId: number) => Promise<Ride>
  ignoreResponse: (rideId: number, responseId: number) => Promise<Ride>
  notifications: NexoNotification[]
  unreadNotificationCount: number
  notificationsLoading: boolean
  refreshNotifications: (limit?: number, offset?: number) => Promise<NotificationListResponse>
  markNotificationAsRead: (notificationId: number) => Promise<NotificationReadResponse>
  markAllAsRead: () => Promise<NotificationReadResponse>
}

export const PassengerContext = createContext<PassengerContextValue | null>(null)
