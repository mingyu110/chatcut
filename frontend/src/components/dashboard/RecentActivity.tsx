import { useRecentActivity } from '../../hooks'
import { Card, CardHeader, CardBody } from '../ui'

const typeIcons = {
  upload: (
    <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
    </svg>
  ),
  query: (
    <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
    </svg>
  ),
  render: (
    <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M14.752 11.168l-3.197-2.132A1 1 0 0010 9.87v4.263a1 1 0 001.555.832l3.197-2.132a1 1 0 000-1.664z" />
      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
    </svg>
  ),
}

const statusColors = {
  completed: 'text-green-400 bg-green-400/10',
  processing: 'text-yellow-400 bg-yellow-400/10',
  failed: 'text-red-400 bg-red-400/10',
}

const statusLabels = {
  completed: '已完成',
  processing: '处理中',
  failed: '失败',
}

function formatTimeAgo(dateString: string): string {
  const date = new Date(dateString)
  const now = new Date()
  const diffMs = now.getTime() - date.getTime()
  const diffMins = Math.floor(diffMs / 60000)
  const diffHours = Math.floor(diffMins / 60)
  const diffDays = Math.floor(diffHours / 24)

  if (diffMins < 1) return '刚刚'
  if (diffMins < 60) return `${diffMins} 分钟前`
  if (diffHours < 24) return `${diffHours} 小时前`
  return `${diffDays} 天前`
}

export function RecentActivity() {
  const { data: activities, isLoading, error } = useRecentActivity(5)

  return (
    <Card>
      <CardHeader>
        <h2 className="text-lg font-semibold text-white">最近活动</h2>
      </CardHeader>
      <CardBody className="p-0">
        {isLoading ? (
          <div className="p-6 text-center text-gray-400">加载中...</div>
        ) : error ? (
          <div className="p-6 text-center text-gray-400">暂无活动数据</div>
        ) : activities && activities.length > 0 ? (
          <ul className="divide-y divide-gray-700">
            {activities.map((activity) => (
              <li key={activity.id} className="px-6 py-4 hover:bg-gray-700/50 transition-colors">
                <div className="flex items-center gap-4">
                  <div className="p-2 bg-gray-700/50 rounded-lg text-indigo-400">
                    {typeIcons[activity.type]}
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-white truncate">
                      {activity.title}
                    </p>
                    {activity.video_name && (
                      <p className="text-sm text-gray-400 truncate">
                        {activity.video_name}
                      </p>
                    )}
                  </div>
                  <div className="flex flex-col items-end gap-1">
                    <span
                      className={`text-xs px-2 py-1 rounded-full ${statusColors[activity.status]}`}
                    >
                      {statusLabels[activity.status]}
                    </span>
                    <span className="text-xs text-gray-500">
                      {formatTimeAgo(activity.created_at)}
                    </span>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <div className="p-6 text-center text-gray-400">暂无最近活动</div>
        )}
      </CardBody>
    </Card>
  )
}
