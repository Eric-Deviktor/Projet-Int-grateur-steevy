import { useState, useEffect, useCallback } from 'react';
import { Bell, CheckCircle2, Filter, AlertTriangle, ChevronDown, ChevronUp, Trash2, Archive } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import { useToast } from '../context/ToastContext';
import { useI18n } from '../context/I18nContext';
import { useWebSocket } from '../hooks/useWebSocket';
import { useApp } from '../context/AppContext';
import * as alertsApi from '../services/alerts';
import PageScaffold from '../components/layout/PageScaffold';

const SEVERITY_STYLES = {
  high:   'bg-red-100 text-red-700 border-red-200',
  medium: 'bg-amber-100 text-amber-700 border-amber-200',
  low:    'bg-blue-100 text-blue-700 border-blue-200',
};

const SEVERITY_ORDER = { high: 0, medium: 1, low: 2 };

function formatTime(iso, locale) {
  if (!iso) return '—';
  return new Date(iso).toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' });
}

function formatDateHeader(date, locale) {
  const now = new Date();
  const alertDate = new Date(date);
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const yesterday = new Date(today);
  yesterday.setDate(yesterday.getDate() - 1);
  const alertDay = new Date(alertDate.getFullYear(), alertDate.getMonth(), alertDate.getDate());

  if (alertDay.getTime() === today.getTime()) return 'Aujourd\'hui';
  if (alertDay.getTime() === yesterday.getTime()) return 'Hier';
  return alertDate.toLocaleDateString(locale, { weekday: 'long', day: 'numeric', month: 'long' });
}

function isSameDay(d1, d2) {
  const date1 = new Date(d1);
  const date2 = new Date(d2);
  return date1.getFullYear() === date2.getFullYear() &&
         date1.getMonth() === date2.getMonth() &&
         date1.getDate() === date2.getDate();
}

export default function Alerts() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const toast = useToast();
  const { t, locale } = useI18n();
  const { zone } = useApp();
  const [severityFilter, setSeverityFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('pending');
  const [typeFilter, setTypeFilter] = useState('all');
  const [expandedDays, setExpandedDays] = useState({});
  const [alerts, setAlerts] = useState([]);
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [ackLoading, setAckLoading] = useState(null);
  const [bulkLoading, setBulkLoading] = useState(false);

  useEffect(() => { if (!user) navigate('/'); }, [user]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [alertsData, statsData] = await Promise.all([
        alertsApi.list({ limit: 100, acknowledged: statusFilter === 'acknowledged', zone }),
        alertsApi.getStats()
      ]);
      setAlerts(alertsData);
      setStats(statsData);
    } catch (err) {
      toast.error(err.message || t('alerts.loadError'));
    } finally { setLoading(false); }
  }, [t, statusFilter, zone]);

  useEffect(() => { load(); }, [load]);

  useWebSocket((event) => {
    if (event.type === 'alert.new') {
      setAlerts(prev => [{
        id: event.alert_id, type: event.alert_type, severity: event.severity,
        message: event.message, sensor_name: event.sensor_name,
        actuator_name: event.actuator_name, triggered_at: event.triggered_at,
        is_acknowledged: false,
      }, ...prev]);
    }
    if (event.type === 'alert.acknowledged') {
      setAlerts(prev => prev.map(a =>
        a.id === event.alert_id
          ? { ...a, is_acknowledged: true, acknowledged_by: event.acknowledged_by, acknowledged_at: event.acknowledged_at }
          : a
      ));
    }
  });

  const handleAcknowledge = async (id) => {
    setAckLoading(id);
    try {
      const updated = await alertsApi.acknowledge(id);
      setAlerts(prev => prev.map(a => a.id === id ? { ...a, ...updated } : a));
      toast.success(t('alerts.acknowledgedSuccess'));
    } catch (err) {
      toast.error(err.message || t('alerts.ackError'));
    } finally { setAckLoading(null); }
  };

  const handleBulkAcknowledge = async () => {
    if (!window.confirm(t('alerts.bulkConfirm') || 'Acquitter toutes les alertes en attente ?')) return;
    setBulkLoading(true);
    try {
      const result = await alertsApi.acknowledgeAll(severityFilter !== 'all' ? severityFilter : undefined);
      setAlerts(prev => prev.map(a => a.is_acknowledged ? a : { ...a, is_acknowledged: true }));
      toast.success(`${result.count} alertes acquittées`);
    } catch (err) {
      toast.error(err.message || 'Erreur');
    } finally { setBulkLoading(false); }
  };

  const toggleDay = (dayKey) => {
    setExpandedDays(prev => ({ ...prev, [dayKey]: !prev[dayKey] }));
  };

  // Filter alerts by zone - for exterieur, only show humidity and water_level related alerts
  const zoneFilteredAlerts = alerts.filter(a => {
    if (zone !== 'exterieur') return true;
    // For exterieur zone, only show alerts related to humidity (soil) and water_level
    const alertType = a.type?.toLowerCase() || '';
    const sensorName = a.sensor_name?.toLowerCase() || '';
    return alertType.includes('humidity') || 
           alertType.includes('water') || 
           sensorName.includes('humidité sol') ||
           sensorName.includes('eau') ||
           sensorName.includes('extérieur');
  });

  const filtered = zoneFilteredAlerts.filter(a => {
    if (severityFilter !== 'all' && a.severity !== severityFilter) return false;
    if (statusFilter === 'acknowledged' && !a.is_acknowledged) return false;
    if (statusFilter === 'pending' && a.is_acknowledged) return false;
    if (typeFilter !== 'all' && a.type !== typeFilter) return false;
    return true;
  });

  // Sort by severity then date
  const sorted = [...filtered].sort((a, b) => {
    const sevDiff = SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity];
    if (sevDiff !== 0) return sevDiff;
    return new Date(b.triggered_at) - new Date(a.triggered_at);
  });

  // Group by day
  const grouped = sorted.reduce((acc, alert) => {
    const day = formatDateHeader(alert.triggered_at, locale);
    if (!acc[day]) acc[day] = [];
    acc[day].push(alert);
    return acc;
  }, {});

  const pendingCount = zoneFilteredAlerts.filter(a => !a.is_acknowledged).length;
  const uniqueTypes = [...new Set(zoneFilteredAlerts.map(a => a.type))];

  return (
    <PageScaffold
      title={zone === 'exterieur' ? 'Alertes - Extérieur' : t('alerts.title')}
      subtitle={stats ? `${zoneFilteredAlerts.filter(a => !a.is_acknowledged).length} en attente • ${zoneFilteredAlerts.length} total` : t('alerts.subtitle')}
      icon={Bell}
      action={(
        <div className="flex items-center gap-2">
          {pendingCount > 0 && (
            <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-extrabold bg-red-50 text-red-700 ring-1 ring-red-100">
              {pendingCount} {t('alerts.pending')}
            </span>
          )}
        </div>
      )}
    >
      {/* Stats Summary Cards */}
      {stats && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {[
            { label: 'Critiques', value: stats.by_severity?.high || 0, color: 'bg-red-50 text-red-700 border-red-100' },
            { label: 'Modérées', value: stats.by_severity?.medium || 0, color: 'bg-amber-50 text-amber-700 border-amber-100' },
            { label: 'Faibles', value: stats.by_severity?.low || 0, color: 'bg-blue-50 text-blue-700 border-blue-100' },
            { label: 'Cette semaine', value: stats.this_week || 0, color: 'bg-slate-50 text-slate-700 border-slate-200' },
          ].map((stat, i) => (
            <div key={i} className={`${stat.color} border rounded-2xl p-3 text-center`}>
              <div className="text-2xl font-bold">{stat.value}</div>
              <div className="text-xs font-medium opacity-80">{stat.label}</div>
            </div>
          ))}
        </div>
      )}

      {/* Filters & Bulk Actions */}
      <div className="flex flex-wrap gap-3 bg-white/65 backdrop-blur-md border border-white/60 ring-1 ring-black/5 rounded-[22px] p-4 shadow-sm items-center justify-between">
        <div className="flex flex-wrap gap-2 items-center">
          <Filter size={14} className="text-slate-600" />
          {/* Severity */}
          <select
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            className="px-3 py-1.5 rounded-xl text-xs font-medium bg-white/70 border border-white/60 ring-1 ring-black/5 text-slate-700"
          >
            <option value="all">{t('alerts.filters.all')} sévérités</option>
            <option value="high">{t('alerts.filters.high')}</option>
            <option value="medium">{t('alerts.filters.medium')}</option>
            <option value="low">{t('alerts.filters.low')}</option>
          </select>
          {/* Status */}
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-3 py-1.5 rounded-xl text-xs font-medium bg-white/70 border border-white/60 ring-1 ring-black/5 text-slate-700"
          >
            <option value="all">{t('alerts.filters.allStatus')}</option>
            <option value="pending">{t('alerts.filters.pending')}</option>
            <option value="acknowledged">{t('alerts.filters.acknowledged')}</option>
          </select>
          {/* Type */}
          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            className="px-3 py-1.5 rounded-xl text-xs font-medium bg-white/70 border border-white/60 ring-1 ring-black/5 text-slate-700"
          >
            <option value="all">{t('alerts.filters.all')} types</option>
            {uniqueTypes.map(type => (
              <option key={type} value={type}>{t(`alerts.types.${type}`) || type}</option>
            ))}
          </select>
        </div>

        {/* Bulk Acknowledge */}
        {statusFilter !== 'acknowledged' && pendingCount > 0 && (
          <button
            onClick={handleBulkAcknowledge}
            disabled={bulkLoading}
            className="flex items-center gap-2 px-4 py-2 bg-emerald-600 text-white rounded-xl text-xs font-semibold hover:bg-emerald-700 transition-colors disabled:opacity-50"
          >
            {bulkLoading ? (
              <span className="h-4 w-4 border-2 border-current border-t-transparent rounded-full animate-spin" />
            ) : (
              <><CheckCircle2 size={14} /> {t('alerts.acknowledgeAll') || 'Tout acquitter'}</>
            )}
          </button>
        )}
      </div>

      {/* Alert Count */}
      <div className="flex items-center justify-between text-sm text-slate-600">
        <span>{sorted.length} alerte{sorted.length !== 1 ? 's' : ''}</span>
        <button
          onClick={() => setExpandedDays(Object.keys(grouped).reduce((acc, k) => ({ ...acc, [k]: true }), {}))}
          className="text-emerald-600 hover:text-emerald-700 font-medium text-xs"
        >
          Tout déplier
        </button>
      </div>

      {/* Grouped Alerts */}
      <div className="space-y-3">
        {loading ? (
          <div className="flex items-center justify-center h-40 bg-white/65 rounded-[22px] border border-white/60">
            <div className="h-6 w-6 border-2 border-emerald-600 border-t-transparent rounded-full animate-spin" />
          </div>
        ) : Object.keys(grouped).length === 0 ? (
          <div className="text-center py-12 bg-white/65 rounded-[22px] border border-white/60">
            <AlertTriangle size={48} className="mx-auto text-slate-300 mb-4" />
            <p className="text-slate-600 font-medium">{t('alerts.noneMatching')}</p>
          </div>
        ) : (
          Object.entries(grouped).map(([day, dayAlerts]) => {
            const isExpanded = expandedDays[day] !== false;
            const pendingInDay = dayAlerts.filter(a => !a.is_acknowledged).length;
            return (
              <div key={day} className="overflow-hidden border border-white/60 ring-1 ring-black/5 rounded-[22px] bg-white/65 backdrop-blur-md shadow-sm">
                {/* Day Header */}
                <button
                  onClick={() => toggleDay(day)}
                  className="w-full flex items-center justify-between px-5 py-3 bg-white/40 hover:bg-white/60 transition-colors"
                >
                  <div className="flex items-center gap-3">
                    <span className="font-bold text-slate-800">{day}</span>
                    <span className="text-xs text-slate-500">{dayAlerts.length} alerte{dayAlerts.length !== 1 ? 's' : ''}</span>
                    {pendingInDay > 0 && (
                      <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-bold bg-red-100 text-red-700">
                        {pendingInDay} en attente
                      </span>
                    )}
                  </div>
                  {isExpanded ? <ChevronUp size={18} className="text-slate-400" /> : <ChevronDown size={18} className="text-slate-400" />}
                </button>

                {/* Alerts List */}
                {isExpanded && (
                  <div className="divide-y divide-white/60">
                    {dayAlerts.map(alert => (
                      <div
                        key={alert.id}
                        className={`px-5 py-4 flex items-start gap-4 ${alert.is_acknowledged ? 'opacity-60' : ''}`}
                      >
                        {/* Severity Indicator */}
                        <div className={`w-1 h-12 rounded-full ${
                          alert.severity === 'high' ? 'bg-red-500' :
                          alert.severity === 'medium' ? 'bg-amber-500' : 'bg-blue-500'
                        }`} />

                        {/* Content */}
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2 mb-1">
                            <span className={`inline-flex px-2 py-0.5 rounded text-[10px] font-bold uppercase border ${SEVERITY_STYLES[alert.severity] || ''}`}>
                              {alert.severity}
                            </span>
                            <span className="text-xs text-slate-500">
                              {formatTime(alert.triggered_at, locale)}
                            </span>
                            <span className="text-xs font-medium text-slate-700">
                              {t(`alerts.types.${alert.type}`) || alert.type}
                            </span>
                          </div>
                          <p className="text-sm text-slate-800 font-medium truncate">{alert.message}</p>
                          <p className="text-xs text-slate-500">
                            {alert.sensor_name || alert.actuator_name || 'Système'}
                          </p>
                        </div>

                        {/* Action */}
                        <div className="flex-shrink-0">
                          {alert.is_acknowledged ? (
                            <span className="inline-flex items-center gap-1 text-xs text-emerald-700 font-semibold">
                              <CheckCircle2 size={12} />
                            </span>
                          ) : (
                            <button
                              type="button"
                              disabled={ackLoading === alert.id}
                              onClick={() => handleAcknowledge(alert.id)}
                              className="text-xs px-3 py-1.5 bg-emerald-600 text-white rounded-lg hover:bg-emerald-700 transition-colors font-semibold disabled:opacity-50"
                            >
                              {ackLoading === alert.id ? '…' : t('alerts.acknowledge')}
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </PageScaffold>
  );
}
