import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import { Button, Input, Card, CardHeader, CardBody } from '../components/ui'
import { authApi } from '../api/auth'
import { toast } from '../stores'

export default function Register() {
  const navigate = useNavigate()

  const [formData, setFormData] = useState({
    name: '',
    email: '',
    password: '',
    confirmPassword: '',
  })

  const [errors, setErrors] = useState<Record<string, string>>({})
  const [showVerification, setShowVerification] = useState(false)
  const [verificationCode, setVerificationCode] = useState('')
  const [registeredEmail, setRegisteredEmail] = useState('')

  const registerMutation = useMutation({
    mutationFn: authApi.register,
    onSuccess: (result) => {
      if (result.needsConfirmation) {
        setRegisteredEmail(result.email)
        setShowVerification(true)
        toast.success('Please check your email for the verification code')
      } else {
        toast.success('Registration successful! Please login.')
        navigate('/login')
      }
    },
    onError: (error: Error & { code?: string }) => {
      if (error.code === 'UsernameExistsException') {
        toast.error('An account with this email already exists')
      } else if (error.code === 'InvalidPasswordException') {
        toast.error('Password must be at least 8 characters with uppercase, lowercase, and numbers')
      } else {
        toast.error(error.message || 'Registration failed. Please try again.')
      }
    },
  })

  const confirmMutation = useMutation({
    mutationFn: () => authApi.confirmSignUp(registeredEmail, verificationCode),
    onSuccess: () => {
      toast.success('Email verified! Please sign in.')
      navigate('/login')
    },
    onError: (error: Error & { code?: string }) => {
      if (error.code === 'CodeMismatchException') {
        toast.error('Invalid verification code')
      } else if (error.code === 'ExpiredCodeException') {
        toast.error('Verification code has expired. Please request a new one.')
      } else {
        toast.error(error.message || 'Verification failed')
      }
    },
  })

  const resendCodeMutation = useMutation({
    mutationFn: () => authApi.resendConfirmationCode(registeredEmail),
    onSuccess: () => {
      toast.success('New verification code sent!')
    },
    onError: (error: Error) => {
      toast.error(error.message || 'Failed to send code')
    },
  })

  const validateForm = () => {
    const newErrors: Record<string, string> = {}

    if (!formData.name) {
      newErrors.name = 'Name is required'
    } else if (formData.name.length < 2) {
      newErrors.name = 'Name must be at least 2 characters'
    }

    if (!formData.email) {
      newErrors.email = 'Email is required'
    } else if (!/\S+@\S+\.\S+/.test(formData.email)) {
      newErrors.email = 'Please enter a valid email'
    }

    if (!formData.password) {
      newErrors.password = 'Password is required'
    } else if (formData.password.length < 8) {
      newErrors.password = 'Password must be at least 8 characters'
    } else if (!/(?=.*[a-z])(?=.*[A-Z])(?=.*\d)/.test(formData.password)) {
      newErrors.password = 'Password must contain uppercase, lowercase, and numbers'
    }

    if (!formData.confirmPassword) {
      newErrors.confirmPassword = 'Please confirm your password'
    } else if (formData.password !== formData.confirmPassword) {
      newErrors.confirmPassword = 'Passwords do not match'
    }

    setErrors(newErrors)
    return Object.keys(newErrors).length === 0
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (validateForm()) {
      registerMutation.mutate({
        email: formData.email,
        password: formData.password,
        name: formData.name,
      })
    }
  }

  const handleVerify = (e: React.FormEvent) => {
    e.preventDefault()
    if (verificationCode.length >= 6) {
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

  // Show verification form after registration
  if (showVerification) {
    return (
      <div className="min-h-screen bg-gray-900 flex items-center justify-center px-4">
        <Card className="w-full max-w-md">
          <CardHeader>
            <div className="text-center">
              <div className="flex justify-center mb-4">
                <div className="w-12 h-12 bg-green-600 rounded-lg flex items-center justify-center">
                  <svg className="w-7 h-7 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
                  </svg>
                </div>
              </div>
              <h1 className="text-2xl font-bold text-white">Verify Your Email</h1>
              <p className="text-gray-400 mt-1">
                We've sent a verification code to
              </p>
              <p className="text-indigo-400 font-medium">{registeredEmail}</p>
            </div>
          </CardHeader>
          <CardBody>
            <form onSubmit={handleVerify} className="space-y-4">
              <Input
                label="Verification Code"
                type="text"
                placeholder="Enter 6-digit code"
                value={verificationCode}
                onChange={(e) => setVerificationCode(e.target.value)}
              />

              <Button
                type="submit"
                className="w-full"
                loading={confirmMutation.isPending}
                disabled={verificationCode.length < 6}
              >
                Verify Email
              </Button>
            </form>

            <div className="mt-4 text-center">
              <button
                type="button"
                onClick={() => resendCodeMutation.mutate()}
                disabled={resendCodeMutation.isPending}
                className="text-indigo-400 hover:text-indigo-300 text-sm"
              >
                {resendCodeMutation.isPending ? 'Sending...' : "Didn't receive the code? Resend"}
              </button>
            </div>

            <div className="mt-4 text-center">
              <button
                type="button"
                onClick={() => {
                  setShowVerification(false)
                  setVerificationCode('')
                }}
                className="text-gray-500 hover:text-gray-400 text-sm"
              >
                Back to registration
              </button>
            </div>
          </CardBody>
        </Card>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-gray-900 flex items-center justify-center px-4 py-8">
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
            <h1 className="text-2xl font-bold text-white">Create Account</h1>
            <p className="text-gray-400 mt-1">Start your free trial today</p>
          </div>
        </CardHeader>
        <CardBody>
          <form onSubmit={handleSubmit} className="space-y-4">
            <Input
              label="Full Name"
              type="text"
              name="name"
              placeholder="Enter your name"
              value={formData.name}
              onChange={handleChange}
              error={errors.name}
            />

            <Input
              label="Email"
              type="email"
              name="email"
              placeholder="Enter your email"
              value={formData.email}
              onChange={handleChange}
              error={errors.email}
            />

            <Input
              label="Password"
              type="password"
              name="password"
              placeholder="Create a password (min 8 chars)"
              value={formData.password}
              onChange={handleChange}
              error={errors.password}
            />

            <Input
              label="Confirm Password"
              type="password"
              name="confirmPassword"
              placeholder="Confirm your password"
              value={formData.confirmPassword}
              onChange={handleChange}
              error={errors.confirmPassword}
            />

            <p className="text-xs text-gray-500">
              Password must be at least 8 characters with uppercase, lowercase, and numbers
            </p>

            <Button
              type="submit"
              className="w-full"
              loading={registerMutation.isPending}
            >
              Create Account
            </Button>
          </form>

          <div className="mt-6 text-center">
            <p className="text-gray-400">
              Already have an account?{' '}
              <Link to="/login" className="text-indigo-400 hover:text-indigo-300">
                Sign in
              </Link>
            </p>
          </div>

          <div className="mt-4 text-center">
            <Link to="/" className="text-sm text-gray-500 hover:text-gray-400">
              Back to Home
            </Link>
          </div>
        </CardBody>
      </Card>
    </div>
  )
}
