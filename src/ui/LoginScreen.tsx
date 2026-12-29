import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { loadFromServer, login, useSyncStore } from '../storage'
import { Button } from './Button'
import './LoginScreen.css'

export function LoginScreen() {
  const { t } = useTranslation('common')
  const status = useSyncStore((s) => s.status)
  const error = useSyncStore((s) => s.error)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPw, setShowPw] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)

  if (status === 'loading') {
    return (
      <div className="gate">
        <div className="gate__card card muted">{t('login.loading')}</div>
      </div>
    )
  }

  if (status !== 'login') {
    return (
      <div className="gate">
        <div className="gate__card card">
          <div className="gate__title">{t('login.offlineTitle')}</div>
          <p className="muted">
            {t('login.offlineText')}
            {error ? ` ${error}` : ''}
          </p>
          <Button variant="primary" onClick={() => void loadFromServer(true)}>
            {t('login.retry')}
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="login-page">
      <div className="login-brand" aria-hidden="true">
        <svg
          viewBox="0 0 64 64"
          width="72"
          height="72"
          fill="none"
          stroke="currentColor"
          strokeWidth="3"
          strokeLinejoin="round"
        >
          <path d="M8 30 32 10l24 20" />
          <path d="M14 26v28h36V26" />
          <path d="M26 54V38h12v16" />
        </svg>
        <h2>House Planner</h2>
        <p>Plan your land, design your home.</p>
      </div>

      <form
        className="login-card"
        onSubmit={async (e) => {
          e.preventDefault()
          if (!username.trim() || !password || busy) return
          setBusy(true)
          setMessage(await login(password, username.trim()))
          setBusy(false)
        }}
      >
        <h1>House Planner</h1>

        <label htmlFor="login-username">Username</label>
        <input
          id="login-username"
          type="text"
          autoFocus
          autoComplete="username"
          value={username}
          onChange={(e) => {
            setUsername(e.target.value)
            setMessage(null)
          }}
          aria-invalid={!!message}
        />

        <label htmlFor="login-password">{t('login.password')}</label>
        <div className="login-pw">
          <input
            id="login-password"
            type={showPw ? 'text' : 'password'}
            autoComplete="current-password"
            value={password}
            onChange={(e) => {
              setPassword(e.target.value)
              setMessage(null)
            }}
            aria-invalid={!!message}
          />
          <button
            type="button"
            className="login-toggle"
            onClick={() => setShowPw((v) => !v)}
          >
            {showPw ? 'Hide' : 'Show'}
          </button>
        </div>

        {message && (
          <div className="login-error" role="alert">
            {message}
          </div>
        )}

        <button type="submit" className="login-submit" disabled={busy || !password || !username.trim()}>
          {busy ? t('login.checking') : t('login.signIn')}
        </button>
      </form>
    </div>
  )
}
