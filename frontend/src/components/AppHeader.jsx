import { useEffect, useRef, useState } from 'react'
import {
  BriefcaseBusiness,
  ChevronDown,
  CircleUserRound,
  LogOut,
  Moon,
  Settings,
  Sun,
} from 'lucide-react'
import logoDark from '../assets/logo-light-opposite.png'
import logoLight from '../assets/logo-light.png'

function getInitials(user) {
  const source = (user?.full_name || user?.email || 'U').trim()
  const parts = source.split(/\s+/).filter(Boolean)
  return parts.length >= 2
    ? `${parts[0][0]}${parts[1][0]}`.toUpperCase()
    : source.slice(0, 2).toUpperCase()
}

export default function AppHeader({
  user,
  theme,
  applicationsCount = 0,
  onThemeToggle,
  onNavigate,
  onSignOut,
}) {
  const [menuOpen, setMenuOpen] = useState(false)
  const menuRef = useRef(null)

  useEffect(() => {
    if (!menuOpen) return undefined

    function closeOnOutsideClick(event) {
      if (!menuRef.current?.contains(event.target)) setMenuOpen(false)
    }

    function closeOnEscape(event) {
      if (event.key === 'Escape') setMenuOpen(false)
    }

    document.addEventListener('pointerdown', closeOnOutsideClick)
    document.addEventListener('keydown', closeOnEscape)
    return () => {
      document.removeEventListener('pointerdown', closeOnOutsideClick)
      document.removeEventListener('keydown', closeOnEscape)
    }
  }, [menuOpen])

  function navigate(view) {
    setMenuOpen(false)
    onNavigate(view)
  }

  return (
    <header className="app-header">
      <div className="app-header-inner">
        <button
          className="app-brand"
          type="button"
          onClick={() => navigate('autopilot')}
          aria-label="RoleFlow home"
        >
          <img src={theme === 'dark' ? logoDark : logoLight} alt="" />
          <span>roleflow</span>
        </button>

        <div className="app-header-actions">
          <button
            className="theme-toggle"
            type="button"
            onClick={onThemeToggle}
            aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
            title={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
          >
            {theme === 'light' ? <Moon size={16} /> : <Sun size={16} />}
          </button>

          <div className="account-menu-wrap" ref={menuRef}>
            <button
              type="button"
              className="account-pill"
              onClick={() => setMenuOpen((open) => !open)}
              aria-expanded={menuOpen}
              aria-haspopup="menu"
            >
              <span className="account-avatar">{getInitials(user)}</span>
              <span className="account-name">{user.full_name || user.email}</span>
              <ChevronDown className={menuOpen ? 'chevron-open' : ''} size={14} />
            </button>

            {menuOpen && (
              <div className="account-menu" role="menu">
                <div className="account-menu-profile">
                  <strong>{user.full_name || user.email}</strong>
                  {user.full_name && <span>{user.email}</span>}
                </div>
                <button type="button" role="menuitem" onClick={() => navigate('profile')}>
                  <CircleUserRound size={15} />
                  <span>Edit Master Profile &amp; Projects</span>
                </button>
                <button type="button" role="menuitem" onClick={() => navigate('tracker')}>
                  <BriefcaseBusiness size={15} />
                  <span>Application Tracker</span>
                  <span className="account-menu-count">{applicationsCount}</span>
                </button>
                <button type="button" role="menuitem" onClick={() => navigate('settings')}>
                  <Settings size={15} />
                  <span>Account Settings</span>
                </button>
                <span className="account-menu-divider" />
                <button
                  type="button"
                  role="menuitem"
                  className="account-menu-signout"
                  onClick={() => {
                    setMenuOpen(false)
                    onSignOut()
                  }}
                >
                  <LogOut size={15} />
                  <span>Sign Out</span>
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  )
}
