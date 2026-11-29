const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''

type ErrorBody = {
  error?: {
    code?: string
    message?: string
    details?: { loc?: (string | number)[]; msg?: string }[]
  }
}

/** Error from the backend, shaped as `{ error: { code, message, details? } }`. */
export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

async function toApiError(response: Response): Promise<ApiError> {
  let body: ErrorBody = {}
  try {
    body = (await response.json()) as ErrorBody
  } catch {
    // Not JSON (e.g. a proxy error page).
  }
  const error = body.error
  const firstDetail = error?.details?.[0]
  const field = firstDetail?.loc?.at(-1)
  const message = firstDetail?.msg
    ? `${field ? `${field}: ` : ''}${firstDetail.msg}`
    : error?.message ?? `Request failed (${response.status})`
  return new ApiError(response.status, error?.code ?? 'http_error', message)
}

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'
  body?: unknown
  token?: string | null
}

export async function apiRequest<T>(
  path: string,
  { method = 'GET', body, token }: RequestOptions = {},
): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (token) headers.Authorization = `Bearer ${token}`

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })

  if (!response.ok) throw await toApiError(response)
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

export function apiGet<T>(path: string, token?: string | null): Promise<T> {
  return apiRequest<T>(path, { token })
}
