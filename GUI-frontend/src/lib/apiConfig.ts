/**
 * Centralized API configuration.
 *
 * Reads VITE_API_URL at Vite build time and normalizes it.
 * In production, throws if the backend URL is missing so the problem
 * is caught at build time instead of silently sending requests to
 * the frontend origin.
 */
const envBackendUrl = import.meta.env.VITE_API_URL?.trim();

if (import.meta.env.PROD && !envBackendUrl) {
  throw new Error(
    "VITE_API_URL is missing from the production build. " +
      "Set it in your Vercel project settings and redeploy.",
  )
}

const API_BASE_URL = envBackendUrl
  ? envBackendUrl.replace(/\/+$/, "")
  : "http://localhost:8765"

if (import.meta.env.DEV) {
  console.debug("[apiConfig] API_BASE_URL:", API_BASE_URL)
}

export { API_BASE_URL }

/**
 * Build an absolute API URL from a relative path.
 * Ensures no double slashes between base and path.
 */
export function apiUrl(path: string): string {
  const normalizedPath = path.replace(/^\/+/, "")
  return `${API_BASE_URL}/${normalizedPath}`
}

/**
 * Build fetch options with an Authorization header when a JWT is provided.
 */
export function authHeaders(token: string | null): Record<string, string> {
  const headers: Record<string, string> = {}
  if (token) {
    headers["Authorization"] = `Bearer ${token}`
  }
  return headers
}