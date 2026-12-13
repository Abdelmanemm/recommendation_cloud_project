import { useEffect, useState } from 'react'
import { api, getToken, setToken, whenSessionExpires } from './api.js'
import { useRequest } from './useRequest.js'
import AdminModal from './components/AdminModal.jsx'
import AuthModal from './components/AuthModal.jsx'
import Browse from './components/Browse.jsx'
import HelpModal from './components/HelpModal.jsx'
import ItemModal from './components/ItemModal.jsx'
import Recommendations from './components/Recommendations.jsx'
import './App.css'

const SESSION_KEY = 'rec-cloud-session'

// The signed-in account ({ userId, email }), kept with the token across page loads.
function savedSession() {
  if (!getToken()) return null
  try {
    const session = JSON.parse(localStorage.getItem(SESSION_KEY))
    return session && session.userId ? session : null
  } catch {
    return null
  }
}

function saveSession(session) {
  if (session) localStorage.setItem(SESSION_KEY, JSON.stringify(session))
  else localStorage.removeItem(SESSION_KEY)
}

function App() {
  const [session, setSession] = useState(savedSession)
  const [auth, setAuth] = useState(null) // null, or { mode: 'login' | 'signup', message }
  const [showHelp, setShowHelp] = useState(false)
  const [showAdmin, setShowAdmin] = useState(false)
  const [openItem, setOpenItem] = useState(null)
  const [notice, setNotice] = useState('')
  // Bumped after each rating, so the home page rows and the rating count reload.
  const [ratingsVersion, setRatingsVersion] = useState(0)
  const [filtersRetry, setFiltersRetry] = useState(0)

  const userId = session?.userId ?? null
  const me = useRequest(userId ? `me:${userId}:${ratingsVersion}` : null, () => api.me())
  const filters = useRequest(`filters:${filtersRetry}`, () => api.filters())
  const ratedCount = me.data?.ratings?.length ?? 0

  // When the API rejects the saved token (it lasts one hour), sign out and ask to sign in again.
  useEffect(() => {
    whenSessionExpires(() => {
      saveSession(null)
      setSession(null)
      setAuth({ mode: 'login', message: 'Your session has ended. Please sign in again.' })
    })
  }, [])

  // Hide the notice after a few seconds.
  useEffect(() => {
    if (!notice) return undefined
    const timer = setTimeout(() => setNotice(''), 6000)
    return () => clearTimeout(timer)
  }, [notice])

  function signedIn(answer, email, isNewAccount) {
    setToken(answer.access_token)
    const next = { userId: answer.user_id, email }
    saveSession(next)
    setSession(next)
    setAuth(null)
    setNotice(
      isNewAccount
        ? 'Welcome! Rate 5 items you know to get recommendations for your taste.'
        : 'Signed in. Your recommendations are below.',
    )
    document.getElementById('recommendations')?.scrollIntoView({ behavior: 'smooth' })
  }

  function signOut() {
    setToken(null)
    saveSession(null)
    setSession(null)
    setShowAdmin(false)
    setNotice('Signed out.')
  }

  function open(item) {
    setShowHelp(false)
    setShowAdmin(false)
    setOpenItem(item)
  }

  function rated() {
    setRatingsVersion(version => version + 1)
  }

  return (
    <>
      {openItem && (
        <ItemModal
          key={openItem.item_id}
          item={openItem}
          userId={userId}
          onOpen={open}
          onClose={() => setOpenItem(null)}
          onRated={rated}
          onSignIn={() => {
            setOpenItem(null)
            setAuth({ mode: 'login' })
          }}
        />
      )}

      {auth && (
        <AuthModal
          mode={auth.mode}
          message={auth.message}
          onModeChange={mode => setAuth({ mode })}
          onSignedIn={signedIn}
          onClose={() => setAuth(null)}
        />
      )}

      {showHelp && <HelpModal filterOptions={filters.data} onOpen={open} onClose={() => setShowHelp(false)} />}

      {showAdmin && (
        <AdminModal
          filterOptions={filters.data}
          onOpen={open}
          onAdded={() => setNotice('Product added. Search for it under Find Your Products.')}
          onClose={() => setShowAdmin(false)}
        />
      )}

      <div className="app">
        <nav className="navbar">
          <a className="brand-logo" href="#home">Reco<span>Mart</span></a>

          <div className="nav-links">
            <a href="#home">Home</a>
            <a href="#recommendations">For You</a>
            <a href="#products">Products</a>
            <button type="button" className="nav-action" onClick={() => setShowHelp(true)}>
              Help Me Choose
            </button>
            {session && (
              <button type="button" className="nav-action" onClick={() => setShowAdmin(true)}>
                Admin
              </button>
            )}
          </div>

          {session ? (
            <div className="account">
              <span className="account-email" title={session.email}>
                {session.email}
                <small>{me.data ? `${ratedCount} rating${ratedCount === 1 ? '' : 's'}` : ' '}</small>
              </span>
              <button type="button" className="login-btn" onClick={signOut}>Sign Out</button>
            </div>
          ) : (
            <div className="account">
              <button type="button" className="nav-action" onClick={() => setAuth({ mode: 'signup' })}>
                Sign Up
              </button>
              <button type="button" className="login-btn" onClick={() => setAuth({ mode: 'login' })}>
                Sign In
              </button>
            </div>
          )}
        </nav>

        {notice && (
          <div className="toast" role="status">
            <span>{notice}</span>
            <button type="button" aria-label="Dismiss" onClick={() => setNotice('')}>×</button>
          </div>
        )}

        <main>
          <section className="hero" id="home">
            <div>
              <p className="eyebrow">SMART SHOPPING EXPERIENCE</p>
              <h1>Discover products<br />you'll love.</h1>
              <p className="hero-text">
                Personalized recommendations based on your interests and taste.
              </p>
              <a href="#recommendations" className="shop-btn">See Recommendations</a>
            </div>

            <div className="hero-card">
              <span>✨</span>
              <h3>Your next favorite<br />product is waiting.</h3>
              <p>{session ? 'Rate what you know, and we learn your taste.' : 'Sign up to get picks for you.'}</p>
            </div>
          </section>

          <Recommendations
            userId={userId}
            ratedCount={ratedCount}
            refreshKey={ratingsVersion}
            onOpen={open}
            onSignUp={() => setAuth({ mode: 'signup' })}
          />

          {filters.error && (
            <div className="error-box" role="alert">
              <span>The category and brand menus could not be loaded: {filters.error.message}</span>
              <button type="button" className="clear-btn" onClick={() => setFiltersRetry(filtersRetry + 1)}>
                Try again
              </button>
            </div>
          )}

          <Browse filterOptions={filters.data} onOpen={open} />

          <section className="help-banner">
            <div>
              <p className="eyebrow">NEED A LITTLE HELP?</p>
              <h2>Not sure what to buy?</h2>
              <p>Tell us your budget and preferences. We will help you find a match.</p>
            </div>
            <button type="button" className="shop-btn" onClick={() => setShowHelp(true)}>
              Help Me Choose
            </button>
          </section>

          <footer className="footer">
            <h2>Reco<span>Mart</span></h2>
            <p>Your smart shopping experience.</p>
            <p>Recommendation &amp; Cloud Project</p>
          </footer>
        </main>
      </div>
    </>
  )
}

export default App
