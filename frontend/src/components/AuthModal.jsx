import { useState } from 'react'
import { api } from '../api.js'
import { useRequest } from '../useRequest.js'
import { ErrorBox, Loading } from './StatusMessage.jsx'

const LABELS = { age_group: 'Age group', gender: 'Gender', city: 'City' }

// Sign in (POST /login) and create an account (POST /register). The sign-up
// menus use GET /signup-options: the API accepts only those values.
export default function AuthModal({ mode, message, onModeChange, onSignedIn, onClose }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [retry, setRetry] = useState(0)
  const options = useRequest(mode === 'signup' ? `options:${retry}` : null, () => api.signupOptions())

  function switchTo(next) {
    setError(null)
    onModeChange(next)
  }

  async function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const email = String(form.get('email')).trim()
    const password = String(form.get('password'))
    setError(null)

    if (mode === 'signup') {
      if (password.length < 8) {
        setError({ message: 'The password must have at least 8 characters.' })
        return
      }
      if (password !== form.get('confirmPassword')) {
        setError({ message: 'The passwords do not match.' })
        return
      }
    }

    setBusy(true)
    try {
      const answer =
        mode === 'signup'
          ? await api.register({
              email,
              password,
              age_group: form.get('age_group'),
              gender: form.get('gender'),
              city: form.get('city'),
            })
          : await api.login(email, password)
      onSignedIn(answer, email, mode === 'signup')
    } catch (failure) {
      if (failure.status === 401) setError({ message: 'Wrong email or password.' })
      else if (failure.status === 409) setError({ message: 'This email is already registered. Sign in instead.' })
      else setError(failure)
    } finally {
      setBusy(false)
    }
  }

  const signup = mode === 'signup'

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div
        className="login-modal"
        role="dialog"
        aria-modal="true"
        aria-label={signup ? 'Create account' : 'Sign in'}
        onClick={event => event.stopPropagation()}
      >
        <button type="button" className="close-btn" aria-label="Close" onClick={onClose}>×</button>

        <h2>{signup ? 'Create Account' : 'Welcome Back!'}</h2>
        <p>{signup ? "Join RecoMart and discover products you'll love." : 'Sign in to discover products picked for you.'}</p>
        {message && <p className="notice">{message}</p>}

        <form onSubmit={submit} key={mode}>
          <label htmlFor="auth-email">Email Address</label>
          <input id="auth-email" name="email" type="email" autoComplete="email" placeholder="Enter your email" required />

          <label htmlFor="auth-password">Password</label>
          <input
            id="auth-password"
            name="password"
            type="password"
            autoComplete={signup ? 'new-password' : 'current-password'}
            placeholder={signup ? 'At least 8 characters' : 'Enter your password'}
            minLength={signup ? 8 : undefined}
            required
          />

          {signup && (
            <>
              <label htmlFor="auth-confirm">Confirm Password</label>
              <input
                id="auth-confirm"
                name="confirmPassword"
                type="password"
                autoComplete="new-password"
                placeholder="Confirm your password"
                required
              />

              <p className="form-hint">We use these to suggest what is popular with people like you.</p>
              {options.loading && <Loading text="Loading sign-up options…" />}
              <ErrorBox error={options.error} onRetry={() => setRetry(retry + 1)} />
              {options.data &&
                Object.keys(LABELS).map(field => (
                  <div key={field}>
                    <label htmlFor={`auth-${field}`}>{LABELS[field]}</label>
                    <select id={`auth-${field}`} name={field} required defaultValue="">
                      <option value="" disabled>Choose…</option>
                      {options.data[field].map(value => (
                        <option key={value} value={value}>{value.charAt(0).toUpperCase() + value.slice(1)}</option>
                      ))}
                    </select>
                  </div>
                ))}
            </>
          )}

          <ErrorBox error={error} />
          <button type="submit" className="submit-btn" disabled={busy || (signup && !options.data)}>
            {busy ? 'Please wait…' : signup ? 'Create Account' : 'Sign In'}
          </button>
        </form>

        <p className="signup-text">
          {signup ? 'Already have an account? ' : "Don't have an account? "}
          <button type="button" className="signup-link" onClick={() => switchTo(signup ? 'login' : 'signup')}>
            {signup ? 'Sign In' : 'Sign Up'}
          </button>
        </p>
      </div>
    </div>
  )
}
