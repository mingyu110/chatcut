import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router-dom'
import { QueryClientProvider } from '@tanstack/react-query'
import { router } from './router'
import { queryClient } from './api'
import { ErrorBoundary } from './components/common'
import './index.css'

// Clear old auth token (one-time migration to use idToken)
const AUTH_VERSION = 'v2-idtoken'
if (localStorage.getItem('auth-version') !== AUTH_VERSION) {
  localStorage.removeItem('auth-storage')
  localStorage.setItem('auth-version', AUTH_VERSION)
  console.log('Cleared old auth token, please login again')
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </ErrorBoundary>
  </StrictMode>,
)
