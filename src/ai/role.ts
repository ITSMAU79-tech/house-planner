import { useEffect, useState } from 'react'

export type Role = 'admin' | 'user'

/** Asks the server who is signed in. Used only to hide admin-only buttons; the server enforces the rule. */
export function useRole(): Role | null {
  const [role, setRole] = useState<Role | null>(null)
  useEffect(() => {
    let alive = true
    fetch('/api/role.php', { credentials: 'same-origin', headers: { 'X-Requested-With': 'fetch' } })
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { role?: string } | null) => {
        if (alive) setRole(d?.role === 'admin' ? 'admin' : 'user')
      })
      .catch(() => {
        if (alive) setRole('user')
      })
    return () => {
      alive = false
    }
  }, [])
  return role
}
