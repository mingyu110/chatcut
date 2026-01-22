import { useState, useEffect, useCallback } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { videosApi, RenderTask, RenderRequest, RenderConfig, SelectedScene } from '../api/videos'
import { useToastStore } from '../stores'

interface UseRenderOptions {
  videoId: string
  onComplete?: (task: RenderTask) => void
}

export function useRender({ videoId, onComplete }: UseRenderOptions) {
  const [currentTaskId, setCurrentTaskId] = useState<string | null>(null)
  const [config, setConfig] = useState<RenderConfig>({
    resolution: '1080p',
    format: 'mp4',
    transition: 'fade',
  })

  const addToast = useToastStore((state) => state.addToast)

  // Query for current task status (polls when task is active)
  const { data: currentTask, refetch } = useQuery<RenderTask>({
    queryKey: ['renderTask', videoId, currentTaskId],
    queryFn: () => videosApi.getRenderTask(videoId, currentTaskId!),
    enabled: !!currentTaskId,
    refetchInterval: (query) => {
      const task = query.state.data
      if (task && (task.status === 'pending' || task.status === 'processing')) {
        return 2000 // Poll every 2 seconds while processing
      }
      return false
    },
  })

  // Handle task completion
  useEffect(() => {
    if (currentTask?.status === 'completed') {
      addToast({
        type: 'success',
        message: 'Render completed successfully!',
      })
      onComplete?.(currentTask)
    } else if (currentTask?.status === 'failed') {
      addToast({
        type: 'error',
        message: currentTask.error_message || 'Render failed',
      })
    }
  }, [currentTask?.status, currentTask?.error_message, addToast, onComplete])

  // Mutation for starting render
  const startRenderMutation = useMutation({
    mutationFn: (request: RenderRequest) => videosApi.createRenderTask(videoId, request),
    onSuccess: (task) => {
      setCurrentTaskId(task.id)
      addToast({
        type: 'info',
        message: 'Render started',
      })
    },
    onError: (error) => {
      addToast({
        type: 'error',
        message: error instanceof Error ? error.message : 'Failed to start render',
      })
    },
  })

  // Mutation for canceling render
  const cancelRenderMutation = useMutation({
    mutationFn: () => videosApi.cancelRenderTask(videoId, currentTaskId!),
    onSuccess: () => {
      setCurrentTaskId(null)
      addToast({
        type: 'info',
        message: 'Render cancelled',
      })
    },
    onError: (error) => {
      addToast({
        type: 'error',
        message: error instanceof Error ? error.message : 'Failed to cancel render',
      })
    },
  })

  const startRender = useCallback((scenes: SelectedScene[]) => {
    if (scenes.length === 0) {
      addToast({
        type: 'warning',
        message: 'Please select at least one scene',
      })
      return
    }

    startRenderMutation.mutate({
      scenes,
      config,
    })
  }, [config, startRenderMutation, addToast])

  const cancelRender = useCallback(() => {
    if (currentTaskId) {
      cancelRenderMutation.mutate()
    }
  }, [currentTaskId, cancelRenderMutation])

  const downloadOutput = useCallback(() => {
    if (currentTask?.output_url) {
      window.open(currentTask.output_url, '_blank')
    }
  }, [currentTask?.output_url])

  const reset = useCallback(() => {
    setCurrentTaskId(null)
  }, [])

  return {
    // State
    config,
    setConfig,
    currentTask,
    isRendering: startRenderMutation.isPending || (currentTask && (currentTask.status === 'pending' || currentTask.status === 'processing')),
    isCancelling: cancelRenderMutation.isPending,

    // Actions
    startRender,
    cancelRender,
    downloadOutput,
    reset,
    refetch,
  }
}
