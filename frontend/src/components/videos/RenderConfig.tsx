import { RenderConfig as RenderConfigType, Resolution, VideoFormat, TransitionEffect } from '../../api/videos'

interface RenderConfigProps {
  config: RenderConfigType
  onChange: (config: RenderConfigType) => void
  disabled?: boolean
}

const resolutions: { value: Resolution; label: string; description: string }[] = [
  { value: '720p', label: '720p HD', description: '1280x720' },
  { value: '1080p', label: '1080p Full HD', description: '1920x1080' },
  { value: '4k', label: '4K Ultra HD', description: '3840x2160' },
]

const formats: { value: VideoFormat; label: string; description: string }[] = [
  { value: 'mp4', label: 'MP4', description: 'Best compatibility' },
  { value: 'webm', label: 'WebM', description: 'Smaller file size' },
]

const transitions: { value: TransitionEffect; label: string; description: string }[] = [
  { value: 'none', label: 'None', description: 'Direct cut' },
  { value: 'fade', label: 'Fade', description: 'Fade to black' },
  { value: 'dissolve', label: 'Dissolve', description: 'Cross dissolve' },
  { value: 'slide', label: 'Slide', description: 'Slide transition' },
]

export function RenderConfig({ config, onChange, disabled = false }: RenderConfigProps) {
  const handleResolutionChange = (resolution: Resolution) => {
    onChange({ ...config, resolution })
  }

  const handleFormatChange = (format: VideoFormat) => {
    onChange({ ...config, format })
  }

  const handleTransitionChange = (transition: TransitionEffect) => {
    onChange({ ...config, transition })
  }

  return (
    <div className="space-y-6">
      {/* Resolution */}
      <div>
        <label className="block text-sm font-medium text-gray-300 mb-3">
          Resolution
        </label>
        <div className="grid grid-cols-3 gap-3">
          {resolutions.map((res) => (
            <button
              key={res.value}
              type="button"
              disabled={disabled}
              onClick={() => handleResolutionChange(res.value)}
              className={`
                p-3 rounded-lg border text-left transition-all
                ${disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer'}
                ${config.resolution === res.value
                  ? 'border-indigo-500 bg-indigo-500/10'
                  : 'border-gray-700 bg-gray-800 hover:border-gray-600'
                }
              `}
            >
              <div className="text-sm font-medium text-white">{res.label}</div>
              <div className="text-xs text-gray-500 mt-1">{res.description}</div>
            </button>
          ))}
        </div>
      </div>

      {/* Format */}
      <div>
        <label className="block text-sm font-medium text-gray-300 mb-3">
          Output Format
        </label>
        <div className="grid grid-cols-2 gap-3">
          {formats.map((fmt) => (
            <button
              key={fmt.value}
              type="button"
              disabled={disabled}
              onClick={() => handleFormatChange(fmt.value)}
              className={`
                p-3 rounded-lg border text-left transition-all
                ${disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer'}
                ${config.format === fmt.value
                  ? 'border-indigo-500 bg-indigo-500/10'
                  : 'border-gray-700 bg-gray-800 hover:border-gray-600'
                }
              `}
            >
              <div className="text-sm font-medium text-white">{fmt.label}</div>
              <div className="text-xs text-gray-500 mt-1">{fmt.description}</div>
            </button>
          ))}
        </div>
      </div>

      {/* Transition */}
      <div>
        <label className="block text-sm font-medium text-gray-300 mb-3">
          Transition Effect
        </label>
        <div className="grid grid-cols-2 gap-3">
          {transitions.map((trans) => (
            <button
              key={trans.value}
              type="button"
              disabled={disabled}
              onClick={() => handleTransitionChange(trans.value)}
              className={`
                p-3 rounded-lg border text-left transition-all
                ${disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer'}
                ${config.transition === trans.value
                  ? 'border-indigo-500 bg-indigo-500/10'
                  : 'border-gray-700 bg-gray-800 hover:border-gray-600'
                }
              `}
            >
              <div className="text-sm font-medium text-white">{trans.label}</div>
              <div className="text-xs text-gray-500 mt-1">{trans.description}</div>
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
