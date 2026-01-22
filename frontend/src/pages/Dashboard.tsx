import { Link } from 'react-router-dom'
import { useVideos, useQuota } from '../hooks'
import { Card, CardHeader, CardBody, Button, Progress, StatCard } from '../components/ui'
import { RecentActivity } from '../components/dashboard'

export default function Dashboard() {
  const { data: videosData, isLoading: videosLoading } = useVideos()
  const { data: quota, isLoading: quotaLoading } = useQuota()

  // 计算视频统计数据 - 与 Videos 页面状态分类一致
  const videoCount = videosData?.videos?.length ?? 0
  // 已上传的视频数量
  const uploadedCount = videosData?.videos?.filter(v =>
    v.status === 'uploaded' || v.status === 'indexed' || v.status === 'pending'
  ).length ?? 0
  // 分析中的视频数量
  const analyzingCount = videosData?.videos?.filter(v =>
    v.status === 'pre_analyzing' || v.status === 'analyzing'
  ).length ?? 0
  // 渲染中的视频数量
  const renderingCount = videosData?.videos?.filter(v =>
    v.status === 'rendering'
  ).length ?? 0
  // 高光分析完成的视频数量
  const completedCount = videosData?.videos?.filter(v => v.status === 'rendered').length ?? 0
  // 渲染完成的视频数量
  const renderCompletedCount = videosData?.videos?.filter(v => v.render_status === 'completed').length ?? 0

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-3xl font-bold text-white">管理面板</h1>
        <Link to="/videos">
          <Button>上传视频</Button>
        </Link>
      </div>

      {/* 统计卡片 - 与 Videos 页面状态一致 */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-6 mb-6">
        <StatCard
          title="已上传"
          value={videosLoading ? '-' : uploadedCount}
          icon={
            <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
            </svg>
          }
        />
        <StatCard
          title="分析中"
          value={videosLoading ? '-' : analyzingCount}
          icon={
            <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
            </svg>
          }
        />
        <StatCard
          title="渲染中"
          value={videosLoading ? '-' : renderingCount}
          icon={
            <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
            </svg>
          }
        />
        <StatCard
          title="高光分析完成"
          value={videosLoading ? '-' : completedCount}
          icon={
            <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
          }
        />
        <StatCard
          title="渲染完成"
          value={videosLoading ? '-' : renderCompletedCount}
          icon={
            <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 4v16M17 4v16M3 8h4m10 0h4M3 12h18M3 16h4m10 0h4M4 20h16a1 1 0 001-1V5a1 1 0 00-1-1H4a1 1 0 00-1 1v14a1 1 0 001 1z" />
            </svg>
          }
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* 配额部分 */}
        <div className="lg:col-span-2">
          <Card>
            <CardHeader>
              <h2 className="text-lg font-semibold text-white">使用配额</h2>
            </CardHeader>
            <CardBody>
              {quotaLoading ? (
                <p className="text-gray-400">加载中...</p>
              ) : quota ? (
                <div className="space-y-6">
                  <div>
                    <div className="flex justify-between mb-2">
                      <span className="text-sm text-gray-400">存储空间</span>
                      <span className="text-sm text-gray-400">
                        {(quota.storage.used_mb / 1024).toFixed(1)} / {(quota.storage.limit_mb / 1024).toFixed(0)} GB
                      </span>
                    </div>
                    <Progress
                      value={quota.storage.used_mb}
                      max={quota.storage.limit_mb}
                      color={quota.storage.used_mb / quota.storage.limit_mb > 0.8 ? 'danger' : 'primary'}
                    />
                  </div>
                  <div>
                    <div className="flex justify-between mb-2">
                      <span className="text-sm text-gray-400">接口调用</span>
                      <span className="text-sm text-gray-400">
                        {quota.api_calls.used.toLocaleString()} / {quota.api_calls.limit.toLocaleString()}
                      </span>
                    </div>
                    <Progress
                      value={quota.api_calls.used}
                      max={quota.api_calls.limit}
                      color={quota.api_calls.used / quota.api_calls.limit > 0.8 ? 'warning' : 'success'}
                    />
                  </div>
                  <div>
                    <div className="flex justify-between mb-2">
                      <span className="text-sm text-gray-400">渲染次数</span>
                      <span className="text-sm text-gray-400">
                        {quota.renders.used} / {quota.renders.limit}
                      </span>
                    </div>
                    <Progress
                      value={quota.renders.used}
                      max={quota.renders.limit}
                      color={quota.renders.used / quota.renders.limit > 0.8 ? 'warning' : 'primary'}
                    />
                  </div>
                </div>
              ) : (
                <p className="text-gray-400">配额数据不可用</p>
              )}
            </CardBody>
          </Card>
        </div>

        {/* 最近活动 */}
        <div>
          <RecentActivity />
        </div>
      </div>
    </div>
  )
}
