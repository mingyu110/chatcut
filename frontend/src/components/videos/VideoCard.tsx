import { Link } from 'react-router-dom'
import { Video, VideoStatus } from '../../api/videos'
import { LazyImage } from '../ui/LazyImage'

// 状态配置 - 符合业务流程：上传 → 预分析 → 已索引(可查询)
const statusConfig: Record<string, { label: string; color: string; bgColor: string }> = {
  pending: { label: 'Pending', color: 'text-gray-400', bgColor: 'bg-gray-400/10' },
  uploaded: { label: 'Uploaded', color: 'text-blue-400', bgColor: 'bg-blue-400/10' },
  pre_analyzing: { label: 'Pre-analyzing', color: 'text-yellow-400', bgColor: 'bg-yellow-400/10' },
  indexed: { label: 'Indexed', color: 'text-green-400', bgColor: 'bg-green-400/10' },
  pre_analysis_failed: { label: 'Analysis Failed', color: 'text-red-400', bgColor: 'bg-red-400/10' },
}

const defaultStatus = { label: 'Unknown', color: 'text-gray-400', bgColor: 'bg-gray-400/10' }

function formatDuration(seconds: number | null): string {
  if (!seconds) return '--:--'
  const mins = Math.floor(seconds / 60)
  const secs = seconds % 60
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`
  }
  if (bytes < 1024 * 1024 * 1024) {
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  }
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`
}

interface VideoCardProps {
  video: Video
  onClick?: () => void
}

export function VideoCard({ video, onClick }: VideoCardProps) {
  const status = statusConfig[video.status] || defaultStatus

  const content = (
    <div className="bg-gray-800 rounded-lg border border-gray-700 overflow-hidden hover:border-gray-600 transition-colors group">
      {/* Thumbnail */}
      <div className="relative aspect-video bg-gray-900">
        {video.thumbnail_url ? (
          <LazyImage
            src={video.thumbnail_url}
            alt={video.name}
            className="w-full h-full"
          />
        ) : (
          <div className="w-full h-full flex items-center justify-center">
            <svg className="w-12 h-12 text-gray-700" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M15 10l4.553-2.276A1 1 0 0121 8.618v6.764a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z" />
            </svg>
          </div>
        )}

        {/* Duration badge */}
        {video.duration && (
          <div className="absolute bottom-2 right-2 px-2 py-0.5 bg-black/80 rounded text-xs text-white">
            {formatDuration(video.duration)}
          </div>
        )}

        {/* Status indicator for pre-analyzing */}
        {video.status === 'pre_analyzing' && (
          <div className="absolute inset-0 bg-black/50 flex items-center justify-center">
            <div className="flex items-center gap-2 text-yellow-400">
              <svg className="w-5 h-5 animate-spin" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
              </svg>
              <span className="text-sm font-medium">Pre-analyzing...</span>
            </div>
          </div>
        )}

        {/* Play button overlay - only for indexed videos */}
        {video.status === 'indexed' && (
          <div className="absolute inset-0 bg-black/0 group-hover:bg-black/30 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-all">
            <div className="w-12 h-12 bg-white/90 rounded-full flex items-center justify-center">
              <svg className="w-5 h-5 text-gray-900 ml-1" fill="currentColor" viewBox="0 0 24 24">
                <path d="M8 5v14l11-7z" />
              </svg>
            </div>
          </div>
        )}
      </div>

      {/* Info */}
      <div className="p-4">
        <h3 className="text-white font-medium truncate mb-2" title={video.name}>
          {video.name}
        </h3>
        <div className="flex items-center justify-between">
          <span className={`text-xs px-2 py-1 rounded-full ${status.color} ${status.bgColor}`}>
            {status.label}
          </span>
          <span className="text-xs text-gray-500">
            {formatFileSize(video.file_size)}
          </span>
        </div>
      </div>
    </div>
  )

  if (onClick) {
    return (
      <button onClick={onClick} className="w-full text-left">
        {content}
      </button>
    )
  }

  // Only indexed videos can be clicked to view details
  if (video.status === 'indexed') {
    return (
      <Link to={`/videos/${video.id}`}>
        {content}
      </Link>
    )
  }

  return content
}
