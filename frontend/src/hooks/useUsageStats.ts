import { useQuery } from '@tanstack/react-query'
import { tenantApi, UsageStats } from '../api/tenant'

export function useUsageStats() {
  return useQuery<UsageStats>({
    queryKey: ['usage-stats'],
    queryFn: tenantApi.getUsageStats,
    staleTime: 5 * 60 * 1000, // 5 minutes
    retry: 1,
  })
}
