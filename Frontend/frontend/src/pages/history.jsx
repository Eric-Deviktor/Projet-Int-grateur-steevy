import { useState, useEffect, useCallback } from 'react';
import { Download, Zap, Activity, Clock } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import { useToast } from '../context/ToastContext';
import { useI18n } from '../context/I18nContext';
import { useApp } from '../context/AppContext';
import Card from '../components/common/card';
import PageScaffold from '../components/layout/PageScaffold';
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend,
} from 'recharts';
import * as sensorsApi from '../services/sensors';
import * as actionsApi from '../services/actions';
import * as exportsApi from '../services/exports';

const TABS = [
  { id: 'actions',  labelKey: 'history.actuatorActions', icon: Zap      },
  { id: 'readings', labelKey: 'history.sensorReadings',  icon: Activity },
];

const SENSOR_COLORS = ['#ef4444', '#3b82f6', '#10b981', '#f59e0b', '#06b6d4'];

const SOURCE_LABELS = {
  web:  { label: 'Web',  cls: 'bg-blue-100 text-blue-700'   },
  cli:  { label: 'CLI',  cls: 'bg-purple-100 text-purple-700' },
  auto: { label: 'Auto', cls: 'bg-amber-100 text-amber-700'  },
};

function formatDate(iso, locale) {
  if (!iso) return '—';
  return new Date(iso).toLocaleString(locale, { dateStyle: 'short', timeStyle: 'short' });
}

export default function History() {
  const navigate = useNavigate();
  const { user }  = useAuth();
  const toast     = useToast();
  const { t, locale } = useI18n();
  const { zone } = useApp();
  const [activeTab, setActiveTab] = useState('actions');

  const [actions,   setActions]   = useState([]);
  const [sensors,   setSensors]   = useState([]);
  const [chartData, setChartData] = useState([]);
  const [loading,   setLoading]   = useState(true);
  const [exporting, setExporting] = useState(false);

  useEffect(() => { if (!user) navigate('/'); }, [user]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [actionData, sData] = await Promise.all([
        actionsApi.list({ zone }),
        sensorsApi.list({ zone }),
      ]);
      setActions(actionData);
      setSensors(sData);

      // Fetch 24h readings for all sensors
      const now  = new Date();
      const from = new Date(now - 24 * 3600 * 1000).toISOString();
      const allReadings = await Promise.all(
        sData.map(async s => {
          try {
            const r = await sensorsApi.readings(s.id, { from });
            return { type: s.type, name: s.name, readings: r };
          } catch { return { type: s.type, name: s.name, readings: [] }; }
        })
      );
      const buckets = {};
      allReadings.forEach(({ type, readings }) => {
        readings.forEach(r => {
          const h   = new Date(r.measured_at).getHours();
          const key = `${String(h).padStart(2, '0')}:00`;
          if (!buckets[key]) buckets[key] = { time: key };
          buckets[key][type] = parseFloat(r.value);
        });
      });
      setChartData(Object.values(buckets).sort((a, b) => a.time.localeCompare(b.time)));
    } catch (err) {
      toast.error(err.message || t('history.loadError'));
    } finally {
      setLoading(false);
    }
  }, [t, zone]);

  useEffect(() => { load(); }, [load]);

  const handleExport = async () => {
    setExporting(true);
    try {
      if (activeTab === 'actions') {
        await exportsApi.generate('actions', {}, 'historique_actions.csv');
      } else {
        await exportsApi.generate('sensor_readings', {}, 'historique_releves.csv');
      }
    } catch (err) {
      toast.error(err.message || t('history.exportError'));
    } finally {
      setExporting(false);
    }
  };

  // Filter sensors and actions by zone - exterieur only shows humidity and water_level
  const filteredSensors = sensors.filter(s => 
    zone === 'exterieur' 
      ? ['humidity', 'water_level'].includes(s.type)
      : true
  );
  
  const filteredActions = actions.filter(a => {
    if (zone !== 'exterieur') return true;
    // For exterieur, only show pump actions related to outdoor zone
    const actuatorName = a.actuator_name?.toLowerCase() || '';
    const actuatorType = a.actuator_type?.toLowerCase() || '';
    return actuatorName.includes('extérieur') || 
           actuatorName.includes('exterieur') ||
           actuatorType.includes('pump');
  });

  const sensorTypes = [...new Set(filteredSensors.map(s => s.type))];

  return (
    <PageScaffold
      title={zone === 'exterieur' ? 'Historique - Extérieur' : t('history.title')}
      subtitle={zone === 'exterieur' ? 'Historique irrigation extérieure' : t('history.subtitle')}
      icon={Clock}
      action={(
        <button
          type="button"
          onClick={handleExport}
          disabled={exporting}
          className="inline-flex items-center gap-2 h-11 px-4 rounded-2xl bg-emerald-600 text-white text-sm font-semibold shadow-sm hover:bg-emerald-700 transition-colors disabled:opacity-60"
        >
          {exporting
            ? <span className="h-4 w-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
            : <Download size={16} className="text-white" />
          }
          {t('common.exportCsv')}
        </button>
      )}
    >

      {/* Tabs */}
      <div className="flex gap-1 bg-white/65 backdrop-blur-md border border-white/60 ring-1 ring-black/5 rounded-2xl p-1 w-fit">
        {TABS.map(tab => (
          <button key={tab.id} type="button" onClick={() => setActiveTab(tab.id)}
            className={`flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-semibold transition-colors ${
              activeTab === tab.id
                ? 'bg-emerald-600 text-white shadow-sm'
                : 'text-slate-700 hover:bg-white/60'
            }`}>
            <tab.icon size={14} />
            {t(tab.labelKey)}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="flex items-center justify-center h-40">
          <div className="h-6 w-6 border-2 border-emerald-600 border-t-transparent rounded-full animate-spin" />
        </div>
      ) : (
        <>
          {activeTab === 'actions' && (
            <div className="overflow-hidden border border-white/60 ring-1 ring-black/5 rounded-[22px] bg-white/65 backdrop-blur-md shadow-sm">
              <table className="w-full text-left text-sm">
                <thead className="bg-white/40 text-slate-600 uppercase text-[11px] font-bold tracking-wider border-b border-white/60">
                  <tr>
                    <th className="px-6 py-3">{t('history.actuator')}</th>
                    <th className="px-6 py-3">{t('history.action')}</th>
                    <th className="px-6 py-3">{t('common.source')}</th>
                    <th className="px-6 py-3">{t('history.triggeredBy')}</th>
                    <th className="px-6 py-3">{t('common.notes')}</th>
                    <th className="px-6 py-3">{t('common.timestamp')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/60">
                  {filteredActions.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-6 py-10 text-center text-slate-600 text-sm">
                        {t('history.noActions')}
                      </td>
                    </tr>
                  ) : filteredActions.map(a => {
                    const src = SOURCE_LABELS[a.source] || { label: a.source, cls: 'bg-slate-100 text-slate-600' };
                    return (
                      <tr key={a.id} className="hover:bg-white/55">
                        <td className="px-6 py-4">
                          <p className="font-semibold text-slate-900 text-xs">{a.actuator_name}</p>
                          <p className="text-[10px] text-slate-600">{a.actuator_type}</p>
                        </td>
                        <td className="px-6 py-4">
                          <span className={`inline-flex px-2 py-0.5 rounded text-[10px] font-bold ${
                            a.action_type === 'turn_on'
                              ? 'bg-emerald-100 text-emerald-700'
                              : 'bg-slate-100 text-slate-600'
                          }`}>
                            {a.action_type === 'turn_on' ? t('history.activation') : a.action_type === 'turn_off' ? t('history.deactivation') : a.action_type}
                          </span>
                        </td>
                        <td className="px-6 py-4">
                          <span className={`inline-flex px-2 py-0.5 rounded text-[10px] font-bold ${src.cls}`}>
                            {src.label}
                          </span>
                        </td>
                        <td className="px-6 py-4 text-slate-800 text-xs font-mono">
                          {a.triggered_by_username || '—'}
                        </td>
                        <td className="px-6 py-4 text-slate-700 text-xs max-w-[140px] truncate">
                          {a.notes || '—'}
                        </td>
                        <td className="px-6 py-4 text-slate-700 text-xs">{formatDate(a.triggered_at, locale)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {activeTab === 'readings' && (
            <Card title={zone === 'exterieur' ? 'Relevés - Humidité & Eau' : t('history.readings24h')}>
              {chartData.length === 0 ? (
                <p className="text-sm text-slate-400 py-8 text-center">{t('history.noReadings24h')}</p>
              ) : (
                <div className="h-80 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                      <XAxis dataKey="time" tick={{ fontSize: 11, fill: '#94a3b8' }} tickLine={false} axisLine={false} />
                      <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} tickLine={false} axisLine={false} />
                      <Tooltip contentStyle={{ borderRadius: '8px', border: '1px solid #e2e8f0', fontSize: '12px' }} />
                      <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: '11px', paddingTop: '8px' }} />
                      {sensorTypes.map((type, i) => (
                        <Line key={type} type="monotone" dataKey={type}
                          name={filteredSensors.find(s => s.type === type)?.name || type}
                          stroke={SENSOR_COLORS[i % SENSOR_COLORS.length]}
                          strokeWidth={2} dot={false} />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>
          )}
        </>
      )}
    </PageScaffold>
  );
}
