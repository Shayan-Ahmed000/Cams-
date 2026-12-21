import { Link, NavLink } from 'react-router-dom'
import { useAuth } from '../../context/AuthContext'
import Button from '../ui/Button'
import NotificationBell from '../NotificationBell'
import { Menu, X, LogOut } from 'lucide-react'
import { useState } from 'react'

export default function Navbar() {
  const { user, logout } = useAuth()
  const [open, setOpen] = useState(false)

  const links = [
    { to: '/', label: 'Home' },
    { to: '/programs', label: 'Programs' },
    { to: '/coaches', label: 'Coaches' },
    { to: '/grounds', label: 'Grounds' },
    { to: '/trials', label: 'Trials' },
    { to: '/contact', label: 'Contact' },
  ]

  return (
    <header className="sticky top-0 z-50 border-b border-white/5 bg-slate-950/80 backdrop-blur-lg">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3">
        <Link to="/" className="flex items-center gap-2">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-emerald-400 to-emerald-600 font-bold text-white">
            SC
          </div>
          <div>
            <p className="text-sm font-bold text-white">Cricket Academy Management System</p>
            <p className="text-[10px] text-slate-400">Academy · Karachi</p>
          </div>
        </Link>

        <nav className="hidden items-center gap-6 md:flex">
          {links.map((l) => (
            <NavLink
              key={l.to}
              to={l.to}
              className={({ isActive }) =>
                `text-sm font-medium transition ${isActive ? 'text-emerald-400' : 'text-slate-300 hover:text-white'}`
              }
            >
              {l.label}
            </NavLink>
          ))}
        </nav>

        {/* ONE bell for all screen sizes: it is mounted once (and polls once) - only the buttons around it are responsive */}
        <div className="flex items-center gap-2 md:gap-3">
          {user && <NotificationBell />}
          <div className="hidden items-center gap-3 md:flex">
          {user ? (
            <>
              <Link to="/dashboard" className="text-sm text-emerald-400 hover:underline">
                Dashboard
              </Link>
              <Button variant="ghost" onClick={logout} className="!px-2">
                <LogOut className="h-4 w-4" />
              </Button>
            </>
          ) : (
            <>
              <Link to="/login">
                <Button variant="outline">Login</Button>
              </Link>
              <Link to="/register">
                <Button>Sign Up</Button>
              </Link>
              <Link to="/trials">
                <Button>Apply Trial</Button>
              </Link>
            </>
          )}
          </div>
          <button className="text-slate-300 md:hidden" onClick={() => setOpen(!open)} aria-label="Menu">
            {open ? <X /> : <Menu />}
          </button>
        </div>
      </div>

      {open && (
        <div className="border-t border-white/5 px-4 py-3 md:hidden">
          {links.map((l) => (
            <Link key={l.to} to={l.to} onClick={() => setOpen(false)} className="block py-2 text-sm text-slate-300">
              {l.label}
            </Link>
          ))}
          {user ? (
            <Link to="/dashboard" onClick={() => setOpen(false)} className="block py-2 text-sm text-emerald-400">
              Dashboard
            </Link>
          ) : (
            <>
            <Link to="/login" onClick={() => setOpen(false)} className="block py-2 text-sm text-emerald-400">
              Login
            </Link>
            <Link to="/register" onClick={() => setOpen(false)} className="block py-2 text-sm text-emerald-400">
              Sign Up
            </Link>
            </>
          )}
        </div>
      )}
    </header>
  )
}


