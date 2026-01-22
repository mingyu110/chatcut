import { useRef, useState, useEffect, useCallback } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useVideo } from '../hooks'
import { videosApi, HighlightStatusResponse, RenderStatusResponse } from '../api/videos'
import { Button, Card, CardHeader, CardBody, Progress } from '../components/ui'

function formatDuration(seconds: number | null): string {
  if (!seconds) return '--:--'
  const totalSecs = Math.floor(seconds)
  const mins = Math.floor(totalSecs / 60)
  const secs = totalSecs % 60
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

// 状态显示配置 - 匹配后端实际状态值
const statusConfig: Record<string, { label: string; color: string }> = {
  // 上传流程
  pending: { label: '待处理', color: 'text-gray-400' },
  uploaded: { label: '已上传', color: 'text-blue-400' },
  indexed: { label: '已上传', color: 'text-blue-400' },  // 兼容旧数据
  upload_failed: { label: '上传失败', color: 'text-red-400' },
  // 分析流程
  pre_analyzing: { label: '分析中', color: 'text-yellow-400' },
  analyzing: { label: '分析中', color: 'text-yellow-400' },
  pre_analysis_failed: { label: '分析失败', color: 'text-red-400' },
  analysis_failed: { label: '分析失败', color: 'text-red-400' },
  // 渲染流程
  rendering: { label: '渲染中', color: 'text-orange-400' },
  rendered: { label: '高光分析完成', color: 'text-green-400' },
  render_failed: { label: '渲染失败', color: 'text-red-400' },
}

// 示例提示词
const examplePrompts = [
  '提取视频中最精彩的进球/得分瞬间/高潮时刻',
]

export default function VideoDetail() {
  const { id } = useParams<{ id: string }>()
  const videoRef = useRef<HTMLVideoElement>(null)
  const [prompt, setPrompt] = useState('')
  const [isGenerating, setIsGenerating] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const { data: video, isLoading, error: loadError, refetch } = useVideo(id!)

  // 高光分析状态轮询
  const [highlightStatus, setHighlightStatus] = useState<HighlightStatusResponse | null>(null)
  const [isPolling, setIsPolling] = useState(false)

  // 渲染状态
  const [renderStatus, setRenderStatus] = useState<RenderStatusResponse | null>(null)
  const [isRendering, setIsRendering] = useState(false)
  const [isRenderPolling, setIsRenderPolling] = useState(false)
  const [renderError, setRenderError] = useState<string | null>(null)

  // 下载状态
  const [isDownloading, setIsDownloading] = useState(false)

  // 检查是否正在处理中
  const isProcessingStatus = video?.status === 'analyzing' || video?.status === 'pre_analyzing' || video?.status === 'rendering'

  // 轮询状态更新
  const pollStatus = useCallback(async () => {
    if (!id) return
    try {
      const status = await videosApi.getHighlightStatus(id)
      setHighlightStatus(status)

      // 如果状态变为完成或失败，停止轮询并刷新视频数据
      if (status.status === 'rendered' || status.status.includes('failed')) {
        setIsPolling(false)
        refetch()
      }
    } catch (err) {
      console.error('Failed to poll highlight status:', err)
    }
  }, [id, refetch])

  // 当状态变为处理中时开始轮询
  useEffect(() => {
    if (isProcessingStatus && !isPolling) {
      setIsPolling(true)
      pollStatus() // 立即获取一次状态
    }
  }, [isProcessingStatus, isPolling, pollStatus])

  // 页面加载时如果已完成，获取高光结果
  useEffect(() => {
    if (video?.status === 'rendered' && !highlightStatus) {
      pollStatus()
    }
  }, [video?.status, highlightStatus, pollStatus])

  // 轮询定时器
  useEffect(() => {
    if (!isPolling) return

    const interval = setInterval(pollStatus, 3000) // 每3秒轮询一次
    return () => clearInterval(interval)
  }, [isPolling, pollStatus])

  // 渲染状态轮询
  const pollRenderStatus = useCallback(async () => {
    if (!id) return
    try {
      const status = await videosApi.getRenderStatus(id)
      setRenderStatus(status)

      if (status.status === 'completed' || status.status === 'failed') {
        setIsRenderPolling(false)
        setIsRendering(false)
      }
    } catch (err) {
      console.error('Failed to poll render status:', err)
    }
  }, [id])

  // 渲染轮询定时器
  useEffect(() => {
    if (!isRenderPolling) return

    const interval = setInterval(pollRenderStatus, 2000)
    return () => clearInterval(interval)
  }, [isRenderPolling, pollRenderStatus])

  // 页面加载时检查渲染状态
  useEffect(() => {
    if (id && highlightStatus?.status === 'rendered') {
      pollRenderStatus()
    }
  }, [id, highlightStatus?.status, pollRenderStatus])

  // 开始渲染
  const handleRender = async () => {
    if (!id) return

    setIsRendering(true)
    setRenderError(null)

    try {
      await videosApi.renderHighlights(id, { resolution: '1080p', transition: 'crossfade' })
      setIsRenderPolling(true)
      pollRenderStatus()
    } catch (err) {
      setRenderError(err instanceof Error ? err.message : '渲染失败，请重试')
      setIsRendering(false)
    }
  }

  // 下载高光视频
  const handleDownload = async () => {
    if (!id) return

    setIsDownloading(true)
    try {
      const response = await videosApi.downloadHighlight(id)
      // 使用返回的 presigned URL 触发下载
      const link = document.createElement('a')
      link.href = response.download_url
      link.download = response.filename
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
    } catch (err) {
      console.error('Download failed:', err)
      setRenderError(err instanceof Error ? err.message : '下载失败，请重试')
    } finally {
      setIsDownloading(false)
    }
  }

  const handleGenerate = async () => {
    if (!prompt.trim() || !id) return

    setIsGenerating(true)
    setError(null)

    try {
      await videosApi.generateHighlights(id, prompt)
      // 刷新视频数据并开始轮询
      refetch()
      setIsPolling(true)
      setHighlightStatus(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : '生成失败，请重试')
    } finally {
      setIsGenerating(false)
    }
  }

  const handleExampleClick = (example: string) => {
    setPrompt(example)
  }

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-12">
        <div className="text-gray-400">加载中...</div>
      </div>
    )
  }

  if (loadError || !video) {
    return (
      <div className="flex flex-col items-center justify-center py-12">
        <p className="text-gray-400 mb-4">视频未找到</p>
        <Link to="/videos">
          <Button variant="secondary">返回视频列表</Button>
        </Link>
      </div>
    )
  }

  // 优先使用 highlightStatus 的状态（更实时），避免 refetch 延迟
  const displayStatus = highlightStatus?.status || video.status
  const status = statusConfig[displayStatus] || { label: displayStatus, color: 'text-gray-400' }
  // 可以生成高光的状态（已上传、待处理、indexed 兼容旧数据、处理失败后重试）
  const isFailed = video.status.includes('failed')
  const canGenerate = video.status === 'uploaded' || video.status === 'indexed' || video.status === 'pending' || isFailed
  // 使用 highlightStatus?.status 作为补充判断，避免 refetch 延迟导致需要刷新页面
  const isCompleted = video.status === 'rendered' || highlightStatus?.status === 'rendered'
  // 只有在未完成时才显示处理中状态
  const isProcessing = !isCompleted && (video.status === 'analyzing' || video.status === 'pre_analyzing' || video.status === 'rendering')

  return (
    <div>
      {/* Header */}
      <div className="flex items-center gap-4 mb-6">
        <Link to="/videos" className="text-gray-400 hover:text-white transition-colors">
          <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 19l-7-7m0 0l7-7m-7 7h18" />
          </svg>
        </Link>
        <h1 className="text-2xl font-bold text-white truncate">{video.name}</h1>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* 左侧 - 视频播放器和提示词输入 */}
        <div className="lg:col-span-2 space-y-6">
          {/* 视频播放器 */}
          <div className="bg-black rounded-lg overflow-hidden aspect-video">
            {video.video_url ? (
              <video
                ref={videoRef}
                className="w-full h-full"
                controls
                poster={video.thumbnail_url || undefined}
                src={video.video_url}
              >
                您的浏览器不支持视频播放
              </video>
            ) : (
              <div className="w-full h-full flex items-center justify-center text-gray-500">
                <div className="text-center">
                  <svg className="w-16 h-16 mx-auto mb-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M15 10l4.553-2.276A1 1 0 0121 8.618v6.764a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z" />
                  </svg>
                  <p>视频预览不可用</p>
                </div>
              </div>
            )}
          </div>

          {/* 高光分析输入 */}
          {canGenerate && (
            <Card>
              <CardHeader>
                <h2 className="text-lg font-semibold text-white">
                  {isFailed ? '重新分析高光视频' : '分析高光视频'}
                </h2>
              </CardHeader>
              <CardBody>
                <div className="space-y-4">
                  {isFailed && (
                    <div className="p-3 bg-red-900/30 border border-red-700/50 rounded-lg text-red-300 text-sm">
                      上次处理失败，请重新尝试分析。
                    </div>
                  )}
                  <div>
                    <label className="block text-sm text-gray-400 mb-2">
                      请描述您想要的高光类型：
                    </label>
                    <textarea
                      value={prompt}
                      onChange={(e) => setPrompt(e.target.value)}
                      placeholder="例如：请帮我剪辑本视频的高光时刻合集..."
                      className="w-full px-4 py-3 bg-gray-800 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-indigo-500 resize-none"
                      rows={3}
                    />
                  </div>

                  {/* 示例提示词 */}
                  <div>
                    <p className="text-sm text-gray-500 mb-2">示例提示词：</p>
                    <div className="flex flex-wrap gap-2">
                      {examplePrompts.map((example, idx) => (
                        <button
                          key={idx}
                          onClick={() => handleExampleClick(example)}
                          className="px-3 py-1 text-sm bg-gray-700 hover:bg-gray-600 text-gray-300 rounded-full transition-colors"
                        >
                          {example}
                        </button>
                      ))}
                    </div>
                  </div>

                  {error && (
                    <div className="p-3 bg-red-900/50 border border-red-700 rounded-lg text-red-300 text-sm">
                      {error}
                    </div>
                  )}

                  <Button
                    variant="primary"
                    className="w-full"
                    onClick={handleGenerate}
                    loading={isGenerating}
                    disabled={!prompt.trim() || isGenerating}
                  >
                    开始高光视频分析
                  </Button>
                </div>
              </CardBody>
            </Card>
          )}

          {/* 处理中状态 */}
          {isProcessing && (
            <Card>
              <CardHeader>
                <h2 className="text-lg font-semibold text-white">
                  {video.status === 'analyzing' || video.status === 'pre_analyzing'
                    ? '正在分析视频...'
                    : '正在渲染高光视频...'}
                </h2>
              </CardHeader>
              <CardBody>
                <div className="space-y-4">
                  <Progress
                    value={highlightStatus?.progress ?? (video.status === 'analyzing' ? 30 : 60)}
                    className="h-2"
                  />
                  <div className="flex justify-between items-center">
                    <p className="text-gray-400 text-sm">
                      {video.status === 'analyzing' || video.status === 'pre_analyzing'
                        ? 'AI 正在分析视频内容，识别高光时刻...'
                        : '正在使用 Remotion 渲染高光视频合集...'}
                    </p>
                    <span className="text-indigo-400 text-sm font-medium">
                      {highlightStatus?.progress ?? 0}%
                    </span>
                  </div>
                </div>
              </CardBody>
            </Card>
          )}

          {/* 完成状态 */}
          {isCompleted && (
            <Card>
              <CardHeader>
                <h2 className="text-lg font-semibold text-green-400">高光分析完成</h2>
              </CardHeader>
              <CardBody>
                <div className="space-y-4">
                  {highlightStatus?.summary && (
                    <p className="text-gray-300">{highlightStatus.summary}</p>
                  )}
                  {highlightStatus?.highlights && highlightStatus.highlights.length > 0 && (
                    <div className="space-y-3">
                      <p className="text-sm text-gray-400">
                        发现 {highlightStatus.highlight_count} 个高光片段：
                      </p>
                      <div className="max-h-64 overflow-y-auto space-y-2">
                        {highlightStatus.highlights.map((highlight, idx) => (
                          <div
                            key={idx}
                            className="p-3 bg-gray-800 rounded-lg border border-gray-700 hover:border-indigo-500 transition-colors cursor-pointer"
                            onClick={() => {
                              if (videoRef.current) {
                                videoRef.current.currentTime = highlight.start_time
                                videoRef.current.play()
                              }
                            }}
                          >
                            <div className="flex items-center justify-between mb-1">
                              <span className="text-indigo-400 text-sm font-medium">
                                {formatDuration(Math.floor(highlight.start_time))} - {formatDuration(Math.floor(highlight.end_time))}
                              </span>
                              <span className={`text-xs px-2 py-0.5 rounded ${
                                highlight.scene_type === 'Goal' ? 'bg-green-900/50 text-green-300' :
                                highlight.scene_type === 'Climax' ? 'bg-red-900/50 text-red-300' :
                                highlight.scene_type === 'Action' ? 'bg-yellow-900/50 text-yellow-300' :
                                'bg-gray-700 text-gray-400'
                              }`}>
                                {highlight.scene_type === 'Goal' ? '进球' : highlight.scene_type === 'Climax' ? '高潮' : highlight.scene_type === 'Action' ? '动作' : '过渡'}
                              </span>
                            </div>
                            <p className="text-gray-300 text-sm">{highlight.description}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </CardBody>
            </Card>
          )}

        </div>

        {/* 右侧 - 视频信息 */}
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <h2 className="text-lg font-semibold text-white">视频信息</h2>
            </CardHeader>
            <CardBody>
              <dl className="space-y-4">
                <div>
                  <dt className="text-sm text-gray-400">状态</dt>
                  <dd className={`text-sm font-medium ${status.color}`}>
                    {status.label}
                  </dd>
                </div>
                <div>
                  <dt className="text-sm text-gray-400">时长</dt>
                  <dd className="text-sm text-white">{formatDuration(video.duration)}</dd>
                </div>
                <div>
                  <dt className="text-sm text-gray-400">文件大小</dt>
                  <dd className="text-sm text-white">{formatFileSize(video.file_size)}</dd>
                </div>
                <div>
                  <dt className="text-sm text-gray-400">上传时间</dt>
                  <dd className="text-sm text-white">
                    {new Date(video.created_at).toLocaleDateString('zh-CN')}
                  </dd>
                </div>
              </dl>
            </CardBody>
          </Card>

          {/* 渲染成片区域 - 仅在高光分析完成后显示 */}
          {isCompleted && highlightStatus?.highlights && highlightStatus.highlights.length > 0 && (
            <Card>
              <CardBody className="space-y-4">
                {/* 渲染完成 - 显示预览和下载 */}
                {renderStatus?.status === 'completed' && renderStatus.output_url && (
                  <div className="space-y-3">
                    <p className="text-green-400 text-sm font-medium">渲染完成</p>
                    <video
                      className="w-full rounded-lg"
                      controls
                      src={renderStatus.output_url}
                    />
                    <Button
                      variant="secondary"
                      className="w-full"
                      onClick={handleDownload}
                      loading={isDownloading}
                      disabled={isDownloading}
                    >
                      <svg className="w-5 h-5 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
                      </svg>
                      {isDownloading ? '准备下载...' : '下载高光视频'}
                    </Button>
                  </div>
                )}

                {/* 渲染中 - 显示进度 */}
                {(isRendering || renderStatus?.status === 'rendering') && (
                  <div className="space-y-3">
                    <p className="text-orange-400 text-sm font-medium">正在渲染高光视频...</p>
                    <Progress value={renderStatus?.progress || 0} className="h-2" />
                    <p className="text-gray-400 text-xs text-center">{renderStatus?.progress || 0}%</p>
                  </div>
                )}

                {/* 渲染失败 */}
                {renderStatus?.status === 'failed' && (
                  <div className="p-3 bg-red-900/30 border border-red-700/50 rounded-lg text-red-300 text-sm">
                    渲染失败: {renderStatus.error_message || '未知错误'}
                  </div>
                )}

                {renderError && (
                  <div className="p-3 bg-red-900/30 border border-red-700/50 rounded-lg text-red-300 text-sm">
                    {renderError}
                  </div>
                )}

                {/* 开始渲染按钮 - 未开始或失败后可重试 */}
                {(!renderStatus || renderStatus.status === 'not_started' || renderStatus.status === 'failed') && !isRendering && (
                  <Button
                    variant="primary"
                    className="w-full"
                    onClick={handleRender}
                    loading={isRendering}
                  >
                    <svg className="w-5 h-5 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M14.752 11.168l-3.197-2.132A1 1 0 0010 9.87v4.263a1 1 0 001.555.832l3.197-2.132a1 1 0 000-1.664z" />
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                    </svg>
                    {renderStatus?.status === 'failed' ? '重新渲染' : '点击高光视频渲染成片'}
                  </Button>
                )}
              </CardBody>
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}
