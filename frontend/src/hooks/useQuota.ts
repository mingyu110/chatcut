import { useQuery } from '@tanstack/react-query'
import { tenantApi, Quota } from '../api/tenant'

export function useQuota() {
  return useQuery<Quota>({
    queryKey: ['quota'],
    queryFn: tenantApi.getQuota,
    staleTime: 5 * 60 * 1000, // 5 minutes
    retry: 1,
  })
}
