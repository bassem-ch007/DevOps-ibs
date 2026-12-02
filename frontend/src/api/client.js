/**
 * Backend client (gateway/FRONTEND_REQ.md).
 *
 * Session: the JWT lives in the HttpOnly `access_token` cookie set by POST /auth/login.
 * JavaScript never sees it; every request sends it with `credentials: 'include'`, and the
 * app learns who is logged in from GET /auth/me. Every POST carries X-CSRF-Token (the
 * gateway checks its presence plus the browser's Origin header).
 */

export const API_BASE = (import.meta.env.VITE_API_URL || '/api').replace(/\/$/, '')
const CSRF_HEADER = 'X-CSRF-Token'
const CSRF_VALUE = '1'

export class ApiError extends Error {
  constructor(status, message, fields = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.fields = fields
  }
}

// Notified on any 401 so the auth layer can drop the user (expired / revoked session).
let unauthorizedHandler = null
export function onUnauthorized(handler) {
  unauthorizedHandler = handler
}

const FIELD_LABELS = { email: 'Email', password: 'Password', full_name: 'Name' }

function friendlyFieldMessage(field, entry) {
  if (field === 'password' && entry.type === 'too_short') {
    return `Use at least ${entry.ctx?.min_length ?? 12} characters.`
  }
  if (field === 'password' && entry.type === 'too_long') return 'Use at most 128 characters.'
  if (field === 'email') return 'Enter a valid email address.'
  return entry.msg || 'Invalid value.'
}

export function errorFromBody(status, body) {
  const detail = body?.detail
  if (Array.isArray(detail)) {
    const fields = {}
    for (const entry of detail) {
      const field = String(entry.loc?.[entry.loc.length - 1] ?? 'form')
      fields[field] = friendlyFieldMessage(field, entry)
    }
    const first = Object.keys(fields)[0]
    const message = first && FIELD_LABELS[first] ? `${FIELD_LABELS[first]}: ${fields[first]}` : 'Please check the form.'
    return new ApiError(status, message, fields)
  }
  if (typeof detail === 'string') return new ApiError(status, detail)
  if (status === 429) return new ApiError(status, 'Too many requests. Please wait a moment and try again.')
  if (status >= 500) return new ApiError(status, 'The service is temporarily unavailable. Please try again in a moment.')
  return new ApiError(status, `Request failed (${status}).`)
}

async function readBody(response) {
  try {
    return await response.json()
  } catch {
    return null
  }
}

export async function api(path, { method = 'GET', json, body, signal, quiet401 = false } = {}) {
  const headers = new Headers()
  if (method !== 'GET') headers.set(CSRF_HEADER, CSRF_VALUE)
  if (json !== undefined) headers.set('Content-Type', 'application/json')
  let response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: json !== undefined ? JSON.stringify(json) : body,
      credentials: 'include',
      signal,
    })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError(0, 'Cannot reach the server. Check your connection and try again.')
  }
  if (response.status === 401 && !quiet401) unauthorizedHandler?.()
  if (!response.ok) throw errorFromBody(response.status, await readBody(response))
  if (response.status === 204) return null
  return readBody(response)
}

export const authApi = {
  me: () => api('/auth/me', { quiet401: true }),
  login: (email, password) => api('/auth/login', { method: 'POST', json: { email, password }, quiet401: true }),
  register: (email, password, fullName) =>
    api('/auth/register', {
      method: 'POST',
      json: { email, password, ...(fullName ? { full_name: fullName } : {}) },
    }),
  logout: () => api('/auth/logout', { method: 'POST', quiet401: true }),
}

export const jobsApi = {
  get: (jobId, signal) => api(`/jobs/${encodeURIComponent(jobId)}`, { signal }),

  /**
   * POST /jobs with upload progress (fetch has no upload progress, so XMLHttpRequest).
   * onProgress(fraction 0..1). Returns { job_id, status }. abort() via the returned promise's
   * `cancel` property.
   */
  submit(file, renderType, { onProgress, onUploaded } = {}) {
    const xhr = new XMLHttpRequest()
    const promise = new Promise((resolve, reject) => {
      const form = new FormData()
      form.append('audio', file)
      form.append('render_type', renderType)
      xhr.open('POST', `${API_BASE}/jobs`)
      xhr.withCredentials = true
      xhr.setRequestHeader(CSRF_HEADER, CSRF_VALUE)
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable) onProgress?.(event.loaded / event.total)
      }
      xhr.upload.onload = () => onUploaded?.()
      xhr.onload = () => {
        let body = null
        try {
          body = JSON.parse(xhr.responseText)
        } catch {
          /* not JSON */
        }
        if (xhr.status === 202) return resolve(body)
        if (xhr.status === 401) unauthorizedHandler?.()
        reject(errorFromBody(xhr.status, body))
      }
      xhr.onerror = () => reject(new ApiError(0, 'The upload was interrupted. Check your connection and try again.'))
      xhr.onabort = () => reject(new ApiError(-1, 'Upload cancelled.'))
      xhr.send(form)
    })
    promise.cancel = () => xhr.abort()
    return promise
  },
}
