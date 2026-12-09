import { useEffect, useRef, useState } from 'react'
import { ArrowDown, BriefcaseBusiness, CircleUserRound, Moon, Sparkles, Sun } from 'lucide-react'
import logoDark from '../assets/logo-light-opposite.png'
import logoLight from '../assets/logo-light.png'
import AppHeader from './AppHeader'
import ProfileView from './ProfileView'

const FEATURES = [
  {
    number: '01',
    cadence: 'ONCE',
    title: 'Master Profile Setup',
    description: 'Add your skills and shipped projects once, then update anytime from your account menu.',
    icon: CircleUserRound,
  },
  {
    number: '02',
    cadence: 'ALWAYS',
    title: 'Add New Job',
    description: 'The main workspace stays focused on one action: pasting a role title and description.',
    icon: Sparkles,
  },
  {
    number: '03',
    cadence: 'TRACKED',
    title: 'Account Dropdown Tracker',
    description: 'Review every website and role you applied to right from your top-right account menu.',
    icon: BriefcaseBusiness,
  },
]

export default function OnboardingView({
  user,
  profile,
  theme,
  applicationsCount,
  showIntro,
  onIntroSeen,
  onThemeToggle,
  onNavigate,
  onSignOut,
  onProfileSaved,
}) {
  const heroRef = useRef(null)
  const [revealProgress, setRevealProgress] = useState(0)

  useEffect(() => {
    if (showIntro) onIntroSeen()
  }, [showIntro, onIntroSeen])

  useEffect(() => {
    let frame = 0

    function updateReveal() {
      if (frame) window.cancelAnimationFrame(frame)
      frame = window.requestAnimationFrame(() => {
        const top = heroRef.current?.getBoundingClientRect().top ?? 0
        const progress = Math.min(1, Math.max(0, -top / Math.max(window.innerHeight * 0.72, 1)))
        setRevealProgress(progress)
      })
    }

    updateReveal()
    window.addEventListener('scroll', updateReveal, { passive: true })
    window.addEventListener('resize', updateReveal)
    return () => {
      window.cancelAnimationFrame(frame)
      window.removeEventListener('scroll', updateReveal)
      window.removeEventListener('resize', updateReveal)
    }
  }, [])

  function scrollToProfile() {
    document.getElementById('profile-setup')?.scrollIntoView({ behavior: 'smooth' })
  }

  const leftStyle = { transform: `translate3d(${-revealProgress * 110}%, 0, 0)` }
  const rightStyle = { transform: `translate3d(${revealProgress * 110}%, 0, 0)` }

  return (
    <div className="onboarding-view">
      {showIntro && (
        <section
          className="onboarding-hero"
          ref={heroRef}
          aria-label="Welcome to RoleFlow"
          style={{ '--reveal-progress': revealProgress }}
        >
          <div className="hero-decoration" aria-hidden="true">
            <span className="hero-orbit hero-orbit-outer" />
            <span className="hero-orbit hero-orbit-inner" />
            <span className="hero-orbit-line" />
          </div>
          <header className="hero-topbar">
            <div className="hero-brand-lockup">
              <img src={theme === 'dark' ? logoDark : logoLight} alt="" />
              <span>roleflow</span>
            </div>
            <button
              type="button"
              className="hero-theme-toggle"
              onClick={onThemeToggle}
              aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
              title={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
            >
              {theme === 'light' ? <Moon size={14} /> : <Sun size={14} />}
            </button>
          </header>
          <div className="curtain-panel curtain-panel-left" style={leftStyle}>
            <div className="hero-copy">
              <span className="onboarding-kicker">FIRST-TIME WELCOME <i /> SCROLL TO REVEAL</span>
              <h1>A smarter way to<br />land <em>your next role.</em></h1>
              <p>
                Set up your Master Profile once. After that, RoleFlow opens straight into your job
                tailoring workspace—while your profile and application tracker stay tucked neatly in
                your account menu.
              </p>
              <div className="hero-start-row">
                <button type="button" className="hero-start-button" onClick={scrollToProfile}>
                  Set Up Profile &amp; Start <ArrowDown size={13} />
                </button>
                <span>Shown once on your first sign-in</span>
              </div>
            </div>
          </div>
          <div className="curtain-panel curtain-panel-right" style={rightStyle}>
            <div className="hero-feature-grid">
              {FEATURES.map(({ number, cadence, title, description, icon: Icon }) => (
                <article className="hero-feature-card" key={number}>
                  <span className="hero-feature-icon"><Icon size={15} /></span>
                  <div className="hero-feature-content">
                    <span className="hero-feature-meta">{number} <i /> {cadence}</span>
                    <h2>{title}</h2>
                    <p>{description}</p>
                  </div>
                </article>
              ))}
            </div>
          </div>
          <button type="button" className="scroll-to-profile" onClick={scrollToProfile}>
            Scroll down to enter app <ArrowDown size={14} />
          </button>
        </section>
      )}

      <section className="onboarding-profile-zone" id="profile-setup">
        <AppHeader
          user={user}
          theme={theme}
          applicationsCount={applicationsCount}
          onThemeToggle={onThemeToggle}
          onNavigate={onNavigate}
          onSignOut={onSignOut}
        />
        <div className="onboarding-profile-content">
          <ProfileView
            initialProfile={profile}
            setupMode
            onSaved={onProfileSaved}
          />
        </div>
      </section>
    </div>
  )
}
