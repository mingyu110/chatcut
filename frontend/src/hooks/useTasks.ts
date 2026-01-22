import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { tasksApi, TaskListParams, TaskListResponse } from '../api/tasks'
import { useToastStore } from '../stores'

const POLLING_INTERVAL = 10000 // 10 seconds

export function useTasks(params: TaskListParams = {}) {
  const query = useQuery<TaskListResponse>({
    queryKey: ['tasks', params],
    queryFn: () => tasksApi.getList(params),
    staleTime: 30 * 1000,
  })

  // Check if any task is in queued or processing state
  const hasActiveTasks = query.data?.tasks.some(
    (task) => task.status === 'queued' || task.status === 'processing'
  )

  // Enable polling when there are active tasks
  const queryWithPolling = useQuery<TaskListResponse>({
    queryKey: ['tasks', params],
    queryFn: () => tasksApi.getList(params),
    refetchInterval: hasActiveTasks ? POLLING_INTERVAL : false,
    staleTime: hasActiveTasks ? 0 : 30 * 1000,
  })

  return queryWithPolling
}

export function useCancelTask() {
  const queryClient = useQueryClient()
  const { addToast } = useToastStore()

  return useMutation({
    mutationFn: (taskId: string) => tasksApi.cancel(taskId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tasks'] })
      addToast({
        type: 'success',
        message: 'Task cancelled successfully',
      })
    },
    onError: () => {
      addToast({
        type: 'error',
        message: 'Failed to cancel task',
      })
    },
  })
}

export function useRetryTask() {
  const queryClient = useQueryClient()
  const { addToast } = useToastStore()

  return useMutation({
    mutationFn: (taskId: string) => tasksApi.retry(taskId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['tasks'] })
      addToast({
        type: 'success',
        message: 'Task retry initiated',
      })
    },
    onError: () => {
      addToast({
        type: 'error',
        message: 'Failed to retry task',
      })
    },
  })
}
