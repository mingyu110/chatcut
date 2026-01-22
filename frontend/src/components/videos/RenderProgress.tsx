import { RenderTask } from '../../api/videos'
import { Button, Progress } from '../ui'

interface RenderProgressProps {
  task: RenderTask
  onCancel: () => void
  onDownload: () => void
  onPreview: () => void
}

function formatEstimatedTime(seconds: number | null): string {
  if (!seconds) return '--:--'
  if (seconds < 60) return `${Math.ceil(seconds)}s`
  const mins = Math.floor(seconds / 60)
  const secs = seconds % 60
  return `${mins}m ${secs}s`
}

export function RenderProgress({ task, onCancel, onDownload, onPreview }: RenderProgressProps) {
  const isProcessing = task.status === 'pending' || task.status === 'processing'
  const isCompleted = task.status === 'completed'
  const isFailed = task.status === 'failed'

  return (
    <div className="space-y-4">
      {/* Status header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          {isProcessing && (
            <div className="w-3 h-3 bg-yellow-400 rounded-full animate-pulse" />
          )}
          {isCompleted && (
            <div className="w-3 h-3 bg-green-400 rounded-full" />
          )}
          {isFailed && (
            <div className="w-3 h-3 bg-red-400 rounded-full" />
          )}
          <span className={`font-medium ${
            isProcessing ? 'text-yellow-400' :
            isCompleted ? 'text-green-400' :
            'text-red-400'
          }`}>
            {task.status === 'pending' && 'Waiting to start...'}
            {task.status === 'processing' && 'Rendering...'}
            {task.status === 'completed' && 'Render Complete'}
            {task.status === 'failed' && 'Render Failed'}
          </span>
        </div>

        {isProcessing && task.estimated_time && (
          <span className="text-sm text-gray-400">
            Est. {formatEstimatedTime(task.estimated_time)}
          </span>
        )}
      </div>

      {/* Progress bar */}
      {isProcessing && (
        <div className="space-y-2">
          <Progress value={task.progress} />
          <div className="flex justify-between text-sm text-gray-400">
            <span>{task.progress}%</span>
            <span>Processing</span>
          </div>
        </div>
      )}

      {/* Completed state */}
      {isCompleted && (
        <div className="bg-green-500/10 border border-green-500/30 rounded-lg p-4">
          <div className="flex items-center gap-3 mb-3">
            <svg className="w-6 h-6 text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            <span className="text-green-400">Your highlight video is ready!</span>
          </div>
          <div className="flex gap-3">
            <Button variant="primary" onClick={onPreview}>
              <svg className="w-4 h-4 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M14.752 11.168l-3.197-2.132A1 1 0 0010 9.87v4.263a1 1 0 001.555.832l3.197-2.132a1 1 0 000-1.664z" />
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              Preview
            </Button>
            <Button variant="secondary" onClick={onDownload}>
              <svg className="w-4 h-4 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
              </svg>
              Download
            </Button>
          </div>
        </div>
      )}

      {/* Failed state */}
      {isFailed && (
        <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-4">
          <div className="flex items-start gap-3">
            <svg className="w-6 h-6 text-red-400 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            <div>
              <p className="text-red-400 font-medium">Render failed</p>
              {task.error_message && (
                <p className="text-sm text-gray-400 mt-1">{task.error_message}</p>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Cancel button for processing */}
      {isProcessing && (
        <div className="flex justify-end">
          <Button variant="secondary" size="sm" onClick={onCancel}>
            Cancel Render
          </Button>
        </div>
      )}
    </div>
  )
}
