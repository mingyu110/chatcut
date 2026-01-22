import { useState, useRef, DragEvent } from 'react'
import { Progress } from '../ui'

const ALLOWED_FORMATS = ['video/mp4', 'video/quicktime', 'video/x-msvideo', 'video/x-matroska', 'video/webm']
const ALLOWED_EXTENSIONS = ['.mp4', '.mov', '.avi', '.mkv', '.webm']
const MAX_FILE_SIZE = 5 * 1024 * 1024 * 1024 // 5GB

interface UploadZoneProps {
  onFileSelect: (file: File) => void
  uploading?: boolean
  progress?: number
  error?: string | null
}

export function UploadZone({ onFileSelect, uploading = false, progress = 0, error }: UploadZoneProps) {
  const [isDragging, setIsDragging] = useState(false)
  const [validationError, setValidationError] = useState<string | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const validateFile = (file: File): string | null => {
    // 检查文件格式
    const extension = '.' + file.name.split('.').pop()?.toLowerCase()
    if (!ALLOWED_FORMATS.includes(file.type) && !ALLOWED_EXTENSIONS.includes(extension)) {
      return `不支持的文件格式，支持：${ALLOWED_EXTENSIONS.join(', ')}`
    }

    // 检查文件大小
    if (file.size > MAX_FILE_SIZE) {
      return '文件大小超过 5GB 限制'
    }

    return null
  }

  const handleFile = (file: File) => {
    const error = validateFile(file)
    if (error) {
      setValidationError(error)
      return
    }
    setValidationError(null)
    onFileSelect(file)
  }

  const handleDragOver = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setIsDragging(true)
  }

  const handleDragLeave = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setIsDragging(false)
  }

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setIsDragging(false)

    const files = e.dataTransfer.files
    if (files.length > 0) {
      handleFile(files[0])
    }
  }

  const handleClick = () => {
    if (!uploading) {
      fileInputRef.current?.click()
    }
  }

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files
    if (files && files.length > 0) {
      handleFile(files[0])
    }
    // 重置输入
    e.target.value = ''
  }

  const displayError = validationError || error

  return (
    <div
      onClick={handleClick}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
      className={`
        relative border-2 border-dashed rounded-xl p-8 text-center cursor-pointer
        transition-all duration-200
        ${isDragging
          ? 'border-indigo-500 bg-indigo-500/10'
          : displayError
            ? 'border-red-500 bg-red-500/5'
            : 'border-gray-600 hover:border-gray-500 bg-gray-800/50'
        }
        ${uploading ? 'pointer-events-none' : ''}
      `}
    >
      <input
        ref={fileInputRef}
        type="file"
        accept={ALLOWED_EXTENSIONS.join(',')}
        onChange={handleFileChange}
        className="hidden"
      />

      {uploading ? (
        <div className="space-y-4">
          <div className="w-16 h-16 mx-auto bg-indigo-600/20 rounded-full flex items-center justify-center">
            <svg className="w-8 h-8 text-indigo-400 animate-pulse" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
            </svg>
          </div>
          <div>
            <p className="text-white font-medium mb-2">正在上传...</p>
            <Progress value={progress} showLabel size="lg" />
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          <div className={`w-16 h-16 mx-auto rounded-full flex items-center justify-center ${
            displayError ? 'bg-red-600/20' : 'bg-gray-700'
          }`}>
            {displayError ? (
              <svg className="w-8 h-8 text-red-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
              </svg>
            ) : (
              <svg className="w-8 h-8 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
              </svg>
            )}
          </div>

          {displayError ? (
            <div>
              <p className="text-red-400 font-medium">{displayError}</p>
              <p className="text-gray-500 text-sm mt-1">点击或拖拽重试</p>
            </div>
          ) : (
            <div>
              <p className="text-white font-medium">
                将视频拖拽到此处
              </p>
              <p className="text-gray-500 text-sm mt-1">
                或点击选择文件
              </p>
            </div>
          )}

          <p className="text-gray-600 text-xs">
            支持格式：MP4、MOV、AVI、MKV、WebM（最大 5GB）
          </p>
        </div>
      )}
    </div>
  )
}
