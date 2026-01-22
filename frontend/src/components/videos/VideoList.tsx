import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Video, videosApi } from '../../api/videos'
import { toast } from '../../stores'

// 状态配置 - 匹配后端实际状态值
const statusConfig: Record<string, { label: string; color: string; bgColor: string }> = {
  // 上传流程
  pending: { label: '待处理', color: 'text-gray-400', bgColor: 'bg-gray-400/10' },
  uploaded: { label: '已上传', color: 'text-blue-400', bgColor: 'bg-blue-400/10' },
  indexed: { label: '已上传', color: 'text-blue-400', bgColor: 'bg-blue-400/10' },  // 兼容旧数据
  upload_failed: { label: '上传失败', color: 'text-red-400', bgColor: 'bg-red-400/10' },
  // 分析流程
  pre_analyzing: { label: '分析中', color: 'text-yellow-400', bgColor: 'bg-yellow-400/10' },
  analyzing: { label: '分析中', color: 'text-yellow-400', bgColor: 'bg-yellow-400/10' },
  pre_analysis_failed: { label: '分析失败', color: 'text-red-400', bgColor: 'bg-red-400/10' },
  analysis_failed: { label: '分析失败', color: 'text-red-400', bgColor: 'bg-red-400/10' },
  // 渲染流程
  rendering: { label: '渲染中', color: 'text-orange-400', bgColor: 'bg-orange-400/10' },
  rendered: { label: '高光分析完成', color: 'text-green-400', bgColor: 'bg-green-400/10' },
  render_failed: { label: '渲染失败', color: 'text-red-400', bgColor: 'bg-red-400/10' },
}

const defaultStatus = { label: '未知', color: 'text-gray-400', bgColor: 'bg-gray-400/10' }

function formatFileSize(bytes: number): string {
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`
  }
  if (bytes < 1024 * 1024 * 1024) {
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  }
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`
}

function formatDuration(seconds: number | null): string {
  if (!seconds) return '--:--'
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

function formatDate(dateString: string | null): string {
  if (!dateString) return '-'
  try {
    const date = new Date(dateString)
    return date.toLocaleString('zh-CN', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return dateString
  }
}

function getFileType(filename: string): string {
  const ext = filename.split('.').pop()?.toLowerCase() || ''
  return ext.toUpperCase() || '未知'
}

interface VideoListProps {
  videos: Video[]
  onDeleteSuccess?: () => void
}

export function VideoList({ videos, onDeleteSuccess }: VideoListProps) {
  const navigate = useNavigate()
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set())
  const [isDeleting, setIsDeleting] = useState(false)

  const allSelected = videos.length > 0 && selectedIds.size === videos.length
  const someSelected = selectedIds.size > 0

  const toggleSelectAll = () => {
    if (allSelected) {
      setSelectedIds(new Set())
    } else {
      setSelectedIds(new Set(videos.map((v) => v.id)))
    }
  }

  const toggleSelect = (id: string) => {
    const newSelected = new Set(selectedIds)
    if (newSelected.has(id)) {
      newSelected.delete(id)
    } else {
      newSelected.add(id)
    }
    setSelectedIds(newSelected)
  }

  const handleDeleteSelected = async () => {
    if (selectedIds.size === 0) return

    const confirmDelete = window.confirm(
      `确定要删除选中的 ${selectedIds.size} 个视频吗？`
    )
    if (!confirmDelete) return

    setIsDeleting(true)
    try {
      const deletePromises = Array.from(selectedIds).map((id) =>
        videosApi.delete(id).catch((err) => {
          console.error(`删除视频失败 ${id}:`, err)
          return null
        })
      )

      await Promise.all(deletePromises)
      toast.success(`已删除 ${selectedIds.size} 个视频`)
      setSelectedIds(new Set())
      onDeleteSuccess?.()
    } catch (error) {
      toast.error('删除部分视频失败')
    } finally {
      setIsDeleting(false)
    }
  }

  return (
    <div className="bg-gray-800 rounded-lg border border-gray-700 overflow-hidden">
      {/* 操作栏 */}
      {someSelected && (
        <div className="flex items-center justify-between px-4 py-3 bg-indigo-900/30 border-b border-gray-700">
          <span className="text-sm text-indigo-300">
            已选择 {selectedIds.size} 个视频
          </span>
          <div className="flex items-center gap-2">
            {/* 单选时显示视频处理按钮 */}
            {selectedIds.size === 1 && (
              <button
                onClick={() => {
                  const selectedId = Array.from(selectedIds)[0]
                  navigate(`/videos/${selectedId}`)
                }}
                className="flex items-center gap-2 px-3 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white text-sm rounded transition-colors"
              >
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M14.752 11.168l-3.197-2.132A1 1 0 0010 9.87v4.263a1 1 0 001.555.832l3.197-2.132a1 1 0 000-1.664z" />
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                </svg>
                视频处理
              </button>
            )}
            <button
              onClick={handleDeleteSelected}
              disabled={isDeleting}
              className="flex items-center gap-2 px-3 py-1.5 bg-red-600 hover:bg-red-700 disabled:bg-red-800 disabled:cursor-not-allowed text-white text-sm rounded transition-colors"
            >
              {isDeleting ? (
                <>
                  <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                  </svg>
                  删除中...
                </>
              ) : (
                <>
                  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                  </svg>
                  删除选中
                </>
              )}
            </button>
          </div>
        </div>
      )}

      {/* 表头 */}
      <div className="grid grid-cols-12 gap-4 px-4 py-3 bg-gray-900/50 text-sm font-medium text-gray-400 border-b border-gray-700">
        <div className="col-span-1 flex items-center">
          <input
            type="checkbox"
            checked={allSelected}
            onChange={toggleSelectAll}
            className="w-4 h-4 rounded border-gray-600 bg-gray-700 text-indigo-500 focus:ring-indigo-500 focus:ring-offset-gray-800"
          />
        </div>
        <div className="col-span-3">名称</div>
        <div className="col-span-1 text-center">格式</div>
        <div className="col-span-2 text-center">大小</div>
        <div className="col-span-1 text-center">时长</div>
        <div className="col-span-2 text-center">上传时间</div>
        <div className="col-span-2 text-center">状态</div>
      </div>

      {/* 表格内容 */}
      <div className="divide-y divide-gray-700">
        {videos.map((video) => {
          const status = statusConfig[video.status] || defaultStatus
          const fileType = getFileType(video.name)
          const isSelected = selectedIds.has(video.id)

          return (
            <div
              key={video.id}
              className="grid grid-cols-12 gap-4 px-4 py-3 items-center hover:bg-gray-700/50 transition-colors"
            >
              {/* 复选框 */}
              <div className="col-span-1 flex items-center">
                <input
                  type="checkbox"
                  checked={isSelected}
                  onChange={() => toggleSelect(video.id)}
                  className="w-4 h-4 rounded border-gray-600 bg-gray-700 text-indigo-500 focus:ring-indigo-500 focus:ring-offset-gray-800"
                />
              </div>

              {/* 名称 */}
              <div className="col-span-3 flex items-center gap-3">
                <div className="w-8 h-8 bg-gray-700 rounded flex items-center justify-center flex-shrink-0">
                  <svg className="w-4 h-4 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M15 10l4.553-2.276A1 1 0 0121 8.618v6.764a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z" />
                  </svg>
                </div>
                <span className="text-white truncate" title={video.name}>
                  {video.name}
                </span>
              </div>

              {/* 格式 */}
              <div className="col-span-1 text-center flex items-center justify-center">
                <span className="text-xs px-2 py-1 bg-gray-700 rounded text-gray-300">
                  {fileType}
                </span>
              </div>

              {/* 大小 */}
              <div className="col-span-2 text-center text-gray-400 text-sm flex items-center justify-center">
                {formatFileSize(video.file_size)}
              </div>

              {/* 时长 */}
              <div className="col-span-1 text-center text-gray-400 text-sm flex items-center justify-center">
                {formatDuration(video.duration)}
              </div>

              {/* 上传时间 */}
              <div className="col-span-2 text-center text-gray-400 text-sm flex items-center justify-center">
                {formatDate(video.created_at)}
              </div>

              {/* 状态 */}
              <div className="col-span-2 text-center flex items-center justify-center">
                <span className={`text-xs px-2 py-1 rounded-full ${status.color} ${status.bgColor}`}>
                  {status.label}
                </span>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
