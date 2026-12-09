import { useCallback, useEffect, useState } from 'react'
import {
  ArrowUpRight,
  BriefcaseBusiness,
  Check,
  CircleUserRound,
  LoaderCircle,
  LogOut,
  Moon,
  ShieldCheck,
  Sun,
  X,
} from 'lucide-react'
import {
  clearStoredToken,
  getApplications,
  getCurrentUser,
  getProfile,
  getStoredToken,
  setStoredToken,
} from './api'
import AppHeader from './components/AppHeader'
import AutopilotView from './components/AutopilotView'
import LoginView from './components/LoginView'
import OnboardingView from './components/OnboardingView'
import ProfileView from './components/ProfileView'
import TrackerView from './components/TrackerView'

const EMPTY_PROFILE = {
  id: null,
  full_name: '',
  headline: '',
  target_roles: '',
  skills: [],
  projects: [],
  experiences: [],
  resume_text: '',
}

function isProfileComplete(profile) {
  return Boolean(
    profile?.id
    && profile.full_name?.trim()
    && profile.headline?.trim()
    && profile.target_roles?.trim()
    && profile.skills?.length
    && profile.resume_text?.trim()
  )
}

function getOnboardingIntroKey(user) {
  const identifier = user?.id ?? user?.email ?? 'unknown'
  return `roleflow_onboarding_seen:${encodeURIComponent(String(identifier))}`
}

function AccountSettingsView({
  user,
  theme,
  applicationsCount,
  onThemeToggle,
  onNavigate,
  onSignOut,
}) {
  const providerName = user.auth_provider === 'google' ? 'Google Account' : 'Email sign-in'
  const initials = (user.full_name || user.email || 'U')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join('')
    .toUpperCase()

  return (
    <section className="settings-page">
      <header className="workspace-heading">
        <span className="workspace-eyebrow">ACCOUNT <i /> PREFERENCES</span>
        <h1>Account &amp; Workspace Settings.</h1>
        <p>Manage your sign-in details, appearance, and shortcuts to your RoleFlow workspace.</p>
      </header>

      <section className="settings-shortcuts" aria-label="Workspace shortcuts">
        <button type="button" className="workspace-card settings-shortcut" onClick={() => onNavigate('profile')}>
          <span className="settings-shortcut-icon"><CircleUserRound size={20} /></span>
          <span className="settings-shortcut-copy">
            <strong>Master Profile &amp; Projects</strong>
            <small>Update skills and project experience</small>
          </span>
          <ArrowUpRight size={17} />
        </button>
        <button type="button" className="workspace-card settings-shortcut" onClick={() => onNavigate('tracker')}>
          <span className="settings-shortcut-icon settings-shortcut-icon-teal"><BriefcaseBusiness size={19} /></span>
          <span className="settings-shortcut-copy">
            <strong>Application Tracker</strong>
            <small>{applicationsCount} {applicationsCount === 1 ? 'saved application' : 'saved applications'}</small>
          </span>
          <ArrowUpRight size={17} />
        </button>
      </section>

      <article className="workspace-card settings-panel">
        <header className="settings-panel-heading">
          <span className="settings-avatar">{initials}</span>
          <div>
            <h2>Account &amp; Security</h2>
            <p>Identity and connected sign-in method.</p>
          </div>
          {user.is_email_verified && (
            <span className="settings-verified-badge"><ShieldCheck size={15} /> Verified</span>
          )}
        </header>
        <div className="settings-identity-grid">
          <div className="settings-identity">
            <span className="settings-label">Full name</span>
            <strong>{user.full_name || 'Not provided'}</strong>
          </div>
          <div className="settings-identity">
            <span className="settings-label">Email address</span>
            <strong>{user.email}</strong>
          </div>
        </div>

        <div className="settings-methods">
          <span className="settings-section-label">CONNECTED SIGN-IN METHODS</span>
          <div className="settings-method-row">
            <span><CircleUserRound size={17} /> {providerName}</span>
            <span className="settings-method-status">Primary</span>
          </div>
          <div className="settings-method-row">
            <span><ShieldCheck size={17} /> Email one-time code</span>
            <span className="settings-method-status">Available</span>
          </div>
        </div>
      </article>

      <article className="workspace-card settings-panel">
        <header className="settings-content-heading">
          <h2>Resume &amp; Outreach</h2>
          <p>Role-specific resume content and outreach are generated from your Master Profile for each application.</p>
        </header>
        <button type="button" className="settings-inline-link" onClick={() => onNavigate('profile')}>
          Review your profile and projects <ArrowUpRight size={15} />
        </button>
      </article>

      <article className="workspace-card settings-panel settings-appearance-panel">
        <div className="settings-appearance-row">
          <div>
            <h2>Appearance</h2>
            <p>Choose the theme used throughout RoleFlow.</p>
          </div>
          <button
            type="button"
            className="secondary-button settings-theme-button"
            onClick={onThemeToggle}
            aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
          >
            {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
            {theme === 'dark' ? 'Dark mode active' : 'Light mode active'}
          </button>
        </div>
        <footer className="settings-session-row">
          <div>
            <strong>Session</strong>
            <p>Your profile and application data remain in your workspace.</p>
          </div>
          <button type="button" className="secondary-button settings-signout" onClick={onSignOut}>
            <LogOut size={15} /> Sign out
          </button>
        </footer>
      </article>
    </section>
  )
}

export default function App() {
  const [user, setUser] = useState(null)
  const [authChecking, setAuthChecking] = useState(true)
  const [authError, setAuthError] = useState('')
  const [theme, setTheme] = useState(() => (
    window.localStorage.getItem('roleflow_theme') === 'light' ? 'light' : 'dark'
  ))
  const [view, setView] = useState('autopilot')
  const [showOnboardingIntro, setShowOnboardingIntro] = useState(false)
  const [profile, setProfile] = useState(null)
  const [profileLoading, setProfileLoading] = useState(true)
  const [profileError, setProfileError] = useState('')
  const [profileReload, setProfileReload] = useState(0)
  const [applications, setApplications] = useState([])
  const [toast, setToast] = useState('')

  const handleSignOut = useCallback((message = '') => {
    clearStoredToken()
    setUser(null)
    setProfile(null)
    setShowOnboardingIntro(false)
    setProfileError('')
    setProfileLoading(false)
    setApplications([])
    setView('autopilot')
    if (message) setToast(message)
  }, [])

  const refreshApplications = useCallback(async () => {
    const updatedApplications = await getApplications()
    setApplications(updatedApplications)
    return updatedApplications
  }, [])

  useEffect(() => {
    window.localStorage.setItem('roleflow_theme', theme)
    const themeColor = document.querySelector('meta[name="theme-color"]')
    if (themeColor) themeColor.setAttribute('content', theme === 'dark' ? '#15121a' : '#fef7ff')
  }, [theme])

  useEffect(() => {
    let active = true

    async function initAuth() {
      const rawHash = window.location.hash.startsWith('#')
        ? window.location.hash.slice(1)
        : ''
      if (rawHash) {
        const params = new URLSearchParams(rawHash)
        const callbackToken = params.get('auth_token')
        const callbackError = params.get('auth_error')
        if (callbackToken || callbackError) {
          window.history.replaceState(null, '', window.location.pathname + window.location.search)
        }
        if (callbackError && active) setAuthError(callbackError)
        if (callbackToken) setStoredToken(callbackToken)
      }

      const token = getStoredToken()
      if (!token) {
        if (active) setAuthChecking(false)
        return
      }

      try {
        const currentUser = await getCurrentUser()
        if (active) {
          setShowOnboardingIntro(window.localStorage.getItem(getOnboardingIntroKey(currentUser)) !== 'true')
          setUser(currentUser)
        }
      } catch {
        clearStoredToken()
      } finally {
        if (active) setAuthChecking(false)
      }
    }

    initAuth()
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!user) {
      return undefined
    }

    let active = true

    getProfile()
      .then((data) => {
        if (active) {
          setProfile({ ...EMPTY_PROFILE, ...data })
          setProfileError('')
        }
      })
      .catch((error) => {
        if (!active) return
        if (error.status === 401) {
          handleSignOut('Session expired. Please sign in again.')
        } else {
          setProfileError(error.message)
        }
      })
      .finally(() => {
        if (active) setProfileLoading(false)
      })

    getApplications()
      .then((data) => {
        if (active) setApplications(data)
      })
      .catch((error) => {
        if (!active) return
        if (error.status === 401) {
          handleSignOut('Session expired. Please sign in again.')
        } else {
          setToast(error.message)
        }
      })

    return () => { active = false }
  }, [user, profileReload, handleSignOut])

  useEffect(() => {
    if (!toast) return undefined
    const timer = window.setTimeout(() => setToast(''), 4500)
    return () => window.clearTimeout(timer)
  }, [toast])

  function handleAuthenticated(token, signedInUser) {
    setStoredToken(token)
    setAuthError('')
    setProfileError('')
    setProfileLoading(true)
    setShowOnboardingIntro(window.localStorage.getItem(getOnboardingIntroKey(signedInUser)) !== 'true')
    setUser(signedInUser)
    setView('autopilot')
  }

  const markOnboardingIntroSeen = useCallback(() => {
    if (user) window.localStorage.setItem(getOnboardingIntroKey(user), 'true')
  }, [user])

  function handleProfileSaved(updatedProfile) {
    setProfile({ ...EMPTY_PROFILE, ...updatedProfile })
    setProfileError('')
    setView('autopilot')
    setToast('Profile saved. Your job workspace is ready.')
  }

  async function handleApplicationSaved() {
    try {
      await refreshApplications()
    } catch (error) {
      setToast(`Analysis saved, but the tracker could not refresh: ${error.message}`)
    }
  }

  function toggleTheme() {
    setTheme((current) => current === 'light' ? 'dark' : 'light')
  }

  const profileComplete = isProfileComplete(profile)

  return (
    <div className="app-shell" data-theme={theme}>
      <main>
        {authChecking ? (
          <div className="loading-state"><LoaderCircle className="spin" size={22} /> Restoring your RoleFlow session…</div>
        ) : !user ? (
          <LoginView
            onAuthenticated={handleAuthenticated}
            initialError={authError}
            theme={theme}
            onThemeToggle={toggleTheme}
          />
        ) : profileLoading ? (
          <div className="loading-state app-loading-state"><LoaderCircle className="spin" size={22} /> Loading your workspace…</div>
        ) : profileError ? (
          <section className="profile-load-error" role="alert">
            <p>{profileError}</p>
            <button
              type="button"
              className="primary-button"
              onClick={() => {
                setProfileLoading(true)
                setProfileReload((count) => count + 1)
              }}
            >
              Try again
            </button>
          </section>
        ) : !profileComplete && view === 'autopilot' ? (
          <OnboardingView
            user={user}
            profile={profile || EMPTY_PROFILE}
            theme={theme}
            showIntro={showOnboardingIntro}
            onIntroSeen={markOnboardingIntroSeen}
            onThemeToggle={toggleTheme}
            applicationsCount={applications.length}
            onNavigate={setView}
            onSignOut={() => handleSignOut('Signed out of RoleFlow.')}
            onProfileSaved={handleProfileSaved}
          />
        ) : (
          <>
            <AppHeader
              user={user}
              theme={theme}
              applicationsCount={applications.length}
              onThemeToggle={toggleTheme}
              onNavigate={setView}
              onSignOut={() => handleSignOut('Signed out of RoleFlow.')}
            />
            <div className="workspace-main">
              {view === 'autopilot' && profileComplete && (
                <AutopilotView
                  profile={profile}
                  applications={applications}
                  onOpenProfile={() => setView('profile')}
                  onOpenTracker={() => setView('tracker')}
                  onApplicationSaved={handleApplicationSaved}
                />
              )}
              {view === 'profile' && (
                <ProfileView
                  initialProfile={profile}
                  onSaved={handleProfileSaved}
                  onCancel={() => setView('autopilot')}
                />
              )}
              {view === 'tracker' && <TrackerView onApplicationsChanged={refreshApplications} />}
              {view === 'settings' && (
                <AccountSettingsView
                  user={user}
                  theme={theme}
                  applicationsCount={applications.length}
                  onThemeToggle={toggleTheme}
                  onNavigate={setView}
                  onSignOut={() => handleSignOut('Signed out of RoleFlow.')}
                />
              )}
            </div>
          </>
        )}
      </main>

      {toast && (
        <div className="toast-message" role="status">
          {toast.startsWith('Profile saved') || toast.startsWith('Signed out') ? <Check size={15} /> : <X size={15} />}
          <span>{toast}</span>
          <button type="button" onClick={() => setToast('')} aria-label="Dismiss notification">
            <X size={14} />
          </button>
        </div>
      )}
    </div>
  )
}
