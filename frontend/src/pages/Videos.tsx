import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useVideos, useVideoUpload } from '../hooks'
import { VideoStatus } from '../api/videos'
import { Button, Input, Modal } from '../components/ui'
import { UploadZone, VideoList } from '../components/videos'

// 状态筛选选项
const statusOptions: { value: string; label: string }[] = [
  { value: '', label: '全部状态' },
  { value: 'uploaded', label: '已上传' },
  { value: 'analyzing', label: '分析中' },
  { value: 'rendering', label: '渲染中' },
  { value: 'rendered', label: '高光分析完成' },
  { value: 'analysis_failed', label: '分析失败' },
  { value: 'render_failed', label: '渲染失败' },
]

export default function Videos() {
  const queryClient = useQueryClient()
  const [showUploadModal, setShowUploadModal] = useState(false)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState<VideoStatus | ''>('')

  const { uploading, progress, error: uploadError, upload } = useVideoUpload()
  const { data, isLoading, error } = useVideos({
    search: search || undefined,
    status: statusFilter || undefined,
  })

  const handleDeleteSuccess = () => {
    queryClient.invalidateQueries({ queryKey: ['videos'] })
  }

  const handleFileSelect = (file: File) => {
    upload(file)
  }

  const handleUploadSuccess = () => {
    if (!uploading && progress === 100) {
      setTimeout(() => setShowUploadModal(false), 1500)
    }
  }

  // Close modal after successful upload
  if (!uploading && progress === 100 && showUploadModal) {
    handleUploadSuccess()
  }

  return (
    <div>
      {/* 页头 */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
        <h1 className="text-3xl font-bold text-white">视频管理</h1>
        <Button onClick={() => setShowUploadModal(true)}>
          <svg className="w-5 h-5 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
          </svg>
          上传视频
        </Button>
      </div>

      {/* 筛选 */}
      <div className="flex flex-col sm:flex-row gap-4 mb-6">
        <div className="flex-1 max-w-md">
          <Input
            placeholder="搜索视频..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value as VideoStatus | '')}
          className="px-4 py-2 bg-gray-800 border border-gray-700 rounded-lg text-white focus:outline-none focus:ring-2 focus:ring-indigo-500"
        >
          {statusOptions.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </div>

      {/* 视频列表 */}
      {isLoading ? (
        <div className="flex items-center justify-center py-12">
          <div className="text-gray-400">正在加载视频...</div>
        </div>
      ) : error ? (
        <div className="flex flex-col items-center justify-center py-12">
          <p className="text-gray-400 mb-4">无法加载视频</p>
          <Button variant="secondary" onClick={() => window.location.reload()}>
            重试
          </Button>
        </div>
      ) : data?.videos && data.videos.length > 0 ? (
        <VideoList videos={data.videos} onDeleteSuccess={handleDeleteSuccess} />
      ) : (
        <div className="flex flex-col items-center justify-center py-12 bg-gray-800/50 rounded-xl border border-gray-700">
          <svg className="w-16 h-16 text-gray-600 mb-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M15 10l4.553-2.276A1 1 0 0121 8.618v6.764a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z" />
          </svg>
          <p className="text-gray-400 mb-4">暂无视频</p>
          <Button onClick={() => setShowUploadModal(true)}>
            上传第一个视频
          </Button>
        </div>
      )}

      {/* 上传弹窗 */}
      <Modal
        isOpen={showUploadModal}
        onClose={() => !uploading && setShowUploadModal(false)}
        title="上传视频"
        closeOnOverlay={!uploading}
      >
        <UploadZone
          onFileSelect={handleFileSelect}
          uploading={uploading}
          progress={progress}
          error={uploadError}
        />
      </Modal>
    </div>
  )
}
