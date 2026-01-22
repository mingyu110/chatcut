import { useState } from 'react'
import { Scene, SelectedScene } from '../../api/videos'

function formatTime(seconds: number): string {
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

interface EditableScene extends SelectedScene {
  originalScene: Scene
}

interface SelectedScenesListProps {
  scenes: EditableScene[]
  onReorder: (scenes: EditableScene[]) => void
  onRemove: (sceneId: string) => void
  onTimeChange: (sceneId: string, startTime: number, endTime: number) => void
  onPreview: (scene: EditableScene) => void
}

export function SelectedScenesList({
  scenes,
  onReorder,
  onRemove,
  onTimeChange,
  onPreview,
}: SelectedScenesListProps) {
  const [draggedIndex, setDraggedIndex] = useState<number | null>(null)
  const [dragOverIndex, setDragOverIndex] = useState<number | null>(null)

  const handleDragStart = (index: number) => {
    setDraggedIndex(index)
  }

  const handleDragOver = (e: React.DragEvent, index: number) => {
    e.preventDefault()
    setDragOverIndex(index)
  }

  const handleDragEnd = () => {
    if (draggedIndex !== null && dragOverIndex !== null && draggedIndex !== dragOverIndex) {
      const newScenes = [...scenes]
      const [draggedItem] = newScenes.splice(draggedIndex, 1)
      newScenes.splice(dragOverIndex, 0, draggedItem)
      // Update order numbers
      const reorderedScenes = newScenes.map((scene, idx) => ({
        ...scene,
        order: idx,
      }))
      onReorder(reorderedScenes)
    }
    setDraggedIndex(null)
    setDragOverIndex(null)
  }

  const totalDuration = scenes.reduce((sum, scene) => {
    return sum + (scene.end_time - scene.start_time)
  }, 0)

  if (scenes.length === 0) {
    return (
      <div className="text-center py-8 text-gray-500">
        <svg className="w-12 h-12 mx-auto mb-3 text-gray-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" />
        </svg>
        <p>No scenes selected</p>
        <p className="text-sm mt-1">Select scenes from the search results to add them here</p>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {/* Header with stats */}
      <div className="flex items-center justify-between text-sm">
        <span className="text-gray-400">
          {scenes.length} scene{scenes.length !== 1 ? 's' : ''} selected
        </span>
        <span className="text-gray-400">
          Total: {formatTime(totalDuration)}
        </span>
      </div>

      {/* Scene list */}
      <div className="space-y-2">
        {scenes.map((scene, index) => (
          <div
            key={scene.scene_id}
            draggable
            onDragStart={() => handleDragStart(index)}
            onDragOver={(e) => handleDragOver(e, index)}
            onDragEnd={handleDragEnd}
            className={`
              bg-gray-800 rounded-lg border p-3
              transition-all duration-200 cursor-grab active:cursor-grabbing
              ${draggedIndex === index ? 'opacity-50' : ''}
              ${dragOverIndex === index && draggedIndex !== index
                ? 'border-indigo-500 border-dashed'
                : 'border-gray-700'
              }
            `}
          >
            <div className="flex items-start gap-3">
              {/* Drag handle */}
              <div className="flex-shrink-0 mt-1 text-gray-500">
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 8h16M4 16h16" />
                </svg>
              </div>

              {/* Order number */}
              <div className="flex-shrink-0 w-6 h-6 bg-indigo-500 rounded-full flex items-center justify-center text-xs font-medium text-white">
                {index + 1}
              </div>

              {/* Thumbnail */}
              <div
                className="flex-shrink-0 w-20 h-12 bg-gray-900 rounded overflow-hidden cursor-pointer"
                onClick={() => onPreview(scene)}
              >
                {scene.originalScene.thumbnail_url ? (
                  <img
                    src={scene.originalScene.thumbnail_url}
                    alt=""
                    className="w-full h-full object-cover"
                  />
                ) : (
                  <div className="w-full h-full flex items-center justify-center">
                    <svg className="w-6 h-6 text-gray-700" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M14.752 11.168l-3.197-2.132A1 1 0 0010 9.87v4.263a1 1 0 001.555.832l3.197-2.132a1 1 0 000-1.664z" />
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                    </svg>
                  </div>
                )}
              </div>

              {/* Info */}
              <div className="flex-1 min-w-0">
                <p className="text-sm text-gray-300 truncate">
                  {scene.originalScene.description || 'Scene'}
                </p>
                <div className="flex items-center gap-4 mt-1">
                  {/* Time inputs */}
                  <div className="flex items-center gap-1 text-xs">
                    <input
                      type="number"
                      min="0"
                      step="0.1"
                      value={scene.start_time.toFixed(1)}
                      onChange={(e) => onTimeChange(
                        scene.scene_id,
                        parseFloat(e.target.value) || 0,
                        scene.end_time
                      )}
                      className="w-16 px-1.5 py-0.5 bg-gray-700 border border-gray-600 rounded text-gray-300 text-center"
                    />
                    <span className="text-gray-500">-</span>
                    <input
                      type="number"
                      min="0"
                      step="0.1"
                      value={scene.end_time.toFixed(1)}
                      onChange={(e) => onTimeChange(
                        scene.scene_id,
                        scene.start_time,
                        parseFloat(e.target.value) || 0
                      )}
                      className="w-16 px-1.5 py-0.5 bg-gray-700 border border-gray-600 rounded text-gray-300 text-center"
                    />
                  </div>
                  <span className="text-xs text-gray-500">
                    ({formatTime(scene.end_time - scene.start_time)})
                  </span>
                </div>
              </div>

              {/* Remove button */}
              <button
                onClick={() => onRemove(scene.scene_id)}
                className="flex-shrink-0 p-1 text-gray-500 hover:text-red-400 transition-colors"
              >
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

export type { EditableScene }
