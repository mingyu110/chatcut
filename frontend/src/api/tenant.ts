import { apiClient } from './client'

export interface UsageStats {
  today: {
    videos_uploaded: number
    queries_made: number
    renders_completed: number
    storage_used_mb: number
  }
  trends: {
    videos_uploaded: number
    queries_made: number
    renders_completed: number
  }
}

export interface Quota {
  storage: {
    used_mb: number
    limit_mb: number
  }
  api_calls: {
    used: number
    limit: number
  }
  renders: {
    used: number
    limit: number
  }
}

export interface RecentActivity {
  id: string
  type: 'upload' | 'query' | 'render'
  title: string
  status: 'completed' | 'processing' | 'failed'
  created_at: string
  video_name?: string
}

export const tenantApi = {
  getUsageStats: async (): Promise<UsageStats> => {
    const response = await apiClient.get<UsageStats>('/tenant/usage')
    return response.data
  },

  getQuota: async (): Promise<Quota> => {
    const response = await apiClient.get<Quota>('/tenant/quota')
    return response.data
  },

  getRecentActivity: async (limit = 10): Promise<RecentActivity[]> => {
    const response = await apiClient.get<RecentActivity[]>('/tenant/activity', {
      params: { limit },
    })
    return response.data
  },
}
