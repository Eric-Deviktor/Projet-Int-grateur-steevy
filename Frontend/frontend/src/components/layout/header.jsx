import { useState } from 'react';
import { Bell, Menu, X, LayoutDashboard, Activity, Settings2, Bell as BellIcon, Users, Terminal, Clock, Globe, Leaf, Sun } from 'lucide-react';
import { useApp  } from '../../context/AppContext';
import { useAuth } from '../../context/AuthContext';
import { useI18n } from '../../context/I18nContext';
import { useNavigate } from 'react-router-dom';

import card_2 from '../../assets/card-1.jpg';

const NAV_LINKS = [
  { icon: LayoutDashboard, labelKey: 'nav.dashboard',  page: 'dashboard',  adminOnly: false },
  { icon: Activity,        labelKey: 'nav.monitoring', page: 'monitoring', adminOnly: false },
  { icon: Settings2,       labelKey: 'nav.control',    page: 'control',    adminOnly: false },
  { icon: BellIcon,        labelKey: 'nav.alerts',     page: 'alerts',     adminOnly: false },
  { icon: Clock,           labelKey: 'nav.history',    page: 'history',    adminOnly: false },
  { icon: Users,           labelKey: 'nav.users',      page: 'admin',      adminOnly: true  },
  { icon: Terminal,        labelKey: 'nav.logs',       page: 'logs',       adminOnly: true  },
];

export default function Header() {
  const [mobileOpen,     setMobileOpen]     = useState(false);
  const [notifOpen,      setNotifOpen]      = useState(false);
  const { currentPage, setCurrentPage, isLive, zone, setZone } = useApp();
  const { user } = useAuth();
  const { t, locale, language, setLanguage } = useI18n();
  const navigate = useNavigate();

  const toggleLanguage = () => {
    const newLang = language === 'fr' ? 'en' : 'fr';
    setLanguage(newLang);
  };

  const go = (page) => {
    setCurrentPage(page);
    navigate(`/${page}`);
    setMobileOpen(false);
  };

  const initials = user?.username
    ? user.username.split('_').map(w => w[0].toUpperCase()).join('').slice(0, 2)
    : t('header.userFallback')[0];

  const displayName = user?.username || t('header.userFallback');

  const currentDate = new Date().toLocaleDateString(locale, {
    day: '2-digit', month: 'short', year: 'numeric',
  });

  return (
    <header className="sticky top-0 z-20 shrink-0">
      <div
        className={[
          'h-16 flex items-center justify-between px-5 lg:px-8',
          'mx-4 mt-4 rounded-[24px]',
          'premium-glass',
          'shadow-[0_18px_55px_rgba(2,6,23,0.10)]',
        ].join(' ')}
      >

      {/* Left — user info */}
      <div className="flex items-center gap-3">
        <div className="h-10 w-10 rounded-2xl bg-gradient-to-br from-emerald-400 to-teal-400 ring-1 ring-white/60 shadow-md shadow-emerald-900/8 flex items-center justify-center text-white text-xs font-black shrink-0">
          {initials}
        </div>
        <div className="">
          <div>
            <p className="text-xs font-semibold text-slate-900 leading-none">{displayName}</p>
            <p className="text-[11px] text-slate-500 mt-0.5 capitalize">{user?.role || '—'}</p>
          </div>
        </div>
      </div>

      {/* Center — connection status + date */}
      <div className="hidden md:flex items-center gap-3 text-xs text-slate-700">
        <div className="flex items-center gap-1.5">
          {isLive ? (
            <>
              <span className="relative flex h-2 w-2">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-300 opacity-60" />
                <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-400" />
              </span>
              <span className="text-emerald-600 font-medium">{t('header.liveConnected')}</span>
            </>
          ) : (
            <>
              <span className="h-2 w-2 rounded-full bg-red-500" />
              <span className="text-red-700 font-semibold">{t('header.disconnected')}</span>
            </>
          )}
        </div>
        <span className="text-slate-300">|</span>
        <span>{currentDate}</span>
      </div>

      {/* Center — connection status + date  for mobile*/}
      <div className="flex md:hidden items-center gap-3 text-xs text-slate-500">
        <div className="flex items-center gap-1.5">
          {isLive ? (
            <>
              <span className="relative flex h-2 w-2">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-300 opacity-60" />
                <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-300" />
              </span>
              <span className="text-emerald-400 font-medium">{t('header.live')}</span>
            </>
          ) : (
            <>
              <span className="h-2 w-2 rounded-full bg-red-500" />
              <span className="text-red-500 font-medium">{t('header.disconnected')}</span>
            </>
          )}
        </div>
      </div>

      {/* Right — language toggle + mobile menu */}
      <div className="flex items-center gap-2">

        {/* Zone toggle: Serre / Extérieur */}
        <div className="hidden sm:flex items-center bg-white/40 backdrop-blur-sm border border-white/60 rounded-xl p-0.5">
          <button
            type="button"
            onClick={() => setZone('serre')}
            title={t('header.zoneSerre') || 'Serre'}
            className={[
              'flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold transition-all',
              zone === 'serre'
                ? 'bg-emerald-600 text-white shadow-sm'
                : 'text-slate-600 hover:text-slate-900',
            ].join(' ')}
          >
            <Leaf size={13} />
            <span>{t('header.zoneSerre') || 'Serre'}</span>
          </button>
          <button
            type="button"
            onClick={() => setZone('exterieur')}
            title={t('header.zoneExterieur') || 'Extérieur'}
            className={[
              'flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold transition-all',
              zone === 'exterieur'
                ? 'bg-amber-500 text-white shadow-sm'
                : 'text-slate-600 hover:text-slate-900',
            ].join(' ')}
          >
            <Sun size={13} />
            <span>{t('header.zoneExterieur') || 'Extérieur'}</span>
          </button>
        </div>

        {/* Language toggle */}
        <div className="relative">
          <button
            type="button"
            onClick={toggleLanguage}
            className="flex items-center gap-1.5 px-3 py-2 rounded-xl text-slate-700 hover:bg-white/60 hover:text-slate-900 transition-colors cursor-pointer bg-white/40 backdrop-blur-sm border border-white/60"
            title={language === 'fr' ? 'Switch to English' : 'Passer en Français'}
          >
            <Globe size={16} />
            <span className="text-xs font-semibold uppercase">{language === 'fr' ? 'FR' : 'EN'}</span>
          </button>
        </div>

        {/* Mobile menu toggle */}
        <button
          type="button"
          onClick={() => setMobileOpen(v => !v)}
          className="md:hidden p-2 rounded-xl text-slate-700 hover:bg-white/60 hover:text-slate-900 transition-colors cursor-pointer"
        >
          {mobileOpen ? <X size={18} /> : <Menu size={18} />}
        </button>
      </div>

      {/* Mobile nav drawer */}
      {mobileOpen && (
        <div className="absolute top-[84px] left-4 right-4 premium-glass shadow-lg z-30 px-4 py-3 flex flex-col gap-1 rounded-[22px]">
          {NAV_LINKS.map(link => {
            if (link.adminOnly && user?.role !== 'admin') return null;
            return (
              <button
                key={link.page}
                type="button"
                onClick={() => go(link.page)}
                className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-colors ${
                  currentPage === link.page
                    ? 'bg-emerald-50 text-emerald-700 font-semibold'
                    : 'text-slate-500 hover:bg-slate-100'
                }`}
              >
                <link.icon size={16} />
                {t(link.labelKey)}
              </button>
            );
          })}
        </div>
      )}
      </div>
    </header>
  );
}
