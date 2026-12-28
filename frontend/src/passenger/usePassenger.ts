import { useContext } from 'react'
import { PassengerContext } from './passenger-context'

export function usePassenger() {
  const context = useContext(PassengerContext)
  if (!context) {
    throw new Error('usePassenger must be used within PassengerProvider')
  }
  return context
}
