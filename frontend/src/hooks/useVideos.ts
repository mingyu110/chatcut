import { useQuery } from '@tanstack/react-query'
import { videosApi, VideoListParams, VideoListResponse } from '../api/videos'

const POLLING_INTERVAL = 5000 // 5 seconds

export function useVideos(params: VideoListParams = {}) {
  const query = useQuery<VideoListResponse>({
    queryKey: ['videos', params],
    queryFn: () => videosApi.getList(params),
    staleTime: 30 * 1000, // 30 seconds
  })

  // Check if any video is in analyzing state
  const hasAnalyzingVideos = query.data?.videos.some(
    (video) => video.status === 'analyzing' || video.status === 'pending'
  )

  // Enable polling when there are videos being analyzed
  const queryWithPolling = useQuery<VideoListResponse>({
    queryKey: ['videos', params],
    queryFn: () => videosApi.getList(params),
    refetchInterval: hasAnalyzingVideos ? POLLING_INTERVAL : false,
    staleTime: hasAnalyzingVideos ? 0 : 30 * 1000,
  })

  return queryWithPolling
}
