import { useEffect, useMemo, useRef, useState } from 'react'
import { Activity, Aperture, BarChart3, BookOpenCheck, Cpu, Database, FlaskConical, Gauge, Microscope, Search, Settings2, X } from 'lucide-react'
import type { ReactNode } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import { BrandMark } from './BrandMark'

const navigation = [
  { to: '/', label: 'Overview', icon: Activity },
  { to: '/dataset', label: 'Dataset explorer', icon: Database },
  { to: '/laboratory', label: 'Image laboratory', icon: Microscope },
  { to: '/identification', label: 'AI identification', icon: Aperture },
  { to: '/benchmark', label: 'Model benchmark', icon: BarChart3 },
  { to: '/explainability', label: 'Explainability', icon: BookOpenCheck },
  { to: '/green-ai', label: 'Green AI', icon: Gauge },
  { to: '/experiments', label: 'Experiments', icon: FlaskConical },
]
const quickNavigation = [...navigation, { to: '/settings', label: 'Settings', icon: Settings2 }]

export function Shell({ backend, children }: { backend: 'online' | 'offline' | 'checking'; children: ReactNode }) {
  const [quickNavOpen, setQuickNavOpen] = useState(false)
  const [query, setQuery] = useState('')
  const location = useLocation()
  const navigate = useNavigate()
  const quickNavTrigger = useRef<HTMLButtonElement>(null)
  const activePage = navigation.find(item => item.to === location.pathname)?.label ?? 'Settings'
  const filteredNavigation = useMemo(
    () => quickNavigation.filter(item => item.label.toLowerCase().includes(query.trim().toLowerCase())),
    [query],
  )

  useEffect(() => {
    function handleShortcut(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setQuickNavOpen(true)
      } else if (event.key === 'Escape' && quickNavOpen) {
        closeQuickNav()
      }
    }
    window.addEventListener('keydown', handleShortcut)
    return () => window.removeEventListener('keydown', handleShortcut)
  }, [quickNavOpen])

  function openPage(path: string) {
    navigate(path)
    setQuickNavOpen(false)
    setQuery('')
    quickNavTrigger.current?.focus()
  }

  function closeQuickNav() {
    setQuickNavOpen(false)
    quickNavTrigger.current?.focus()
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><BrandMark className="brand-mark-svg" /></div>
          <div><strong>NACRE<span>AI</span></strong><small>SCIENTIFIC INTELLIGENCE</small></div>
        </div>
        <div className="nav-caption">WORKSPACE</div>
        <nav aria-label="Main navigation">
          {navigation.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === '/'} title={label} className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}>
              <Icon size={17} strokeWidth={1.7} /><span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="local-note"><Cpu size={15} /><span>LOCAL ANALYSIS<br /><b>CPU-first · no cloud upload</b></span></div>
          <NavLink to="/settings" title="Settings" className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}><Settings2 size={17} /><span>Settings</span></NavLink>
          <div className="version">NACREAI <span>v0.1.0 · PREVIEW</span></div>
        </div>
      </aside>
      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumb"><span>WORKSPACE</span><i>/</i><b>{activePage.toUpperCase()}</b></div>
          <div className="topbar-actions">
            <button ref={quickNavTrigger} className="quick-nav-trigger" onClick={() => setQuickNavOpen(true)} aria-label="Quick navigation (Control K)" aria-keyshortcuts="Control+K Meta+K"><Search size={14} /><span>Go to…</span><kbd>Ctrl K</kbd></button>
            <div className="system-state" title={backend === 'online' ? 'Local API responded successfully' : backend === 'offline' ? 'Cannot reach the local API' : 'Checking local API'}><span className={`status-dot ${backend}`} />{backend === 'online' ? 'ENGINE ONLINE' : backend === 'offline' ? 'ENGINE OFFLINE' : 'CONNECTING'}</div>
          </div>
        </header>
        <div className="page-content">{children}</div>
      </main>
      {quickNavOpen && <div className="quick-nav-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) closeQuickNav() }}>
        <section className="quick-nav-dialog" role="dialog" aria-modal="true" aria-label="Quick navigation">
          <div className="quick-nav-search"><Search size={17} /><input autoFocus value={query} onChange={event => setQuery(event.target.value)} onKeyDown={event => { if (event.key === 'Enter' && filteredNavigation[0]) openPage(filteredNavigation[0].to) }} placeholder="Search pages…" aria-label="Search pages" /><button onClick={closeQuickNav} aria-label="Close quick navigation"><X size={17} /></button></div>
          <div className="quick-nav-list" role="listbox" aria-label="Pages">
            {filteredNavigation.length ? filteredNavigation.map(({ to, label, icon: Icon }) => <button key={to} role="option" aria-selected={location.pathname === to} onClick={() => openPage(to)}><Icon size={16} /><span>{label}</span><kbd>Enter</kbd></button>) : <p>No matching pages</p>}
          </div>
          <div className="quick-nav-hint">Navigate workspace <span>ESC to close</span></div>
        </section>
      </div>}
    </div>
  )
}

