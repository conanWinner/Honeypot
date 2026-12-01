// Operator code for the analyst room. Kept in localStorage so a judge who opened
// the unlock link once does not type it again in that browser.
const KEY = 'gianan-admin'

export function getAdminToken(): string {
  try {
    return localStorage.getItem(KEY) ?? ''
  } catch {
    return ''
  }
}

export function setAdminToken(token: string): void {
  try {
    localStorage.setItem(KEY, token)
  } catch {
    // Storage blocked: the code only lasts until reload.
  }
}

export function clearAdminToken(): void {
  try {
    localStorage.removeItem(KEY)
    sessionStorage.removeItem(KEY)
  } catch {
    // Nothing stored.
  }
}

// Unlock link: /phan-tich/demo?ma=<ADMIN_TOKEN>. Store the code, then drop it
// from the address bar so it is not bookmarked, shared or sent as a referrer.
export function captureTokenFromUrl(): void {
  const url = new URL(window.location.href)
  const token = url.searchParams.get('ma')?.trim()
  if (!token) return
  setAdminToken(token)
  url.searchParams.delete('ma')
  window.history.replaceState(window.history.state, '', url.pathname + url.search + url.hash)
}
