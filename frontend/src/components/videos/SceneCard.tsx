import { Scene } from '../../api/videos'
import { LazyImage } from '../ui/LazyImage'

function formatTime(seconds: number): string {
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

interface SceneCardProps {
  scene: Scene
  onClick?: () => void
  selected?: boolean
  selectable?: boolean
  checked?: boolean
  onCheckChange?: (checked: boolean) => void
}

export function SceneCard({
  scene,
  onClick,
  selected = false,
  selectable = false,
  checked = false,
  onCheckChange
}: SceneCardProps) {
  const scorePercentage = Math.round(scene.score * 100)

  const handleCheckboxClick = (e: React.MouseEvent) => {
    e.stopPropagation()
    onCheckChange?.(!checked)
  }

  return (
    <button
      onClick={onClick}
      className={`
        w-full text-left bg-gray-800 rounded-lg border overflow-hidden
        transition-all duration-200 hover:border-indigo-500
        ${selected ? 'border-indigo-500 ring-2 ring-indigo-500/50' : 'border-gray-700'}
        ${checked ? 'ring-2 ring-green-500/50 border-green-500' : ''}
      `}
    >
      {/* Thumbnail */}
      <div className="relative aspect-video bg-gray-900">
        {scene.thumbnail_url ? (
          <LazyImage
            src={scene.thumbnail_url}
            alt={scene.description}
            className="w-full h-full"
          />
        ) : (
          <div className="w-full h-full flex items-center justify-center">
            <svg className="w-10 h-10 text-gray-700" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
            </svg>
          </div>
        )}

        {/* Checkbox for selection */}
        {selectable && (
          <div
            className="absolute top-2 left-2 z-10"
            onClick={handleCheckboxClick}
          >
            <div className={`
              w-5 h-5 rounded border-2 flex items-center justify-center
              transition-colors cursor-pointer
              ${checked
                ? 'bg-green-500 border-green-500'
                : 'bg-black/50 border-white/70 hover:border-white'
              }
            `}>
              {checked && (
                <svg className="w-3 h-3 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={3} d="M5 13l4 4L19 7" />
                </svg>
              )}
            </div>
          </div>
        )}

        {/* Time badge */}
        <div className="absolute bottom-2 left-2 px-2 py-0.5 bg-black/80 rounded text-xs text-white">
          {formatTime(scene.start_time)} - {formatTime(scene.end_time)}
        </div>

        {/* Score badge */}
        <div className={`absolute top-2 right-2 px-2 py-0.5 rounded text-xs font-medium ${
          scorePercentage >= 80 ? 'bg-green-500/90 text-white' :
          scorePercentage >= 60 ? 'bg-yellow-500/90 text-black' :
          'bg-gray-500/90 text-white'
        }`}>
          {scorePercentage}% match
        </div>

        {/* Play overlay */}
        <div className="absolute inset-0 bg-black/0 hover:bg-black/30 flex items-center justify-center opacity-0 hover:opacity-100 transition-all">
          <div className="w-10 h-10 bg-white/90 rounded-full flex items-center justify-center">
            <svg className="w-4 h-4 text-gray-900 ml-0.5" fill="currentColor" viewBox="0 0 24 24">
              <path d="M8 5v14l11-7z" />
            </svg>
          </div>
        </div>
      </div>

      {/* Info */}
      <div className="p-3">
        <p className="text-sm text-gray-300 line-clamp-2 mb-2">
          {scene.description}
        </p>

        {/* Tags */}
        {scene.tags.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {scene.tags.slice(0, 3).map((tag, index) => (
              <span
                key={index}
                className="px-2 py-0.5 bg-gray-700 rounded text-xs text-gray-400"
              >
                {tag}
              </span>
            ))}
            {scene.tags.length > 3 && (
              <span className="px-2 py-0.5 text-xs text-gray-500">
                +{scene.tags.length - 3}
              </span>
            )}
          </div>
        )}
      </div>
    </button>
  )
}
