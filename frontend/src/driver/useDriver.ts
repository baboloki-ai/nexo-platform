import { useContext } from 'react'
import { DriverContext } from './driver-context'

export function useDriver() {
  const context = useContext(DriverContext)
  if (!context) {
    throw new Error('useDriver must be used within DriverProvider')
  }
  return context
}
