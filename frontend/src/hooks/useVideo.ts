import { useQuery } from '@tanstack/react-query'
import { videosApi, Video } from '../api/videos'

export function useVideo(id: string) {
  return useQuery<Video>({
    queryKey: ['video', id],
    queryFn: () => videosApi.getById(id),
    enabled: !!id,
  })
}
