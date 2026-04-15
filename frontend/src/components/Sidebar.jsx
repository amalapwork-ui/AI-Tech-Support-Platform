import { useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import { useBackNavigation } from '../hooks/useBackNavigation';
import {
  LayoutDashboard, BookOpen, BarChart3,
  LogOut, ChevronRight, Zap, Shield, PlusCircle, ArrowLeft, Menu, X
} from 'lucide-react';

const NAV = {
  customer: [
    { to: '/dashboard', icon: LayoutDashboard, label: 'Dashboard' },
    { to: '/tickets/new', icon: PlusCircle, label: 'New Ticket' },
  ],
  agent: [
    { to: '/dashboard', icon: LayoutDashboard, label: 'Dashboard' },
    { to: '/kb', icon: BookOpen, label: 'Knowledge Base' },
  ],
  admin: [
    { to: '/dashboard', icon: LayoutDashboard, label: 'Dashboard' },
    { to: '/admin', icon: BarChart3, label: 'Analytics' },
    { to: '/kb', icon: BookOpen, label: 'Knowledge Base' },
  ],
};

const ROLE_COLORS = {
  customer: 'text-blue-400 bg-blue-400/10',
  agent: 'text-amber-400 bg-amber-400/10',
  admin: 'text-purple-400 bg-purple-400/10',
};

export default function Sidebar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const goBack = useBackNavigation('/dashboard');
  const links = NAV[user?.role] || [];
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLogout = () => { logout(); navigate('/'); };
  const closeMobile = () => setMobileOpen(false);

  const sidebarContent = (
    <aside className="w-64 h-full flex-shrink-0 bg-[#0A0A0C] border-r border-[#27272A] flex flex-col overflow-y-auto">

      {/* ── Back arrow ─────────────────────────────────────────── */}
      <div className="px-3 pt-3 pb-1">
        <button
          onClick={() => { goBack(); closeMobile(); }}
          className="flex items-center gap-2 w-full px-3 py-2 rounded-lg text-zinc-500 hover:text-white hover:bg-[#121214] transition-colors duration-150 group"
        >
          <ArrowLeft
            size={15}
            strokeWidth={2}
            className="group-hover:-translate-x-0.5 transition-transform duration-150"
          />
          <span className="text-xs font-medium" style={{ fontFamily: 'Outfit, sans-serif' }}>Back</span>
        </button>
      </div>

      {/* ── Brand / logo ────────────────────────────────────────── */}
      <div className="px-6 py-4 border-b border-[#27272A]">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center">
            <Zap size={16} className="text-white" strokeWidth={2.5} />
          </div>
          <div>
            <div className="font-semibold text-white text-sm" style={{ fontFamily: 'Outfit, sans-serif' }}>
              SupportAI
            </div>
            <div className="text-[10px] text-zinc-500 uppercase tracking-widest">AI Powered</div>
          </div>
        </div>
      </div>

      <nav className="flex-1 p-4 space-y-1">
        {links.map(({ to, icon: Icon, label }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/dashboard'}
            onClick={closeMobile}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2.5 rounded-md text-sm font-medium transition-colors duration-150
               ${isActive
                ? 'bg-[#1A1A1D] text-white border border-[#3F3F46]'
                : 'text-zinc-400 hover:text-white hover:bg-[#121214]'}`
            }
          >
            {({ isActive }) => (
              <>
                <Icon size={16} strokeWidth={isActive ? 2 : 1.5} className={isActive ? 'text-blue-500' : ''} />
                <span>{label}</span>
                {isActive && <ChevronRight size={12} className="ml-auto text-zinc-600" />}
              </>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="p-4 border-t border-[#27272A]">
        <div className="flex items-center gap-3 mb-3 px-1">
          <div className="w-8 h-8 rounded-full bg-[#1A1A1D] border border-[#27272A] flex items-center justify-center text-xs font-medium text-white">
            {user?.name?.[0]?.toUpperCase() || 'U'}
          </div>
          <div className="flex-1 min-w-0">
            <div className="text-xs font-medium text-white truncate">{user?.name || 'User'}</div>
            <div className="text-[10px] text-zinc-500 truncate">{user?.email}</div>
          </div>
        </div>
        <div className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-medium uppercase tracking-wider mb-3 ${ROLE_COLORS[user?.role] || 'text-zinc-400 bg-zinc-400/10'}`}>
          <Shield size={10} />
          {user?.role}
        </div>
        <button
          onClick={handleLogout}
          className="flex items-center gap-2 w-full px-3 py-2 rounded-md text-sm text-zinc-400 hover:text-red-400 hover:bg-red-400/5 transition-colors duration-150"
        >
          <LogOut size={14} />
          Sign Out
        </button>
      </div>
    </aside>
  );

  return (
    <>
      {/* ── Desktop sidebar (always visible on md+) ─────────────── */}
      <div className="hidden md:flex h-full">
        {sidebarContent}
      </div>

      {/* ── Mobile hamburger button ──────────────────────────────── */}
      <button
        onClick={() => setMobileOpen(true)}
        aria-label="Open menu"
        className="md:hidden fixed top-4 left-4 z-40 p-2 rounded-lg bg-[#0A0A0C] border border-[#27272A] text-zinc-400 hover:text-white transition-colors"
      >
        <Menu size={18} />
      </button>

      {/* ── Mobile overlay + drawer ──────────────────────────────── */}
      {mobileOpen && (
        <>
          {/* Backdrop */}
          <div
            className="md:hidden fixed inset-0 z-40 bg-black/60 backdrop-blur-sm"
            onClick={closeMobile}
          />
          {/* Drawer */}
          <div className="md:hidden fixed inset-y-0 left-0 z-50 flex h-full">
            {sidebarContent}
            <button
              onClick={closeMobile}
              aria-label="Close menu"
              className="absolute top-3 right-3 p-1.5 rounded-md text-zinc-500 hover:text-white hover:bg-[#1A1A1D] transition-colors"
            >
              <X size={16} />
            </button>
          </div>
        </>
      )}
    </>
  );
}
