import { useQuery } from '@tanstack/react-query'
import { apiClient } from '../api'

interface HealthResponse {
  status: string
  timestamp?: string
}

export function useHealth() {
  return useQuery({
    queryKey: ['health'],
    queryFn: async (): Promise<HealthResponse> => {
      const { data } = await apiClient.get('/health')
      return data
    },
    retry: false,
  })
}
