import { useState, useEffect, useCallback } from 'react';
import { Terminal, CheckCircle2, XCircle } from 'lucide-react';

import { useAuth } from '../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import { useToast } from '../context/ToastContext';
import { useI18n } from '../context/I18nContext';
import * as logsApi from '../services/logs';
import PageScaffold from '../components/layout/PageScaffold';

function formatDate(iso, locale) {
  if (!iso) return '—';
  return new Date(iso).toLocaleString(locale, { dateStyle: 'short', timeStyle: 'medium' });
}

export default function Logs() {
  const navigate = useNavigate();
  const { user }  = useAuth();
  const toast     = useToast();
  const { t, locale } = useI18n();

  const [logs,         setLogs]         = useState([]);
  const [loading,      setLoading]      = useState(true);
  const [sourceFilter, setSourceFilter] = useState('all');
  const [resultFilter, setResultFilter] = useState('all');

  useEffect(() => {
    if (!user)                navigate('/');
    else if (user.role !== 'admin') navigate('/dashboard');
  }, [user]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setLogs(await logsApi.list());
    } catch (err) {
      toast.error(err.message || t('logs.loadError'));
    } finally { setLoading(false); }
  }, [t]);

  useEffect(() => { load(); }, [load]);

  const filtered = logs.filter(log => {
    if (sourceFilter !== 'all' && log.source !== sourceFilter) return false;
    if (resultFilter !== 'all' && log.result !== resultFilter) return false;
    return true;
  });

  return (
    <PageScaffold
      title={t('logs.title')}
      subtitle={t('logs.subtitle')}
      icon={Terminal}
      action={(
        <span className="text-sm text-slate-900 bg-white/65 backdrop-blur-md border border-white/60 ring-1 ring-black/5 px-3 py-2 rounded-2xl shadow-sm font-semibold">
          {filtered.length} {filtered.length !== 1 ? t('logs.entryPlural') : t('logs.entrySingular')}
        </span>
      )}
    >

      {/* Filters */}
      <div className="flex flex-wrap gap-3 bg-white/65 backdrop-blur-md border border-white/60 ring-1 ring-black/5 rounded-[22px] p-4 shadow-sm items-center">
        <span className="text-xs font-bold text-slate-700 uppercase tracking-wider">{t('common.source')}</span>
        {[['all', t('alerts.filters.all')], ['script', 'Script'], ['api', 'API']].map(([val, label]) => (
          <button key={val} type="button" onClick={() => setSourceFilter(val)}
            className={`px-3 py-1 rounded-full text-xs font-semibold transition-colors cursor-pointer ${
              sourceFilter === val
                ? 'bg-emerald-600 text-white'
                : 'bg-white/70 border border-white/60 ring-1 ring-black/5 text-slate-700 hover:bg-white'
            }`}>
            {label}
          </button>
        ))}
        <div className="w-px bg-slate-200/60 self-stretch" />
        <span className="text-xs font-bold text-slate-700 uppercase tracking-wider">{t('logs.result')}</span>
        {[['all', t('alerts.filters.allStatus')], ['success', t('common.success')], ['failure', t('common.failure')]].map(([val, label]) => (
          <button key={val} type="button" onClick={() => setResultFilter(val)}
            className={`px-3 py-1 rounded-full text-xs font-semibold transition-colors ${
              resultFilter === val
                ? 'bg-emerald-600 text-white'
                : 'bg-white/70 border border-white/60 ring-1 ring-black/5 text-slate-700 hover:bg-white'
            }`}>
            {label}
          </button>
        ))}
      </div>

      {/* Log table */}
      <div className="overflow-hidden border border-white/60 ring-1 ring-black/5 rounded-[22px] bg-white/65 backdrop-blur-md shadow-sm">
        <div className="px-6 py-3 flex items-center justify-center gap-2 border-b border-white/60 bg-white/40">
          <Terminal size={14} className="text-slate-700" />
          <span className="text-xs text-slate-700 font-mono">{t('logs.systemJournal')}</span>
        </div>
        {loading ? (
          <div className="flex items-center justify-center h-40">
            <div className="h-6 w-6 border-2 border-emerald-600 border-t-transparent rounded-full animate-spin" />
          </div>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="bg-white/40 border-b border-white/60 text-slate-600 uppercase text-[11px] font-bold tracking-wider">
              <tr>
                <th className="px-6 py-3">{t('logs.command')}</th>
                <th className="px-6 py-3">{t('logs.result')}</th>
                <th className="px-6 py-3">{t('common.source')}</th>
                <th className="px-6 py-3">{t('logs.executedBy')}</th>
                <th className="px-6 py-3">{t('common.timestamp')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/60">
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-6 py-10 text-center text-slate-600 text-sm">{t('logs.noLogs')}</td>
                </tr>
              ) : filtered.map(log => (
                <tr key={log.id} className="hover:bg-white/55">
                  <td className="px-6 py-4">
                    <div className="font-mono text-xs text-slate-900">{log.command}</div>
                    {log.script_name && (
                      <div className="font-mono text-[10px] text-slate-600 mt-0.5">{log.script_name}</div>
                    )}
                  </td>
                  <td className="px-6 py-4">
                    {log.result === 'success' ? (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-bold bg-green-100 text-green-700">
                        <CheckCircle2 size={10} /> SUCCESS
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-bold bg-red-100 text-red-700">
                        <XCircle size={10} /> FAILURE
                      </span>
                    )}
                  </td>
                  <td className="px-6 py-4">
                    <span className={`inline-flex px-2 py-0.5 rounded text-[10px] font-bold ${
                      log.source === 'script' ? 'bg-purple-100 text-purple-700' : 'bg-blue-100 text-blue-700'
                    }`}>
                      {(log.source || '').toUpperCase()}
                    </span>
                  </td>
                  <td className="px-6 py-4 text-slate-800 text-xs font-mono">{log.executed_by_username || '—'}</td>
                  <td className="px-6 py-4 text-slate-700 text-xs font-mono">{formatDate(log.executed_at, locale)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </PageScaffold>
  );
}
