import { useState, useEffect } from 'react';
import { Leaf, Eye, EyeOff, AlertCircle } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useI18n } from '../context/I18nContext';
import { useNavigate } from 'react-router-dom';
import { clearToken } from '../services/api';

import as from '../assets/bg_10.jpg';
import logo from '../assets/round_2.png';
import bgMap from '../assets/land3.jpg';

const USER_KEY = 'agrismart_user';

export default function Login() {
  const navigate   = useNavigate();
  const { user, isLoggingIn, login } = useAuth();
  const { language, setLanguage, t } = useI18n();

  const [identifier, setIdentifier] = useState('');
  const [password,   setPassword]   = useState('');
  const [showPwd,    setShowPwd]     = useState(false);
  const [error,      setError]       = useState('');
  const [loading,    setLoading]     = useState(false);
  const [loginReady, setLoginReady]  = useState(false);

  // Clear any stale session data when login page loads
  useEffect(() => {
    clearToken();
    localStorage.removeItem(USER_KEY);
  }, []);

  // Wait for login to complete and token to be set before navigating
  useEffect(() => {
    let timeout;
    if (user && loginReady && !isLoggingIn) {
      // Extra delay to ensure all state is propagated
      timeout = setTimeout(() => {
        navigate('/dashboard');
      }, 300);
    }
    return () => clearTimeout(timeout);
  }, [user, loginReady, isLoggingIn, navigate]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    setLoginReady(false);
    const result = await login(identifier.trim(), password);
    setLoading(false);
    if (!result?.success) {
      setError(t('login.invalidCredentials'));
      setLoginReady(false);
    } else {
      // Mark login as ready - navigation will happen after delay
      setLoginReady(true);
    }
  };

  return (
    <div className="min-h-screen relative overflow-hidden page-enter">
      <div
        className="absolute inset-0"
        style={{
          backgroundImage: `radial-gradient(1200px 700px at 20% 10%, rgba(16,185,129,0.26), transparent 60%),
                            radial-gradient(900px 600px at 70% 30%, rgba(34,197,94,0.18), transparent 55%),
                            radial-gradient(900px 700px at 40% 90%, rgba(59,130,246,0.10), transparent 60%),
                            linear-gradient(to bottom, rgba(255,255,255,0.70), rgba(255,255,255,0.40)),
                            url(${bgMap})`,
          backgroundSize: 'cover',
          backgroundPosition: 'center',
        }}
      />

      <div className="relative min-h-screen flex items-center justify-center p-4 sm:p-6">
        <div className="w-full max-w-5xl">
          <div className="grid grid-cols-1 md:grid-cols-2 rounded-[28px] overflow-hidden border border-white/40 bg-white/30 backdrop-blur-xl shadow-[0_24px_70px_rgba(2,6,23,0.18)] hover-lift">
            <div className="relative hidden md:block">
              <img src={as} alt={t('login.imageAlt')} className="absolute inset-0 h-full w-full object-cover" />
              <div className="absolute inset-0 bg-gradient-to-tr from-emerald-900/50 via-emerald-700/15 to-transparent" />

              <div className="relative p-8 h-full flex flex-col justify-between">
                <div className="inline-flex items-center gap-2 rounded-full bg-white/25 border border-white/30 px-3 py-1.5 text-white text-xs font-semibold tracking-wide">
                  <Leaf size={14} />
                  AgriSmart
                </div>

                <div>
                  <h2 className="text-white text-3xl font-semibold tracking-tight leading-tight">
                    {t('login.heroTitleA')}
                    <br />
                    {t('login.heroTitleB')}
                  </h2>
                  <p className="text-white/80 text-sm mt-3 max-w-sm">
                    {t('login.heroSubtitle')}
                  </p>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div className="rounded-2xl bg-white/20 border border-white/25 p-4">
                    <div className="text-[11px] text-white/75 font-medium">{t('login.state')}</div>
                    <div className="text-white font-semibold mt-1">{t('login.online')}</div>
                  </div>
                  <div className="rounded-2xl bg-white/20 border border-white/25 p-4">
                    <div className="text-[11px] text-white/75 font-medium">{t('login.security')}</div>
                    <div className="text-white font-semibold mt-1">{t('login.protectedAccess')}</div>
                  </div>
                </div>
              </div>
            </div>

            <div className="relative p-7 sm:p-10 bg-white/55">
              {/* Logo */}
              <div className="flex items-center gap-3 mb-8">
                <div
                  style={{ backgroundImage: `url(${logo})`, backgroundSize: 'cover', backgroundPosition: 'center' }}
                  className="inline-flex items-center justify-center w-12 h-12 rounded-2xl bg-white/70 border border-white/60 shadow-sm"
                />
                <div>
                  <h1 className="text-xl font-bold text-slate-900 tracking-tight">AgriSmart</h1>
                  <p className="text-slate-600 text-sm">{t('login.tagline')}</p>
                </div>
                <select
                  value={language}
                  onChange={e => setLanguage(e.target.value)}
                  className="ml-auto text-xs rounded-xl border border-white/70 bg-white/70 px-2 py-1 text-slate-700 outline-none"
                >
                  <option value="fr">FR</option>
                  <option value="en">EN</option>
                </select>
              </div>

              {/* Card */}
              <div className="rounded-2xl bg-white/70 border border-white/70 p-6 sm:p-7 shadow-[0_14px_40px_rgba(2,6,23,0.08)]">
                <h2 className="text-lg font-semibold text-slate-900 mb-1">{t('login.title')}</h2>
                <p className="text-sm text-slate-600 mb-6">{t('login.subtitle')}</p>

                {error && (
                  <div className="flex items-center gap-2 bg-red-50 border border-red-200 text-red-700 text-sm rounded-xl px-4 py-3 mb-5">
                    <AlertCircle size={15} className="shrink-0" />
                    {error}
                  </div>
                )}

                <form className="space-y-5" onSubmit={handleSubmit}>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
                      {t('login.email')}
                    </label>
                    <div className="relative">
                      <input
                        type="text"
                        required
                        autoComplete="username"
                        placeholder="admin_jean"
                        value={identifier}
                        onChange={e => setIdentifier(e.target.value)}
                        className="w-full px-4 py-3 bg-white/80 border border-slate-200 rounded-xl focus:ring-4 focus:ring-emerald-500/15 focus:border-emerald-500 outline-none transition-all text-sm text-slate-900 placeholder:text-slate-400"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-slate-700 uppercase tracking-wider mb-1.5">
                      {t('login.password')}
                    </label>
                    <div className="relative">
                      <input
                        type={showPwd ? 'text' : 'password'}
                        required
                        autoComplete="current-password"
                        placeholder="••••••••"
                        value={password}
                        onChange={e => setPassword(e.target.value)}
                        className="w-full px-4 py-3 pr-10 bg-white/80 border border-slate-200 rounded-xl focus:ring-4 focus:ring-emerald-500/15 focus:border-emerald-500 outline-none transition-all text-sm text-slate-900 placeholder:text-slate-400"
                      />
                      <button
                        type="button"
                        onClick={() => setShowPwd(v => !v)}
                        className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700 transition-colors"
                      >
                        {showPwd ? <EyeOff size={15} /> : <Eye size={15} />}
                      </button>
                    </div>
                  </div>

                  <button
                    type="submit"
                    disabled={loading}
                    className="w-full py-3 bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60 disabled:cursor-not-allowed text-white rounded-xl font-semibold text-sm shadow-[0_14px_30px_rgba(16,185,129,0.28)] active:scale-[0.98] transition-all"
                  >
                    {loading ? t('login.submitting') : t('login.submit')}
                  </button>
                </form>
              </div>

              <p className="text-center text-xs text-slate-600 mt-6">
                AgriSmart v1.0 — ESIEA 2026
              </p>
            </div>
          </div>

          <div className="hidden sm:block text-center mt-5 text-xs text-slate-700/80">
            <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-white/40 border border-white/50 backdrop-blur">
              <span className="h-2 w-2 rounded-full bg-emerald-500" />
              {t('login.footer')}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
