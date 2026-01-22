import { apiClient } from './client'

export type TaskType = 'pre_analysis' | 'render'
export type TaskStatus = 'queued' | 'processing' | 'completed' | 'failed'

export interface Task {
  id: string
  type: TaskType
  status: TaskStatus
  video_id: string
  video_name: string
  progress: number
  error_message: string | null
  created_at: string
  updated_at: string
}

export interface TaskListResponse {
  tasks: Task[]
  total: number
  page: number
  page_size: number
}

export interface TaskListParams {
  page?: number
  page_size?: number
  type?: TaskType
  status?: TaskStatus
}

export const tasksApi = {
  getList: async (params: TaskListParams = {}): Promise<TaskListResponse> => {
    const response = await apiClient.get<TaskListResponse>('/tasks', { params })
    return response.data
  },

  getById: async (id: string): Promise<Task> => {
    const response = await apiClient.get<Task>(`/tasks/${id}`)
    return response.data
  },

  cancel: async (id: string): Promise<void> => {
    await apiClient.post(`/tasks/${id}/cancel`)
  },

  retry: async (id: string): Promise<Task> => {
    const response = await apiClient.post<Task>(`/tasks/${id}/retry`)
    return response.data
  },
}
