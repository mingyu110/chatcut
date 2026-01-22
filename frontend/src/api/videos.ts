import axios from 'axios'
import { apiClient } from './client'

export type VideoStatus =
  | 'pending'
  | 'uploaded'
  | 'upload_failed'
  | 'pre_analyzing'
  | 'analyzing'
  | 'pre_analysis_failed'
  | 'analysis_failed'
  | 'rendering'
  | 'rendered'
  | 'render_failed'

export type RenderStatus = 'rendering' | 'completed' | 'failed'

export interface Video {
  id: string
  name: string
  thumbnail_url: string | null
  video_url: string | null  // S3 presigned URL for playback
  duration: number | null
  status: VideoStatus
  render_status?: RenderStatus  // 渲染状态
  file_size: number
  created_at: string
  updated_at: string
}

export interface VideoListResponse {
  videos: Video[]
  total: number
  page: number
  page_size: number
}

export interface UploadUrlResponse {
  upload_url: string
  video_id: string
  expires_at: string
}

export interface VideoListParams {
  page?: number
  page_size?: number
  status?: VideoStatus
  search?: string
}

export interface Scene {
  id: string
  video_id: string
  start_time: number
  end_time: number
  thumbnail_url: string | null
  score: number
  tags: string[]
  description: string
}

export interface SceneQueryResponse {
  scenes: Scene[]
  query: string
  total: number
}

export type Resolution = '720p' | '1080p' | '4k'
export type VideoFormat = 'mp4' | 'webm'
export type TransitionEffect = 'none' | 'fade' | 'dissolve' | 'slide'
export type RenderTaskStatus = 'pending' | 'processing' | 'completed' | 'failed'

export interface SelectedScene {
  scene_id: string
  start_time: number
  end_time: number
  order: number
}

export interface RenderConfig {
  resolution: Resolution
  format: VideoFormat
  transition: TransitionEffect
}

export interface RenderRequest {
  scenes: SelectedScene[]
  config: RenderConfig
}

export interface RenderTask {
  id: string
  video_id: string
  status: RenderTaskStatus
  progress: number
  estimated_time: number | null
  output_url: string | null
  error_message: string | null
  created_at: string
  updated_at: string
}

export const videosApi = {
  getList: async (params: VideoListParams = {}): Promise<VideoListResponse> => {
    const response = await apiClient.get<VideoListResponse>('/videos', { params })
    return response.data
  },

  getById: async (id: string): Promise<Video> => {
    const response = await apiClient.get<Video>(`/videos/${id}`)
    return response.data
  },

  getUploadUrl: async (filename: string, fileSize: number, contentType: string, duration?: number): Promise<UploadUrlResponse> => {
    const response = await apiClient.post<UploadUrlResponse>('/videos/upload-url', {
      filename,
      file_size: fileSize,
      content_type: contentType,
      duration: duration || 0,
    })
    return response.data
  },

  uploadToS3: async (
    uploadUrl: string,
    file: File,
    onProgress?: (progress: number) => void
  ): Promise<void> => {
    await axios.put(uploadUrl, file, {
      headers: {
        'Content-Type': file.type,
      },
      onUploadProgress: (progressEvent) => {
        if (progressEvent.total && onProgress) {
          const progress = Math.round((progressEvent.loaded * 100) / progressEvent.total)
          onProgress(progress)
        }
      },
    })
  },

  confirmUpload: async (videoId: string): Promise<Video> => {
    const response = await apiClient.post<Video>(`/videos/${videoId}/confirm`)
    return response.data
  },

  delete: async (id: string): Promise<void> => {
    await apiClient.delete(`/videos/${id}`)
  },

  queryScenes: async (videoId: string, query: string): Promise<SceneQueryResponse> => {
    const response = await apiClient.post<SceneQueryResponse>(`/videos/${videoId}/query`, {
      query,
    })
    return response.data
  },

  createRenderTask: async (videoId: string, request: RenderRequest): Promise<RenderTask> => {
    const response = await apiClient.post<RenderTask>(`/videos/${videoId}/render`, request)
    return response.data
  },

  getRenderTask: async (videoId: string, taskId: string): Promise<RenderTask> => {
    const response = await apiClient.get<RenderTask>(`/videos/${videoId}/render/${taskId}`)
    return response.data
  },

  cancelRenderTask: async (videoId: string, taskId: string): Promise<void> => {
    await apiClient.post(`/videos/${videoId}/render/${taskId}/cancel`)
  },

  // 高光视频生成 API
  generateHighlights: async (videoId: string, prompt: string): Promise<HighlightGenerationResponse> => {
    const response = await apiClient.post<HighlightGenerationResponse>(`/videos/${videoId}/generate-highlights`, {
      prompt,
    })
    return response.data
  },

  getHighlightStatus: async (videoId: string): Promise<HighlightStatusResponse> => {
    const response = await apiClient.get<HighlightStatusResponse>(`/videos/${videoId}/highlight-status`)
    return response.data
  },

  // 高光视频渲染 API (设置较长超时，因为 Remotion Lambda 冷启动需要时间)
  renderHighlights: async (videoId: string, options?: RenderHighlightOptions): Promise<RenderHighlightResponse> => {
    const response = await apiClient.post<RenderHighlightResponse>(
      `/videos/${videoId}/render-highlights`,
      options || {},
      { timeout: 180000 }  // 3分钟超时
    )
    return response.data
  },

  getRenderStatus: async (videoId: string): Promise<RenderStatusResponse> => {
    const response = await apiClient.get<RenderStatusResponse>(`/videos/${videoId}/render-status`)
    return response.data
  },

  // 下载高光视频
  downloadHighlight: async (videoId: string): Promise<DownloadHighlightResponse> => {
    const response = await apiClient.get<DownloadHighlightResponse>(`/videos/${videoId}/download-highlight`)
    return response.data
  },
}

// 高光视频生成相关类型
export interface HighlightGenerationResponse {
  task_id: string
  video_id: string
  status: VideoStatus
  message: string
}

export interface HighlightSegment {
  start_time: number
  end_time: number
  description: string
  scene_type: 'Goal' | 'Climax' | 'Action' | 'Transition'
  duration: number
}

export interface HighlightStatusResponse {
  video_id: string
  status: VideoStatus
  progress: number
  output_url: string | null
  error_message: string | null
  // 分析完成后返回
  summary?: string
  highlight_count?: number
  highlights?: HighlightSegment[]
}

// 渲染 API 相关类型
export interface RenderHighlightOptions {
  resolution?: '720p' | '1080p' | '4k'
  transition?: 'none' | 'fade' | 'crossfade' | 'wipe'
}

export interface RenderHighlightResponse {
  render_id: string
  video_id: string
  status: 'rendering' | 'completed' | 'failed'
  message: string
}

export interface RenderStatusResponse {
  video_id: string
  render_id?: string
  status: 'not_started' | 'rendering' | 'completed' | 'failed' | 'unknown'
  progress: number
  output_url?: string
  error_message?: string
  message?: string
}

export interface DownloadHighlightResponse {
  video_id: string
  download_url: string
  filename: string
  expires_in: number
}
