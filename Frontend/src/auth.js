// Login session: remembered in this browser until the user logs out or the token expires (24 h).
// Every request to the backend automatically carries the token, so the backend can check the role.

const KEY = "aaua_keeper_session"
const BACKEND = "http://localhost:3000"

export function loadSession() {
  try { return JSON.parse(window.localStorage.getItem(KEY)) || null } catch { return null }
}

export function saveSession(user) {
  try { window.localStorage.setItem(KEY, JSON.stringify(user)) } catch { /* private window: session lasts until refresh */ }
}

export function clearSession() {
  try { window.localStorage.removeItem(KEY) } catch { /* ignore */ }
}

// Adds "Authorization: Bearer <token>" to backend requests. Installed once in main.jsx.
export function installAuthFetch() {
  if (window.__authFetchInstalled) return
  window.__authFetchInstalled = true
  const original = window.fetch.bind(window)
  window.fetch = (input, init = {}) => {
    const url = typeof input === "string" ? input : input.url
    const session = loadSession()
    if (session?.token && url.startsWith(BACKEND)) {
      const headers = new Headers(init.headers || (typeof input === "string" ? undefined : input.headers))
      if (!headers.has("Authorization")) headers.set("Authorization", "Bearer " + session.token)
      init = { ...init, headers }
    }
    return original(input, init)
  }
}
