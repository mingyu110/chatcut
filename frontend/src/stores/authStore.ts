import { create } from 'zustand'
import { persist } from 'zustand/middleware'

interface User {
  id: string
  email: string
  name: string
}

interface AuthState {
  user: User | null
  token: string | null
  refreshToken: string | null
  tokenExpiresAt: number | null
  isAuthenticated: boolean
  setUser: (user: User | null) => void
  setToken: (token: string | null) => void
  setRefreshToken: (refreshToken: string | null) => void
  login: (user: User, token: string, refreshToken?: string, expiresIn?: number) => void
  updateToken: (token: string, expiresIn?: number) => void
  logout: () => void
  isTokenExpired: () => boolean
  isTokenExpiringSoon: () => boolean
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      user: null,
      token: null,
      refreshToken: null,
      tokenExpiresAt: null,
      isAuthenticated: false,
      setUser: (user) => set({ user, isAuthenticated: !!user }),
      setToken: (token) => set({ token }),
      setRefreshToken: (refreshToken) => set({ refreshToken }),
      login: (user, token, refreshToken, expiresIn) => {
        const tokenExpiresAt = expiresIn ? Date.now() + expiresIn * 1000 : null
        set({
          user,
          token,
          refreshToken: refreshToken || null,
          tokenExpiresAt,
          isAuthenticated: true,
        })
      },
      updateToken: (token, expiresIn) => {
        const tokenExpiresAt = expiresIn ? Date.now() + expiresIn * 1000 : null
        set({ token, tokenExpiresAt })
      },
      logout: () => set({
        user: null,
        token: null,
        refreshToken: null,
        tokenExpiresAt: null,
        isAuthenticated: false,
      }),
      isTokenExpired: () => {
        const { tokenExpiresAt } = get()
        if (!tokenExpiresAt) return false
        return Date.now() >= tokenExpiresAt
      },
      isTokenExpiringSoon: () => {
        const { tokenExpiresAt } = get()
        if (!tokenExpiresAt) return false
        // Token expires in less than 5 minutes
        return Date.now() >= tokenExpiresAt - 5 * 60 * 1000
      },
    }),
    {
      name: 'auth-storage',
    }
  )
)
