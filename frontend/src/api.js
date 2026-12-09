const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
const TOKEN_STORAGE_KEY = 'roleflow_token'

export function getStoredToken() {
  return window.localStorage.getItem(TOKEN_STORAGE_KEY) || ''
}

export function setStoredToken(token) {
  if (token) window.localStorage.setItem(TOKEN_STORAGE_KEY, token)
}

export function clearStoredToken() {
  window.localStorage.removeItem(TOKEN_STORAGE_KEY)
}

export function getGoogleLoginUrl() {
  return `${API_BASE_URL}/api/auth/google/login`
}

// Keep fetch setup, auth headers, and friendly server/network errors in one place.
async function request(path, options = {}) {
  let response
  const token = getStoredToken()

  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers: {
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...options.headers,
      },
    })
  } catch {
    throw new Error('RoleFlow could not reach the server. Check that the backend is running.')
  }

  if (!response.ok) {
    let message = `Request failed (${response.status}). Please try again.`

    try {
      const body = await response.json()
      const detail = body.detail
      if (typeof detail === 'string') message = detail
      else if (Array.isArray(detail)) message = detail.map((item) => item.msg).join(', ')
    } catch {
      // Some server errors do not include a JSON response body.
    }

    const error = new Error(message)
    error.status = response.status
    throw error
  }

  if (response.status === 204) return null
  return response.json()
}

// --- Authentication ---

export function getAuthConfig() {
  return request('/api/auth/config')
}

export function getCurrentUser() {
  return request('/api/auth/me')
}

export function registerUser(payload) {
  return request('/api/auth/register', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function loginUser(payload) {
  return request('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function requestEmailOtp(payload) {
  return request('/api/auth/otp/request', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function verifyEmailOtp(payload) {
  return request('/api/auth/otp/verify', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function devGoogleLogin(payload = {}) {
  return request('/api/auth/google/dev', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

// --- Profile, AI Analysis & Tracker ---

export function getProfile() {
  return request('/api/profile')
}

export function saveProfile(data) {
  return request('/api/profile', {
    method: 'PUT',
    body: JSON.stringify(data),
  })
}

export function analyzeJob(payload) {
  return request('/api/analyze', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function getApplications() {
  return request('/api/applications')
}

export function updateApplicationStatus(id, status) {
  return request(`/api/applications/${encodeURIComponent(id)}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ status }),
  })
}

export function deleteApplication(id) {
  return request(`/api/applications/${encodeURIComponent(id)}`, {
    method: 'DELETE',
  })
}

export async function downloadResumePdf(appId, fallbackFilename = 'RoleFlow_ATS_Resume.pdf') {
  const token = getStoredToken()
  let response

  try {
    response = await fetch(`${API_BASE_URL}/api/applications/${encodeURIComponent(appId)}/resume-pdf`, {
      method: 'GET',
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    })
  } catch {
    throw new Error('RoleFlow could not reach the server to download your PDF.')
  }

  if (!response.ok) {
    let message = `Could not download PDF (${response.status}).`
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') message = body.detail
    } catch {
      // Ignore non-JSON error bodies.
    }
    throw new Error(message)
  }

  const disposition = response.headers.get('Content-Disposition') || ''
  const match = disposition.match(/filename="([^"]+)"/i)
  const filename = match?.[1] || fallbackFilename

  const blob = await response.blob()
  const objectUrl = window.URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = objectUrl
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 1000)
}
