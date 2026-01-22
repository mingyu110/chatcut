import { useEffect, useRef } from 'react'
import { useAuthStore } from '../stores'
import { authApi } from '../api/auth'

const REFRESH_INTERVAL = 60 * 1000 // Check every minute

export function useTokenRefresh() {
  const { refreshToken, isAuthenticated, isTokenExpiringSoon, updateToken, logout } = useAuthStore()
  const isRefreshing = useRef(false)

  useEffect(() => {
    if (!isAuthenticated || !refreshToken) return

    const checkAndRefresh = async () => {
      if (isRefreshing.current) return

      if (isTokenExpiringSoon()) {
        isRefreshing.current = true
        try {
          const response = await authApi.refreshToken()
          updateToken(response.access_token, response.expires_in)
        } catch (error) {
          console.error('Token refresh failed:', error)
          logout()
        } finally {
          isRefreshing.current = false
        }
      }
    }

    // Check immediately on mount
    checkAndRefresh()

    // Set up interval for periodic checks
    const intervalId = setInterval(checkAndRefresh, REFRESH_INTERVAL)

    return () => clearInterval(intervalId)
  }, [isAuthenticated, refreshToken, isTokenExpiringSoon, updateToken, logout])
}
