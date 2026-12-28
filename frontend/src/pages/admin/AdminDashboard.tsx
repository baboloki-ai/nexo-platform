import { useEffect, useState } from 'react'

import { Button } from '../../components/Button'
import { Card } from '../../components/Card'
import { ErrorMessage } from '../../components/ErrorMessage'
import { LoadingState } from '../../components/LoadingState'

import {
  getAdminDrivers,
  getAdminVehicles,
  updateDriverVerification,
  updateVehicleVerification,
} from '../../api/admin'

import type {
  DriverVerificationStatus,
  VehicleVerificationStatus,
} from '../../api/admin'

import type { DriverProfile } from '../../types/driver'
import type { Vehicle } from '../../types/vehicle'

export function AdminDashboard() {
  const [drivers, setDrivers] = useState<DriverProfile[]>([])
  const [vehicles, setVehicles] = useState<Vehicle[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [busyAction, setBusyAction] = useState<string | null>(null)

  useEffect(() => {
    async function loadDashboard() {
      try {
        setLoading(true)
        setError(null)

        const [driverData, vehicleData] = await Promise.all([
          getAdminDrivers(),
          getAdminVehicles(),
        ])

        setDrivers(driverData)
        setVehicles(vehicleData)
      } catch {
        setError('Unable to load administrator data.')
      } finally {
        setLoading(false)
      }
    }

    void loadDashboard()
  }, [])

  async function handleDriverVerification(
    driverId: number,
    status: DriverVerificationStatus,
  ) {
    try {
      setBusyAction(`driver-${driverId}`)
      setError(null)

      const updatedDriver = await updateDriverVerification(driverId, status)

      setDrivers((current) =>
        current.map((driver) =>
          driver.id === driverId ? updatedDriver : driver,
        ),
      )
    } catch {
      setError('Unable to update driver verification.')
    } finally {
      setBusyAction(null)
    }
  }

  async function handleVehicleVerification(
    vehicleId: number,
    status: VehicleVerificationStatus,
  ) {
    try {
      setBusyAction(`vehicle-${vehicleId}`)
      setError(null)

      const updatedVehicle = await updateVehicleVerification(
        vehicleId,
        status,
      )

      setVehicles((current) =>
        current.map((vehicle) =>
          vehicle.id === vehicleId ? updatedVehicle : vehicle,
        ),
      )
    } catch {
      setError('Unable to update vehicle verification.')
    } finally {
      setBusyAction(null)
    }
  }

  if (loading) {
    return <LoadingState message="Loading administrator dashboard..." />
  }

  const pendingDrivers = drivers.filter(
    (driver) => driver.verification_status === 'pending',
  ).length

  const pendingVehicles = vehicles.filter(
    (vehicle) => vehicle.verification_status === 'pending',
  ).length

  return (
    <section className="page">
      <div className="section-head">
        <div>
          <p className="eyebrow">CONTROL PANEL</p>
          <h1>Administrator Dashboard</h1>
          <p>Manage driver and vehicle verification.</p>
        </div>
      </div>

      <ErrorMessage
        message={error}
        onDismiss={() => setError(null)}
      />

      <div className="dashboard-grid">
        <Card>
          <h3>Total Drivers</h3>
          <h2>{drivers.length}</h2>
          <p>{pendingDrivers} awaiting verification</p>
        </Card>

        <Card>
          <h3>Total Vehicles</h3>
          <h2>{vehicles.length}</h2>
          <p>{pendingVehicles} awaiting verification</p>
        </Card>
      </div>

      <Card>
        <div className="section-head">
          <div>
            <h2>Driver Verification</h2>
            <p>Review and manage registered drivers.</p>
          </div>
        </div>

        {drivers.length === 0 ? (
          <p>No drivers registered yet.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Driver</th>
                  <th>Phone</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>

              <tbody>
                {drivers.map((driver) => (
                  <tr key={driver.id}>
                    <td>{driver.display_name}</td>
                    <td>{driver.phone_number}</td>
                    <td>{driver.verification_status ?? 'Unknown'}</td>
                    <td>
                      <div className="action-row">
                        <Button
                          variant="primary"
                          busy={busyAction === `driver-${driver.id}`}
                          disabled={busyAction !== null}
                          onClick={() =>
                            void handleDriverVerification(
                              driver.id,
                              'approved',
                            )
                          }
                        >
                          Approve
                        </Button>

                        <Button
                          variant="danger"
                          disabled={busyAction !== null}
                          onClick={() =>
                            void handleDriverVerification(
                              driver.id,
                              'rejected',
                            )
                          }
                        >
                          Reject
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card>
        <div className="section-head">
          <div>
            <h2>Vehicle Verification</h2>
            <p>Review and manage registered vehicles.</p>
          </div>
        </div>

        {vehicles.length === 0 ? (
          <p>No vehicles registered yet.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Vehicle</th>
                  <th>Registration</th>
                  <th>Driver ID</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>

              <tbody>
                {vehicles.map((vehicle) => (
                  <tr key={vehicle.id}>
                    <td>
                      {vehicle.make} {vehicle.model} ({vehicle.year})
                    </td>
                    <td>{vehicle.registration_number}</td>
                    <td>{vehicle.driver_id}</td>
                    <td>{vehicle.verification_status ?? 'Unknown'}</td>
                    <td>
                      <div className="action-row">
                        <Button
                          variant="primary"
                          busy={busyAction === `vehicle-${vehicle.id}`}
                          disabled={busyAction !== null}
                          onClick={() =>
                            void handleVehicleVerification(
                              vehicle.id,
                              'approved',
                            )
                          }
                        >
                          Approve
                        </Button>

                        <Button
                          variant="danger"
                          disabled={busyAction !== null}
                          onClick={() =>
                            void handleVehicleVerification(
                              vehicle.id,
                              'rejected',
                            )
                          }
                        >
                          Reject
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </section>
  )
}