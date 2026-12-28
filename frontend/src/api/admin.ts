import { apiRequest } from './client'
import type { DriverProfile } from '../types/driver'
import type { Vehicle } from '../types/vehicle'

export type DriverVerificationStatus =
  | 'pending'
  | 'approved'
  | 'rejected'
  | 'suspended'

export type VehicleVerificationStatus =
  | 'pending'
  | 'approved'
  | 'rejected'

export function getAdminDrivers(): Promise<DriverProfile[]> {
  return apiRequest<DriverProfile[]>('/admin/drivers')
}

export function getAdminVehicles(): Promise<Vehicle[]> {
  return apiRequest<Vehicle[]>('/admin/vehicles')
}

export function updateDriverVerification(
  driverId: number,
  status: DriverVerificationStatus,
): Promise<DriverProfile> {
  return apiRequest<DriverProfile>(
    `/admin/drivers/${driverId}/verification`,
    {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    },
  )
}

export function updateVehicleVerification(
  vehicleId: number,
  status: VehicleVerificationStatus,
): Promise<Vehicle> {
  return apiRequest<Vehicle>(
    `/admin/vehicles/${vehicleId}/verification`,
    {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    },
  )
}