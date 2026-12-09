import { useEffect, useState } from 'react'
import {
  ArrowRight,
  Check,
  Eye,
  EyeOff,
  KeyRound,
  LoaderCircle,
  Lock,
  Mail,
  Moon,
  ShieldCheck,
  Sparkles,
  Sun,
  UserRound,
} from 'lucide-react'
import {
  devGoogleLogin,
  getAuthConfig,
  getGoogleLoginUrl,
  loginUser,
  registerUser,
  requestEmailOtp,
  verifyEmailOtp,
} from '../api'
import logoDark from '../assets/logo-light-opposite.png'
import logoLight from '../assets/logo-light.png'

// Password rules shared in the UI so users get instant feedback matching FastAPI validation.
const PASSWORD_RULES = [
  { id: 'length', label: '8+ characters', test: (value) => value.length >= 8 },
  { id: 'upper', label: '1 uppercase (A-Z)', test: (value) => /[A-Z]/.test(value) },
  { id: 'lower', label: '1 lowercase (a-z)', test: (value) => /[a-z]/.test(value) },
  { id: 'number', label: '1 number (0-9)', test: (value) => /[0-9]/.test(value) },
  { id: 'special', label: '1 special (!@#$...)', test: (value) => /[^A-Za-z0-9\s]/.test(value) },
]

function GoogleGlyph() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.49 12.27c0-.79-.07-1.54-.2-2.27H12v4.3h6.44a5.5 5.5 0 0 1-2.39 3.61v3h3.87c2.26-2.08 3.57-5.15 3.57-8.64Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.07 7.93-2.91l-3.87-3c-1.07.72-2.44 1.15-4.06 1.15-3.12 0-5.77-2.11-6.72-4.96H1.28v3.1A12 12 0 0 0 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.28A7.2 7.2 0 0 1 4.9 12c0-.79.14-1.56.38-2.28v-3.1H1.28A12 12 0 0 0 0 12c0 1.94.46 3.77 1.28 5.38l4-3.1Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.76c1.76 0 3.34.61 4.59 1.8l3.44-3.44C17.95 1.19 15.24 0 12 0A12 12 0 0 0 1.28 6.62l4 3.1C6.23 6.87 8.88 4.76 12 4.76Z"
      />
    </svg>
  )
}

export default function LoginView({ onAuthenticated, initialError = '', theme, onThemeToggle }) {
  // Sign-in mode: 'login' | 'register' | 'otp'
  const [mode, setMode] = useState('register')
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)

  // Email OTP state
  const [otpStep, setOtpStep] = useState('request') // 'request' | 'verify'
  const [otpCode, setOtpCode] = useState('')
  const [otpHint, setOtpHint] = useState('')
  const [otpMessage, setOtpMessage] = useState('')

  // Google OAuth capability & local dev fallback
  const [authConfig, setAuthConfig] = useState({ google_enabled: false, smtp_enabled: false })
  const [showGoogleSetupNote, setShowGoogleSetupNote] = useState(false)

  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState(initialError)

  useEffect(() => {
    let active = true
    getAuthConfig()
      .then((config) => {
        if (active && config) setAuthConfig(config)
      })
      .catch(() => {
        // Ignore if backend is offline; submitting will surface a clear connection error.
      })
    return () => { active = false }
  }, [])

  const passwordChecks = PASSWORD_RULES.map((rule) => ({
    ...rule,
    met: rule.test(password),
  }))
  const isPasswordStrong = passwordChecks.every((rule) => rule.met)

  function switchMode(nextMode) {
    setMode(nextMode)
    setError('')
    setShowGoogleSetupNote(false)
    if (nextMode !== 'otp') {
      setOtpStep('request')
      setOtpHint('')
      setOtpMessage('')
    }
  }

  async function handlePasswordSubmit(event) {
    event.preventDefault()
    setError('')

    if (mode === 'register' && !isPasswordStrong) {
      setError('Please satisfy all 5 password requirements before creating your account.')
      return
    }

    setSubmitting(true)
    try {
      const result =
        mode === 'register'
          ? await registerUser({
              full_name: fullName.trim() || email.split('@')[0] || 'RoleFlow User',
              email,
              password,
            })
          : await loginUser({ email, password })
      onAuthenticated(result.access_token, result.user)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setSubmitting(false)
    }
  }

  async function handleRequestOtp(event) {
    event.preventDefault()
    setError('')
    setOtpHint('')
    setOtpMessage('')
    setSubmitting(true)

    try {
      const result = await requestEmailOtp({ email, full_name: fullName || undefined })
      setOtpStep('verify')
      setOtpMessage(result.message || 'Check your inbox for the 6-digit code.')
      if (result.dev_otp) {
        setOtpHint(result.dev_otp)
      }
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setSubmitting(false)
    }
  }

  async function handleVerifyOtp(event) {
    event.preventDefault()
    setError('')
    setSubmitting(true)

    try {
      const result = await verifyEmailOtp({
        email,
        otp: otpCode,
        full_name: fullName || undefined,
      })
      onAuthenticated(result.access_token, result.user)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setSubmitting(false)
    }
  }

  function handleGoogleClick() {
    setError('')
    if (authConfig.google_enabled) {
      window.location.assign(getGoogleLoginUrl())
      return
    }
    setShowGoogleSetupNote((prev) => !prev)
  }

  async function handleDevGoogleFallback() {
    setError('')
    setSubmitting(true)
    try {
      const result = await devGoogleLogin({
        email: email.trim() || 'alex.rivera@gmail.com',
        full_name: fullName.trim() || 'Alex Rivera',
      })
      onAuthenticated(result.access_token, result.user)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="auth-page" data-theme={theme}>
      <div className="auth-atmosphere" aria-hidden="true">
        <span className="auth-glow auth-glow-primary" />
        <span className="auth-glow auth-glow-secondary" />
        <svg viewBox="0 0 1440 900" preserveAspectRatio="none">
          <circle cx="320" cy="450" r="380" fill="none" />
          <circle cx="320" cy="450" r="240" fill="none" />
          <path d="M-80,720 C360,540 840,860 1520,580" fill="none" />
        </svg>
      </div>
      <div className="auth-shell">
        <header className="auth-topbar">
          <div className="auth-brand">
            <span className="auth-brand-mark">
              <img src={theme === 'dark' ? logoDark : logoLight} alt="" />
            </span>
            <span>roleflow</span>
          </div>
          <button
            type="button"
            className="auth-theme-toggle"
            onClick={onThemeToggle}
            aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
            title={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
          >
            {theme === 'light' ? <Moon size={15} /> : <Sun size={15} />}
          </button>
        </header>

        <main className="auth-main">
        <aside className="auth-promo">
          <div className="auth-promo-copy">
            <span className="auth-pill">CAREER AUTOPILOT</span>
            <h1>Every application, <em>tailored to your real story.</em></h1>
            <p>
              Paste any job description. Roleflow audits your match against ATS criteria,
              crafts a tailored PDF from your real projects, and tracks every move.
            </p>
          </div>
          <div className="auth-privacy">
            <ShieldCheck size={13} />
            <span>Private by design · Grounded strictly in your profile</span>
          </div>
        </aside>

        <section className="auth-form-panel">
          <div className="auth-form-content">
          <article className="auth-glass-card">
            <header className="auth-form-heading">
              <h2>{mode === 'register' ? 'Create your account' : mode === 'otp' ? 'Sign in with email' : 'Welcome back'}</h2>
              <p>
                {mode === 'register'
                  ? 'Start tailoring your resume and tracking applications in seconds.'
                  : mode === 'login'
                    ? 'Log in to go straight to your job workspace.'
                    : otpStep === 'request'
                      ? 'We will send a 6-digit one-time code to your email.'
                      : 'Enter the 6-digit code sent to your email.'}
              </p>
            </header>

            <button
              type="button"
              onClick={handleGoogleClick}
              disabled={submitting}
              className="auth-google-button w-full flex items-center justify-center gap-2.5 rounded-xl border border-purple-200/70 bg-white/90 hover:bg-purple-50/50 text-slate-700 font-semibold text-xs py-2.5 px-4 transition-all shadow-xs"
            >
              <GoogleGlyph />
              <span>Continue with Google</span>
            </button>

            {showGoogleSetupNote && !authConfig.google_enabled && (
              <div className="auth-google-note mt-3 rounded-xl border border-purple-200/70 bg-purple-50/60 p-3.5 text-[11px] text-slate-600 space-y-2">
            <p className="font-semibold text-slate-800 m-0">Google OAuth is not configured yet</p>
            <p className="m-0 leading-relaxed">
              Add <code className="px-1 py-0.5 rounded bg-white border border-purple-200/70">GOOGLE_CLIENT_ID</code> and{' '}
              <code className="px-1 py-0.5 rounded bg-white border border-purple-200/70">GOOGLE_CLIENT_SECRET</code> to{' '}
              <code className="px-1 py-0.5 rounded bg-white border border-purple-200/70">backend/.env</code> for live Google sign-in,
              or test the Google account flow locally below:
            </p>
            <button
              type="button"
              onClick={handleDevGoogleFallback}
              disabled={submitting}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#7C3AED] hover:bg-[#6D28D9] text-white font-semibold text-[11px] px-3 py-1.5 transition-colors"
            >
              <Sparkles size={13} />
              Continue with Demo Google Account
            </button>
          </div>
            )}

            <div className="auth-divider my-5 flex items-center gap-3">
              <span className="h-px flex-1 bg-purple-100" />
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                {mode === 'otp' ? 'or sign in with a 6-digit code' : 'or with email & password'}
              </span>
              <span className="h-px flex-1 bg-purple-100" />
            </div>

            {error && (
              <div className="auth-error mb-4 rounded-xl border border-rose-200 bg-rose-50/90 px-3.5 py-2.5 text-xs text-rose-700" role="alert">
                {error}
              </div>
            )}

            {mode !== 'otp' ? (
          <form onSubmit={handlePasswordSubmit} className="space-y-4">
            <label className="block text-[11px] font-semibold text-slate-600">
              Email address
              <div className="relative mt-1.5">
                <Mail size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="you@example.com"
                  className="auth-input w-full h-10 rounded-xl border border-purple-200/70 bg-white/80 pl-9 pr-3 text-xs text-slate-800 outline-none focus:border-[#7C3AED] focus:ring-3 focus:ring-purple-500/10"
                />
              </div>
            </label>

            <label className="block text-[11px] font-semibold text-slate-600">
              <span className="auth-password-label">
                Password
                {mode === 'register' && <small>Min. 8 characters</small>}
              </span>
              <div className="relative mt-1.5">
                <Lock size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                <input
                  type={showPassword ? 'text' : 'password'}
                  required
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder={mode === 'register' ? 'Create a strong password' : 'Enter your password'}
                  className="auth-input w-full h-10 rounded-xl border border-purple-200/70 bg-white/80 pl-9 pr-10 text-xs text-slate-800 outline-none focus:border-[#7C3AED] focus:ring-3 focus:ring-purple-500/10"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 p-1"
                >
                  {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
            </label>
            <button
              type="submit"
              disabled={submitting || (mode === 'register' && !isPasswordStrong)}
              className="primary-button w-full"
            >
              {submitting ? (
                <>
                  <LoaderCircle className="spin" size={16} />
                  {mode === 'register' ? 'Creating account…' : 'Signing in…'}
                </>
              ) : (
                <>
                  {mode === 'register' ? 'Create account' : 'Sign in'}
                  <ArrowRight size={15} />
                </>
              )}
            </button>
          </form>
        ) : otpStep === 'request' ? (
          /* Email OTP Step 1: Request 6-digit code */
          <form onSubmit={handleRequestOtp} className="space-y-4">
            <label className="block text-[11px] font-semibold text-slate-600">
              Email address
              <div className="relative mt-1.5">
                <Mail size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="you@example.com"
                  className="auth-input w-full h-10 rounded-xl border border-purple-200/70 bg-white/80 pl-9 pr-3 text-xs text-slate-800 outline-none focus:border-[#7C3AED] focus:ring-3 focus:ring-purple-500/10"
                />
              </div>
            </label>

            <label className="block text-[11px] font-semibold text-slate-600">
              Full name <span className="font-normal text-slate-400">(optional for new accounts)</span>
              <div className="relative mt-1.5">
                <UserRound size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  value={fullName}
                  onChange={(event) => setFullName(event.target.value)}
                  placeholder="Alex Morgan"
                  className="auth-input w-full h-10 rounded-xl border border-purple-200/70 bg-white/80 pl-9 pr-3 text-xs text-slate-800 outline-none focus:border-[#7C3AED] focus:ring-3 focus:ring-purple-500/10"
                />
              </div>
            </label>

            <button type="submit" disabled={submitting} className="primary-button w-full">
              {submitting ? (
                <>
                  <LoaderCircle className="spin" size={16} />
                  Sending 6-digit code…
                </>
              ) : (
                <>
                  Send 6-digit code
                  <Mail size={15} />
                </>
              )}
            </button>
          </form>
        ) : (
          /* Email OTP Step 2: Verify 6-digit code */
          <form onSubmit={handleVerifyOtp} className="space-y-4">
            {otpMessage && (
              <div className="rounded-xl border border-purple-200/70 bg-purple-50/70 px-3.5 py-2.5 text-xs text-slate-700">
                {otpMessage}
              </div>
            )}

            {otpHint && (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50/80 px-3.5 py-2.5 text-xs text-emerald-800 flex items-center justify-between gap-2">
                <span>
                  Local dev OTP code: <strong className="tracking-widest font-mono">{otpHint}</strong>
                </span>
                <button
                  type="button"
                  onClick={() => setOtpCode(otpHint)}
                  className="text-[11px] font-semibold text-emerald-700 underline hover:text-emerald-900"
                >
                  Auto-fill
                </button>
              </div>
            )}

            <label className="block text-[11px] font-semibold text-slate-600">
              6-digit verification code for <span className="text-[#7C3AED]">{email}</span>
              <div className="relative mt-1.5">
                <KeyRound size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  inputMode="numeric"
                  pattern="\d{6}"
                  maxLength={6}
                  required
                  value={otpCode}
                  onChange={(event) => setOtpCode(event.target.value.replace(/\D/g, '').slice(0, 6))}
                  placeholder="123456"
                  className="w-full h-10 rounded-xl border border-purple-200/70 bg-white/80 pl-9 pr-3 text-sm font-mono tracking-[0.35em] text-slate-800 outline-none focus:border-[#7C3AED] focus:ring-3 focus:ring-purple-500/10"
                />
              </div>
            </label>

            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={() => {
                  setOtpStep('request')
                  setOtpCode('')
                  setOtpHint('')
                  setError('')
                }}
                className="auth-secondary-button rounded-xl border border-purple-200/70 bg-white/80 hover:bg-slate-50 text-slate-600 font-semibold text-xs px-4 h-[42px]"
              >
                Back
              </button>
              <button
                type="submit"
                disabled={submitting || otpCode.length !== 6}
                className="primary-button flex-1"
              >
                {submitting ? (
                  <>
                    <LoaderCircle className="spin" size={16} />
                    Verifying…
                  </>
                ) : (
                  <>
                    Verify & sign in
                    <Check size={15} />
                  </>
                )}
              </button>
            </div>
          </form>
        )}
            <div className="auth-account-actions">
              <button type="button" onClick={() => switchMode(mode === 'register' ? 'login' : 'register')}>
                <KeyRound size={14} />
                {mode === 'register' ? 'Already a user? Log in' : 'New here? Create account'}
              </button>
              <button type="button" onClick={() => switchMode(mode === 'otp' ? 'register' : 'otp')}>
                <Mail size={14} />
                {mode === 'otp' ? 'Use email & password' : 'Continue via Email OTP'}
              </button>
            </div>
          </article>
          </div>
        </section>
        </main>
        <footer className="auth-footer">Roleflow · Self-audited ATS resumes &amp; pipeline tracker</footer>
      </div>
    </div>
  )
}
