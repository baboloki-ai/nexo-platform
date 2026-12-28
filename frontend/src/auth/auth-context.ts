import { createContext } from 'react'
import type { User } from '../types/user'

export type AuthContextValue = {
  user: User | null
  ready: boolean
  restoreError: string | null
  loginWithToken: (token: string, user: User) => void
  logout: () => void
  retryRestore: () => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)
