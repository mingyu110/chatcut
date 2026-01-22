import {
  CognitoUserPool,
  CognitoUser,
  AuthenticationDetails,
  CognitoUserAttribute,
  CognitoUserSession,
} from 'amazon-cognito-identity-js'

// Cognito configuration from environment variables
const poolData = {
  UserPoolId: import.meta.env.VITE_COGNITO_USER_POOL_ID || '',
  ClientId: import.meta.env.VITE_COGNITO_CLIENT_ID || '',
}

const userPool = new CognitoUserPool(poolData)

export interface SignUpParams {
  email: string
  password: string
  name?: string
}

export interface SignInParams {
  email: string
  password: string
}

export interface ConfirmSignUpParams {
  email: string
  code: string
}

export interface AuthResult {
  accessToken: string
  idToken: string
  refreshToken: string
  expiresIn: number
  user: {
    id: string
    email: string
    name: string
  }
}

// Sign up a new user
export async function signUp(params: SignUpParams): Promise<{ userSub: string }> {
  const { email, password, name } = params

  const attributeList: CognitoUserAttribute[] = [
    new CognitoUserAttribute({ Name: 'email', Value: email }),
  ]

  if (name) {
    attributeList.push(new CognitoUserAttribute({ Name: 'name', Value: name }))
  }

  return new Promise((resolve, reject) => {
    userPool.signUp(email, password, attributeList, [], (err, result) => {
      if (err) {
        reject(err)
        return
      }
      resolve({ userSub: result?.userSub || '' })
    })
  })
}

// Confirm sign up with verification code
export async function confirmSignUp(params: ConfirmSignUpParams): Promise<void> {
  const { email, code } = params

  const cognitoUser = new CognitoUser({
    Username: email,
    Pool: userPool,
  })

  return new Promise((resolve, reject) => {
    cognitoUser.confirmRegistration(code, true, (err) => {
      if (err) {
        reject(err)
        return
      }
      resolve()
    })
  })
}

// Resend confirmation code
export async function resendConfirmationCode(email: string): Promise<void> {
  const cognitoUser = new CognitoUser({
    Username: email,
    Pool: userPool,
  })

  return new Promise((resolve, reject) => {
    cognitoUser.resendConfirmationCode((err) => {
      if (err) {
        reject(err)
        return
      }
      resolve()
    })
  })
}

// Sign in user
export async function signIn(params: SignInParams): Promise<AuthResult> {
  const { email, password } = params

  const authenticationDetails = new AuthenticationDetails({
    Username: email,
    Password: password,
  })

  const cognitoUser = new CognitoUser({
    Username: email,
    Pool: userPool,
  })

  return new Promise((resolve, reject) => {
    cognitoUser.authenticateUser(authenticationDetails, {
      onSuccess: (session: CognitoUserSession) => {
        const idToken = session.getIdToken()
        const accessToken = session.getAccessToken()
        const refreshToken = session.getRefreshToken()

        // Get user attributes
        cognitoUser.getUserAttributes((err, attributes) => {
          let name = email
          let sub = ''

          if (!err && attributes) {
            const nameAttr = attributes.find((a) => a.Name === 'name')
            const subAttr = attributes.find((a) => a.Name === 'sub')
            if (nameAttr) name = nameAttr.Value
            if (subAttr) sub = subAttr.Value
          }

          resolve({
            accessToken: accessToken.getJwtToken(),
            idToken: idToken.getJwtToken(),
            refreshToken: refreshToken.getToken(),
            expiresIn: accessToken.getExpiration() - Math.floor(Date.now() / 1000),
            user: {
              id: sub || idToken.payload.sub,
              email: idToken.payload.email || email,
              name: name,
            },
          })
        })
      },
      onFailure: (err) => {
        reject(err)
      },
      newPasswordRequired: () => {
        reject(new Error('New password required. Please contact support.'))
      },
    })
  })
}

// Sign out user
export async function signOut(): Promise<void> {
  const cognitoUser = userPool.getCurrentUser()
  if (cognitoUser) {
    cognitoUser.signOut()
  }
}

// Get current session
export async function getCurrentSession(): Promise<CognitoUserSession | null> {
  const cognitoUser = userPool.getCurrentUser()

  if (!cognitoUser) {
    return null
  }

  return new Promise((resolve, reject) => {
    cognitoUser.getSession((err: Error | null, session: CognitoUserSession | null) => {
      if (err) {
        reject(err)
        return
      }
      resolve(session)
    })
  })
}

// Refresh tokens
export async function refreshSession(): Promise<AuthResult | null> {
  const cognitoUser = userPool.getCurrentUser()

  if (!cognitoUser) {
    return null
  }

  return new Promise((resolve, reject) => {
    cognitoUser.getSession((err: Error | null, session: CognitoUserSession | null) => {
      if (err || !session) {
        reject(err || new Error('No session'))
        return
      }

      const refreshToken = session.getRefreshToken()

      cognitoUser.refreshSession(refreshToken, (refreshErr, newSession) => {
        if (refreshErr) {
          reject(refreshErr)
          return
        }

        const idToken = newSession.getIdToken()
        const accessToken = newSession.getAccessToken()

        resolve({
          accessToken: accessToken.getJwtToken(),
          idToken: idToken.getJwtToken(),
          refreshToken: refreshToken.getToken(),
          expiresIn: accessToken.getExpiration() - Math.floor(Date.now() / 1000),
          user: {
            id: idToken.payload.sub,
            email: idToken.payload.email,
            name: idToken.payload.name || idToken.payload.email,
          },
        })
      })
    })
  })
}

// Forgot password - initiate
export async function forgotPassword(email: string): Promise<void> {
  const cognitoUser = new CognitoUser({
    Username: email,
    Pool: userPool,
  })

  return new Promise((resolve, reject) => {
    cognitoUser.forgotPassword({
      onSuccess: () => {
        resolve()
      },
      onFailure: (err) => {
        reject(err)
      },
    })
  })
}

// Forgot password - confirm with code
export async function confirmForgotPassword(
  email: string,
  code: string,
  newPassword: string
): Promise<void> {
  const cognitoUser = new CognitoUser({
    Username: email,
    Pool: userPool,
  })

  return new Promise((resolve, reject) => {
    cognitoUser.confirmPassword(code, newPassword, {
      onSuccess: () => {
        resolve()
      },
      onFailure: (err) => {
        reject(err)
      },
    })
  })
}
