import { Navigate } from 'react-router-dom'
import { useAuthStore } from '../stores'

export default function Home() {
  const { isAuthenticated } = useAuthStore()

  // 已登录用户跳转到控制台，未登录用户跳转到登录页
  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />
  }

  return <Navigate to="/login" replace />
}
