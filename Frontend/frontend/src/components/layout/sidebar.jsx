import { LayoutDashboard, Activity, Settings2, Bell, Users, Terminal, LogOut, Leaf, Clock } from 'lucide-react';
import { useApp  } from '../../context/AppContext';
import { useAuth } from '../../context/AuthContext';
import { useI18n } from '../../context/I18nContext';
import { useNavigate, useLocation } from 'react-router-dom';
import { useEffect, useState } from 'react';

import logo from '../../assets/round_2.png';

const NAV_MAIN = [
  { icon: LayoutDashboard, labelKey: 'nav.dashboard',  page: 'dashboard'  },
  { icon: Activity,        labelKey: 'nav.monitoring', page: 'monitoring' },
  { icon: Settings2,       labelKey: 'nav.control',    page: 'control'    },
  { icon: Bell,            labelKey: 'nav.alerts',     page: 'alerts'     },
  { icon: Clock,           labelKey: 'nav.history',    page: 'history'    },
];

const NAV_ADMIN = [
  { icon: Users,    labelKey: 'nav.users', page: 'admin' },
  { icon: Terminal, labelKey: 'nav.logs',  page: 'logs'  },
];

const SidebarItem = ({ icon: Icon, label, active, onClick }) => (
  <button
    type="button"
    onClick={onClick}
    title={label}
    className={[
      'w-full flex items-center gap-3 px-3 py-2.5 rounded-2xl transition-all mb-1 text-left cursor-pointer',
      'focus:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400/50',
      active
        ? 'bg-gradient-to-r from-emerald-500/85 via-teal-400/80 to-emerald-400/70 text-white font-semibold shadow-md shadow-emerald-900/10 ring-1 ring-white/40'
        : 'text-slate-600 hover:bg-white/60 hover:text-slate-900 hover:translate-x-0.5 hover:shadow-sm',
    ].join(' ')}
  >
    <span className={[
      'h-9 w-9 rounded-2xl flex items-center justify-center shrink-0',
      active ? 'bg-white/20 text-white ring-1 ring-white/25' : 'bg-slate-100/80 text-slate-700 ring-1 ring-black/5',
    ].join(' ')}>
      <Icon size={18} />
    </span>
    <span className="text-sm hidden lg:inline xl:inline">{label}</span>
  </button>
);

export default function Sidebar() {
  const navigate = useNavigate();
  const location = useLocation();
  const { currentPage, setCurrentPage } = useApp();
  const { user, logout } = useAuth();
  const { t } = useI18n();

  // Sync currentPage with URL on mount and route change
  useEffect(() => {
    const path = location.pathname.replace(/^\//, '') || 'dashboard';
    setCurrentPage(path);
  }, [location.pathname, setCurrentPage]);

  const go = (page) => {
    setCurrentPage(page);
    navigate(`/${page}`);
  };

  return (
    <aside 
      className={[
        'w-[88px] xl:w-64 lg:w-20',
        'sticky top-0 h-screen hidden md:flex flex-col p-3 lg:p-4 shrink-0',
        'bg-transparent',
      ].join(' ')}
    >

      <div className={[
        'h-[calc(100vh-1.5rem)] lg:h-[calc(100vh-2rem)]',
        'rounded-[24px] lg:rounded-[28px] p-3 lg:p-4 flex flex-col',
        'premium-glass',
        'shadow-[0_24px_70px_rgba(2,6,23,0.13)]',
      ].join(' ')}>

      {/* Brand */}
      <div className="flex items-center gap-3 px-1 mb-7">
        <div 
          style ={{ backgroundImage: `url(${logo})`, backgroundSize: 'cover', backgroundPosition: 'center' }}
          className="h-12 w-12 rounded-2xl shrink-0 ring-2 ring-white/70 bg-white shadow-lg shadow-emerald-900/10">
          
        </div>
        <div className="hidden xl:block">
          <span className="font-black text-slate-950 tracking-tight">AgriSmart</span>
          <p className="text-[11px] text-slate-500 leading-none mt-1">{t('app.fieldUi')}</p>
        </div>
      </div>

      {/* Main nav */}
      <nav className="flex-1 overflow-y-auto">
        <p className="text-[10px] font-bold text-slate-500 uppercase tracking-widest px-3 mb-2 hidden xl:block">
          {t('nav.navigation')}
        </p>
        {NAV_MAIN.map(item => (
          <SidebarItem
            key={item.page}
            icon={item.icon}
            label={t(item.labelKey)}
            active={currentPage === item.page}
            onClick={() => go(item.page)}
          />
        ))}

        {user?.role === 'admin' && (
          <div className="mt-6">
            <p className="text-[10px] font-bold text-slate-500 uppercase tracking-widest px-3 mb-2 hidden xl:block">
              {t('nav.administration')}
            </p>
            {NAV_ADMIN.map(item => (
              <SidebarItem
                key={item.page}
                icon={item.icon}
                label={t(item.labelKey)}
                active={currentPage === item.page}
                onClick={() => go(item.page)}
              />
            ))}
          </div>
        )}
      </nav>

      {/* User + Logout */}
      <div className="border-t border-white/60 pt-4 mt-4">
        {/* <div className="flex items-center gap-2.5 px-3 mb-3">
          <div className="h-8 w-8 rounded-full bg-emerald-100 flex items-center justify-center text-emerald-700 text-xs font-bold shrink-0">
            {user?.username
              ? user.username.split('_').map(w => w[0].toUpperCase()).join('').slice(0, 2)
              : 'U'}
          </div>
          <div className="min-w-0">
            <p className="text-xs font-semibold text-slate-700 truncate">
              {user?.username || 'Utilisateur'}
            </p>
            <p className="text-[10px] text-slate-400 capitalize">{user?.role || '—'}</p>
          </div>
        </div> */}
        <button
          type="button"
          onClick={logout}
          title={t('nav.logout')}
          className="w-full flex items-center gap-3 px-3 py-2 text-slate-600 hover:text-red-700 hover:bg-red-50/70 rounded-2xl transition-colors text-sm cursor-pointer"
        >
          <span className="h-9 w-9 rounded-2xl bg-slate-100 flex items-center justify-center">
            <LogOut size={18} />
          </span>
          <span className="hidden xl:inline">{t('nav.logout')}</span>
        </button>
      </div>

      </div>
    </aside>
  );
}
