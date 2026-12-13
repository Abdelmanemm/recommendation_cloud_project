// Every call the website makes to the API (docs/api.md) goes through this file.
//
// The base URL is VITE_API_URL, default "/api": on the server and in Docker,
// Nginx passes /api/... on to the API with the prefix removed. In development
// `npm run dev` does the same (see vite.config.js).

const BASE_URL = (import.meta.env.VITE_API_URL || '/api').replace(/\/+$/, '')
const TOKEN_KEY = 'rec-cloud-token'

let token = localStorage.getItem(TOKEN_KEY)
let onSessionExpired = () => {}

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

export function getToken() {
  return token
}

export function setToken(value) {
  token = value || null
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

// Called once by the app: what to do when the API rejects the saved token.
export function whenSessionExpires(callback) {
  onSessionExpired = callback
}

// FastAPI errors are {"detail": "text"} or, for invalid input (422),
// {"detail": [{"loc": [...], "msg": "..."}]}. Turn both into one sentence.
function errorMessage(status, body) {
  const detail = body && body.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map(problem => {
        const field = (problem.loc || []).filter(part => part !== 'body' && part !== 'query').join(' ')
        const message = String(problem.msg || 'is not valid').replace(/^Value error, /, '')
        return field ? `${field.replace(/_/g, ' ')}: ${message}` : message
      })
      .join('. ')
  }
  if (status >= 500) return 'The server had a problem. Please try again in a moment.'
  return `Request failed (${status}).`
}

async function request(method, path, { body, query } = {}) {
  let url = BASE_URL + path
  if (query) {
    const params = new URLSearchParams()
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== null && value !== '') params.set(key, value)
    }
    const text = params.toString()
    if (text) url += `?${text}`
  }

  const sentToken = token
  const headers = { Accept: 'application/json' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (sentToken) headers.Authorization = `Bearer ${sentToken}`

  let response
  try {
    response = await fetch(url, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'Cannot reach the server. Check your connection and try again.')
  }

  let data = null
  const text = await response.text()
  if (text) {
    try {
      data = JSON.parse(text)
    } catch {
      data = null
    }
  }

  if (!response.ok) {
    // A 401 on a request that carried a token means the token expired (after
    // one hour) or is no longer valid: log out and ask the user to sign in.
    if (response.status === 401 && sentToken) {
      setToken(null)
      onSessionExpired()
      throw new ApiError(401, 'Your session has ended. Please sign in again.')
    }
    throw new ApiError(response.status, errorMessage(response.status, data))
  }
  return data
}

export const api = {
  signupOptions: () => request('GET', '/signup-options'),
  register: account => request('POST', '/register', { body: account }),
  login: (email, password) => request('POST', '/login', { body: { email, password } }),
  me: () => request('GET', '/me'),

  items: query => request('GET', '/items', { query }),
  item: itemId => request('GET', `/items/${itemId}`),
  filters: () => request('GET', '/filters'),
  rate: (itemId, rating) => request('PUT', `/items/${itemId}/rating`, { body: { rating } }),

  recommendations: n => request('GET', '/recommendations', { query: { n } }),
  similar: (itemId, n) => request('GET', `/similar/${itemId}`, { query: { n } }),
  helpMeChoose: choice => request('POST', '/help-me-choose', { body: choice }),

  addItem: item => request('POST', '/admin/items', { body: item }),
}
