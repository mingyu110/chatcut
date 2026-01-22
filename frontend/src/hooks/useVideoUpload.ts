import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { videosApi } from '../api/videos'
import { toast } from '../stores'

interface UploadState {
  uploading: boolean
  progress: number
  error: string | null
}

// Extract video duration from file
function getVideoDuration(file: File): Promise<number> {
  return new Promise((resolve) => {
    const video = document.createElement('video')
    video.preload = 'metadata'

    video.onloadedmetadata = () => {
      URL.revokeObjectURL(video.src)
      resolve(video.duration || 0)
    }

    video.onerror = () => {
      URL.revokeObjectURL(video.src)
      resolve(0)
    }

    video.src = URL.createObjectURL(file)
  })
}

export function useVideoUpload() {
  const queryClient = useQueryClient()
  const [state, setState] = useState<UploadState>({
    uploading: false,
    progress: 0,
    error: null,
  })

  const uploadMutation = useMutation({
    mutationFn: async (file: File) => {
      setState({ uploading: true, progress: 0, error: null })

      try {
        // Extract video duration
        const duration = await getVideoDuration(file)

        // Step 1: Get presigned URL
        const { upload_url, video_id } = await videosApi.getUploadUrl(file.name, file.size, file.type, duration)

        // Step 2: Upload to S3
        await videosApi.uploadToS3(upload_url, file, (progress) => {
          setState((prev) => ({ ...prev, progress }))
        })

        // Step 3: Confirm upload
        const video = await videosApi.confirmUpload(video_id)

        return video
      } catch (error) {
        throw error
      }
    },
    onSuccess: () => {
      setState({ uploading: false, progress: 100, error: null })
      toast.success('Video uploaded successfully!')
      // Invalidate videos query to refresh list
      queryClient.invalidateQueries({ queryKey: ['videos'] })
    },
    onError: (error: Error) => {
      setState({ uploading: false, progress: 0, error: error.message || 'Upload failed' })
      toast.error(error.message || 'Upload failed. Please try again.')
    },
  })

  const upload = (file: File) => {
    uploadMutation.mutate(file)
  }

  const reset = () => {
    setState({ uploading: false, progress: 0, error: null })
  }

  return {
    ...state,
    upload,
    reset,
  }
}
