import {
  signIn as cognitoSignIn,
  signUp as cognitoSignUp,
  signOut as cognitoSignOut,
  confirmSignUp as cognitoConfirmSignUp,
  resendConfirmationCode as cognitoResendCode,
  refreshSession as cognitoRefreshSession,
  forgotPassword as cognitoForgotPassword,
  confirmForgotPassword as cognitoConfirmForgotPassword,
} from '../services/cognitoAuth'

export interface LoginRequest {
  email: string
  password: string
}

export interface RegisterRequest {
  email: string
  password: string
  name?: string
}

export interface AuthResponse {
  access_token: string
  refresh_token: string
  token_type: string
  expires_in: number
  user: {
    id: string
    email: string
    name: string
  }
}

export interface RefreshTokenResponse {
  access_token: string
  expires_in: number
}

export const authApi = {
  login: async (data: LoginRequest): Promise<AuthResponse> => {
    const result = await cognitoSignIn({
      email: data.email,
      password: data.password,
    })

    // Use idToken for API Gateway JWT authorizer (it has 'aud' claim)
    return {
      access_token: result.idToken,
      refresh_token: result.refreshToken,
      token_type: 'Bearer',
      expires_in: result.expiresIn,
      user: result.user,
    }
  },

  register: async (data: RegisterRequest): Promise<{ needsConfirmation: boolean; email: string }> => {
    await cognitoSignUp({
      email: data.email,
      password: data.password,
      name: data.name,
    })

    // Cognito requires email verification
    return {
      needsConfirmation: true,
      email: data.email,
    }
  },

  confirmSignUp: async (email: string, code: string): Promise<void> => {
    await cognitoConfirmSignUp({ email, code })
  },

  resendConfirmationCode: async (email: string): Promise<void> => {
    await cognitoResendCode(email)
  },

  refreshToken: async (): Promise<RefreshTokenResponse> => {
    const result = await cognitoRefreshSession()
    if (!result) {
      throw new Error('No session to refresh')
    }
    // Use idToken for API Gateway JWT authorizer
    return {
      access_token: result.idToken,
      expires_in: result.expiresIn,
    }
  },

  logout: async (): Promise<void> => {
    await cognitoSignOut()
  },

  forgotPassword: async (email: string): Promise<void> => {
    await cognitoForgotPassword(email)
  },

  confirmForgotPassword: async (email: string, code: string, newPassword: string): Promise<void> => {
    await cognitoConfirmForgotPassword(email, code, newPassword)
  },
}
