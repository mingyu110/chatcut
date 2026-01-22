import { QueryClient } from '@tanstack/react-query'

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5 * 60 * 1000, // 5 minutes - data considered fresh
      gcTime: 30 * 60 * 1000, // 30 minutes - cache garbage collection time
      retry: 1,
      refetchOnWindowFocus: false,
      refetchOnReconnect: true, // Refetch when network reconnects
      networkMode: 'offlineFirst', // Use cache first when offline
    },
    mutations: {
      retry: 0,
      networkMode: 'offlineFirst',
    },
  },
})
