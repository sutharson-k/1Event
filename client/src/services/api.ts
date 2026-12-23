import { getCatalystToken } from '../auth/catalyst'

export type FieldError = { field: string; message: string }

export class ApiError extends Error {
  status: number
  code: string
  fields: FieldError[]
  requestId: string | null

  constructor(status: number, code: string, message: string, fields: FieldError[] = [], requestId: string | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.fields = fields
    this.requestId = requestId
  }
}

export type Params = Record<string, string | number | boolean | null | undefined>
type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'

/** API origin, without a trailing slash. Empty means the same origin. */
const ORIGIN = String(import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '')
const PREFIX = '/api/v1'
const TIMEOUT_MS = 45_000 // allows for an API cold start

/** Media URLs may come back relative to the API origin. */
export function mediaUrl(url: string): string {
  return url.startsWith('/') && !url.startsWith('//') ? ORIGIN + url : url
}

function buildUrl(path: string, params?: Params): string {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== null && value !== undefined && value !== '') query.set(key, String(value))
  }
  const text = query.toString()
  return `${ORIGIN}${PREFIX}${path}${text ? `${path.includes('?') ? '&' : '?'}${text}` : ''}`
}

/** Public reads never load the sign-in SDK; everything else carries the token. */
function needsToken(method: Method, path: string): boolean {
  return method !== 'GET' || /^\/(me|admin)(\/|\?|$)/.test(path) || /^\/events\/[^/]+\/form(\?|$)/.test(path)
}

async function toApiError(response: Response): Promise<ApiError> {
  try {
    const { error } = await response.json()
    if (error?.message) {
      return new ApiError(response.status, String(error.code), String(error.message), error.fields ?? [], error.requestId ?? null)
    }
  } catch {
    // Not our JSON: fall through to a plain message.
  }
  const message =
    response.status === 401
      ? 'Your session has ended. Sign in again to continue.'
      : `The server could not complete this request (status ${response.status}). Try again in a moment.`
  return new ApiError(response.status, 'unexpected_response', message)
}

async function send(method: Method, path: string, options: { params?: Params; body?: unknown; headers?: HeadersInit }): Promise<Response> {
  const headers = new Headers(options.headers)
  const upload = options.body instanceof FormData
  if (options.body !== undefined && !upload) headers.set('Content-Type', 'application/json')
  if (needsToken(method, path)) {
    const token = await getCatalystToken()
    if (!token) throw new ApiError(401, 'signed_out', 'Sign in to continue.')
    headers.set('Authorization', token)
  }

  let response: Response
  try {
    response = await fetch(buildUrl(path, options.params), {
      method,
      headers,
      body: upload ? (options.body as FormData) : options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: upload ? undefined : AbortSignal.timeout(TIMEOUT_MS),
    })
  } catch (cause) {
    const timedOut = cause instanceof DOMException && cause.name === 'TimeoutError'
    throw new ApiError(
      0,
      timedOut ? 'timeout' : 'network',
      timedOut
        ? 'The server took too long to answer. Try again.'
        : 'The server could not be reached. Check your connection and try again.',
    )
  }
  if (!response.ok) throw await toApiError(response)
  return response
}

async function request<T>(method: Method, path: string, options: { params?: Params; body?: unknown; headers?: HeadersInit }): Promise<T> {
  // DEV is false in production builds, so this branch and the mocks are removed.
  if (import.meta.env.DEV && import.meta.env.VITE_USE_MOCKS === '1') {
    const { handleMock } = await import('../mocks/server')
    return handleMock(method, path, options.params, options.body) as Promise<T>
  }
  const response = await send(method, path, options)
  if (response.status === 204) return undefined as T
  const json = response.headers.get('content-type')?.includes('json')
  return (json ? await response.json() : await response.text()) as T
}

export const api = {
  get: <T>(path: string, params?: Params) => request<T>('GET', path, { params }),
  post: <T>(path: string, body?: unknown, headers?: HeadersInit) => request<T>('POST', path, { body, headers }),
  put: <T>(path: string, body?: unknown, headers?: HeadersInit) => request<T>('PUT', path, { body, headers }),
  patch: <T>(path: string, body?: unknown, headers?: HeadersInit) => request<T>('PATCH', path, { body, headers }),
  delete: <T>(path: string, body?: unknown, headers?: HeadersInit) => request<T>('DELETE', path, { body, headers }),
  /** For files such as .csv and .ics. */
  blob: async (path: string, params?: Params): Promise<Blob> => (await send('GET', path, { params })).blob(),
}
