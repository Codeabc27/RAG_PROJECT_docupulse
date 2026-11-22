/**
 * Authenticated HTTP client for the DocuPulse FastAPI backend.
 *
 * WHAT: Wraps `fetch()` with request timeouts, automatic JWT Bearer headers,
 * consistent JSON error parsing, and authenticated file downloads.
 * CONNECTION: Imported by `App.jsx`.
 */

const BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/+$/, '')
const DEFAULT_TIMEOUT_MS = 185_000
const PROXY_ERROR_STATUSES = new Set([500, 502, 504])
const TOKEN_STORAGE_KEY = 'docupulse_access_token'

export function getStoredToken() {
  return localStorage.getItem(TOKEN_STORAGE_KEY) || ''
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token)
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY)
  }
}

/**
 * Run `fetch()` with an AbortController timeout so hung AI calls fail cleanly.
 */
async function fetchWithTimeout(url, options = {}, timeoutMs = DEFAULT_TIMEOUT_MS) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)

  try {
    return await fetch(url, { ...options, signal: controller.signal })
  } catch (error) {
    if (error?.name === 'AbortError') {
      throw new Error(
        'Request timed out. The AI request took too long to respond.',
        { cause: error },
      )
    }
    if (error instanceof TypeError) {
      throw new Error(
        'Network error: unable to reach the DocuPulse backend.',
        { cause: error },
      )
    }
    throw error
  } finally {
    clearTimeout(timer)
  }
}

/**
 * Parse JSON responses and convert FastAPI error payloads into readable Errors.
 */
async function handleResponse(response) {
  if (response.status === 204) return null

  const rawText = await response.text()
  let data = null
  if (rawText) {
    try {
      data = JSON.parse(rawText)
    } catch {
      if (!response.ok && PROXY_ERROR_STATUSES.has(response.status)) {
        throw new Error(
          `Backend unavailable or returned an invalid response (HTTP ${response.status}).`,
        )
      }
      throw new Error(`Backend returned an invalid JSON response (HTTP ${response.status}).`)
    }
  }

  if (!response.ok) {
    const detail = data?.detail
    const message = typeof detail === 'string'
      ? detail
      : detail
        ? JSON.stringify(detail)
        : `Request failed with status ${response.status}`
    const err = new Error(message)
    err.status = response.status
    err.errorCode = data?.error_code
    throw err
  }

  return data
}

/**
 * Send an authenticated API request with automatic Bearer token injection.
 */
async function request(path, options = {}, timeoutMs = DEFAULT_TIMEOUT_MS) {
  const token = getStoredToken()
  const headers = new Headers(options.headers || {})
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  const response = await fetchWithTimeout(
    `${BASE_URL}${path}`,
    { ...options, headers },
    timeoutMs,
  )
  return handleResponse(response)
}

export const api = {
  health: () => request('/health/ready', {}, 10_000),
  register: (payload) =>
    request('/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  login: (payload) =>
    request('/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  me: () => request('/auth/me'),
  listDocuments: ({ skip = 0, limit = 10, q = '' } = {}) => {
    const params = new URLSearchParams({ skip: String(skip), limit: String(limit) })
    if (q.trim()) params.set('q', q.trim())
    return request(`/documents?${params}`)
  },
  auditDocument: (file) => {
    const formData = new FormData()
    formData.append('file', file)
    return request('/documents/audit', { method: 'POST', body: formData })
  },
  getDocument: (documentId) =>
    request(`/documents/${encodeURIComponent(documentId)}`),
  getQaHistory: (documentId) =>
    request(`/documents/${encodeURIComponent(documentId)}/qa`),
  askQuestion: (documentId, question) =>
    request(`/documents/${encodeURIComponent(documentId)}/ask`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question }),
    }),
  // Uses fetch() + Blob instead of a direct <a href> so the Authorization header is sent.
  downloadReport: async (documentId, format = 'markdown', filename = 'audit') => {
    const token = getStoredToken()
    const res = await fetchWithTimeout(
      `${BASE_URL}/documents/${encodeURIComponent(documentId)}/export?format=${format}`,
      { headers: token ? { Authorization: `Bearer ${token}` } : {} },
    )
    if (!res.ok) throw new Error('Failed to export report.')
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${filename.replace(/\.[^.]+$/, '')}_audit.${format === 'json' ? 'json' : 'md'}`
    a.click()
    URL.revokeObjectURL(url)
  },
  deleteDocument: (documentId) =>
    request(`/documents/${encodeURIComponent(documentId)}`, { method: 'DELETE' }),
}
