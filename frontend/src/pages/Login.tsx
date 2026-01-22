import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import { Button, Input, Card, CardHeader, CardBody } from '../components/ui'
import { authApi } from '../api/auth'
import { useAuthStore, toast } from '../stores'

export default function Login() {
  const navigate = useNavigate()
  const { login } = useAuthStore()

  const [formData, setFormData] = useState({
    email: '',
    password: '',
  })

  const [errors, setErrors] = useState<Record<string, string>>({})
  const [needsConfirmation, setNeedsConfirmation] = useState(false)
  const [confirmationCode, setConfirmationCode] = useState('')

  const loginMutation = useMutation({
    mutationFn: authApi.login,
    onSuccess: (data) => {
      login(data.user, data.access_token, data.refresh_token, data.expires_in)
      toast.success('登录成功！')
      navigate('/dashboard')
    },
    onError: (error: Error & { code?: string }) => {
      // 处理 Cognito 特定错误
      if (error.code === 'UserNotConfirmedException' || error.message?.includes('not confirmed')) {
        setNeedsConfirmation(true)
        toast.error('请先验证您的邮箱')
      } else if (error.code === 'NotAuthorizedException') {
        toast.error('邮箱或密码错误')
      } else if (error.code === 'UserNotFoundException') {
        toast.error('该邮箱未注册')
      } else {
        toast.error(error.message || '登录失败，请重试')
      }
    },
  })

  const confirmMutation = useMutation({
    mutationFn: () => authApi.confirmSignUp(formData.email, confirmationCode),
    onSuccess: () => {
      toast.success('邮箱验证成功！请登录')
      setNeedsConfirmation(false)
      setConfirmationCode('')
    },
    onError: (error: Error) => {
      toast.error(error.message || '验证失败')
    },
  })

  const resendCodeMutation = useMutation({
    mutationFn: () => authApi.resendConfirmationCode(formData.email),
    onSuccess: () => {
      toast.success('验证码已发送！')
    },
    onError: (error: Error) => {
      toast.error(error.message || '发送验证码失败')
    },
  })

  const validateForm = () => {
    const newErrors: Record<string, string> = {}

    if (!formData.email) {
      newErrors.email = '请输入邮箱'
    } else if (!/\S+@\S+\.\S+/.test(formData.email)) {
      newErrors.email = '请输入有效的邮箱地址'
    }

    if (!formData.password) {
      newErrors.password = '请输入密码'
    } else if (formData.password.length < 6) {
      newErrors.password = '密码至少 6 个字符'
    }

    setErrors(newErrors)
    return Object.keys(newErrors).length === 0
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (validateForm()) {
      loginMutation.mutate(formData)
    }
  }

  const handleConfirm = (e: React.FormEvent) => {
    e.preventDefault()
    if (confirmationCode.length >= 6) {
      confirmMutation.mutate()
    }
  }

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const { name, value } = e.target
    setFormData((prev) => ({ ...prev, [name]: value }))
    if (errors[name]) {
      setErrors((prev) => ({ ...prev, [name]: '' }))
    }
  }

  // 显示邮箱验证码输入界面
  if (needsConfirmation) {
    return (
      <div className="min-h-screen bg-gray-900 flex items-center justify-center px-4">
        <Card className="w-full max-w-md">
          <CardHeader>
            <div className="text-center">
              <div className="flex justify-center mb-4">
                <div className="w-12 h-12 bg-indigo-600 rounded-lg flex items-center justify-center">
                  <svg className="w-7 h-7 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
                  </svg>
                </div>
              </div>
              <h1 className="text-2xl font-bold text-white">验证邮箱</h1>
              <p className="text-gray-400 mt-1">
                请输入发送到 {formData.email} 的验证码
              </p>
            </div>
          </CardHeader>
          <CardBody>
            <form onSubmit={handleConfirm} className="space-y-4">
              <Input
                label="验证码"
                type="text"
                placeholder="请输入 6 位验证码"
                value={confirmationCode}
                onChange={(e) => setConfirmationCode(e.target.value)}
              />

              <Button
                type="submit"
                className="w-full"
                loading={confirmMutation.isPending}
                disabled={confirmationCode.length < 6}
              >
                验证邮箱
              </Button>
            </form>

            <div className="mt-4 text-center">
              <button
                type="button"
                onClick={() => resendCodeMutation.mutate()}
                disabled={resendCodeMutation.isPending}
                className="text-indigo-400 hover:text-indigo-300 text-sm"
              >
                {resendCodeMutation.isPending ? '发送中...' : '重新发送验证码'}
              </button>
            </div>

            <div className="mt-4 text-center">
              <button
                type="button"
                onClick={() => setNeedsConfirmation(false)}
                className="text-gray-500 hover:text-gray-400 text-sm"
              >
                返回登录
              </button>
            </div>
          </CardBody>
        </Card>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-gray-900 flex items-center justify-center px-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <div className="text-center">
            <div className="flex justify-center mb-4">
              <div className="w-12 h-12 bg-indigo-600 rounded-lg flex items-center justify-center">
                <svg className="w-7 h-7 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 10l4.553-2.276A1 1 0 0121 8.618v6.764a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z" />
                </svg>
              </div>
            </div>
            <h1 className="text-2xl font-bold text-white">欢迎回来</h1>
            <p className="text-gray-400 mt-1">登录您的账户</p>
          </div>
        </CardHeader>
        <CardBody>
          <form onSubmit={handleSubmit} className="space-y-4">
            <Input
              label="邮箱"
              type="email"
              name="email"
              placeholder="请输入邮箱"
              value={formData.email}
              onChange={handleChange}
              error={errors.email}
            />

            <Input
              label="密码"
              type="password"
              name="password"
              placeholder="请输入密码"
              value={formData.password}
              onChange={handleChange}
              error={errors.password}
            />

            <Button
              type="submit"
              className="w-full"
              loading={loginMutation.isPending}
            >
              登录
            </Button>
          </form>

          <div className="mt-6 text-center">
            <p className="text-gray-400">
              还没有账户？{' '}
              <Link to="/register" className="text-indigo-400 hover:text-indigo-300">
                立即注册
              </Link>
            </p>
          </div>
        </CardBody>
      </Card>
    </div>
  )
}
