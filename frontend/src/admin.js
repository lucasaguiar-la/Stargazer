import { useSyncExternalStore } from 'react'

// Admin mode: the token the server checked (GET /admin/session), kept for this tab only.
// sessionStorage, not localStorage, so closing the tab signs out. A public visitor never
// has one, and the buttons that need it do not show for them.
const KEY = 'stargazer.admin_token'
const EVENT = 'stargazer:admin-change'

export function getAdminToken() {
  try {
    return sessionStorage.getItem(KEY)
  } catch {
    return null // storage blocked: no admin mode
  }
}

export function setAdminToken(token) {
  try {
    if (token) sessionStorage.setItem(KEY, token)
    else sessionStorage.removeItem(KEY)
  } catch {
    // nothing to keep it in
  }
  window.dispatchEvent(new Event(EVENT))
}

function subscribe(onChange) {
  window.addEventListener(EVENT, onChange)
  return () => window.removeEventListener(EVENT, onChange)
}

// True while this tab holds an admin token.
export function useAdmin() {
  return useSyncExternalStore(subscribe, () => getAdminToken() !== null, () => false)
}
