import { useQuery } from '@tanstack/react-query'
import { tenantApi, RecentActivity } from '../api/tenant'

export function useRecentActivity(limit = 10) {
  return useQuery<RecentActivity[]>({
    queryKey: ['recent-activity', limit],
    queryFn: () => tenantApi.getRecentActivity(limit),
    staleTime: 2 * 60 * 1000, // 2 minutes
    retry: 1,
  })
}
