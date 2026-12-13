import { useEffect, useState, useCallback } from 'react';
import { Download, Thermometer, Droplets, Wind, Sun, Activity, Cloud, Search, X } from 'lucide-react';
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, Legend,
} from 'recharts';
import Card from '../components/common/card';
import PageScaffold from '../components/layout/PageScaffold';
import { useAuth } from '../context/AuthContext';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useToast } from '../context/ToastContext';
import { useI18n } from '../context/I18nContext';
import { useWebSocket } from '../hooks/useWebSocket';
import { useApp } from '../context/AppContext';
import * as sensorsApi from '../services/sensors';
import * as exportsApi from '../services/exports';

const SENSOR_META = {
  temperature:  { icon: Thermometer, color: '#ef4444', model: 'DHT22'   },
  humidity:     { icon: Droplets,    color: '#8b5cf6', model: 'Capacitive' },
  air_humidity: { icon: Cloud,       color: '#3b82f6', model: 'DHT22'   },
  co2:          { icon: Wind,        color: '#10b981', model: 'SEN0159' },
  luminosity:   { icon: Sun,         color: '#f59e0b', model: 'BH1750'  },
};

const CHART_COLORS = ['#ef4444', '#8b5cf6', '#3b82f6', '#10b981', '#f59e0b'];

const TOOLTIP_STYLE = {
  borderRadius: '8px',
  border: '1px solid #e2e8f0',
  fontSize: '12px',
  boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.05)',
};

function formatLastSeen(iso, t) {
  if (!iso) return '—';
  const diff = Math.floor((Date.now() - new Date(iso)) / 1000);
  if (diff < 60)   return t('time.secondsAgo', { value: diff });
  if (diff < 3600) return t('time.minutesAgo', { value: Math.floor(diff / 60) });
  return t('time.hoursAgo', { value: Math.floor(diff / 3600) });
}

function formatValue(value, unit, locale) {
  if (value == null) return '—';
  return `${parseFloat(value).toLocaleString(locale)} ${unit || ''}`.trim();
}

export default function Monitoring() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { user }  = useAuth();
  const toast     = useToast();
  const { t, locale } = useI18n();
  const { zone } = useApp();

  const [sensors,   setSensors]  = useState([]);
  const [chartData, setChartData] = useState([]);
  const [loading,   setLoading]  = useState(true);
  const [searchQuery, setSearchQuery] = useState(searchParams.get('search') || '');

  useEffect(() => { if (!user) navigate('/'); }, [user]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const sData = await sensorsApi.list({ zone });
      setSensors(sData);

      const now  = new Date();
      const from = new Date(now - 24 * 3600 * 1000).toISOString();
      const allReadings = await Promise.all(
        sData.map(async s => {
          try {
            const r = await sensorsApi.readings(s.id, { from });
            return { type: s.type, readings: r };
          } catch { return { type: s.type, readings: [] }; }
        })
      );

      const buckets = {};
      allReadings.forEach(({ type, readings }) => {
        readings.forEach(r => {
          const h = new Date(r.measured_at).getHours();
          const key = `${h}h`;
          if (!buckets[key]) buckets[key] = { time: key };
          buckets[key][type] = parseFloat(r.value);
        });
      });
      setChartData(Object.values(buckets).sort((a, b) => parseInt(a.time) - parseInt(b.time)));
    } catch (err) {
      toast.error(err.message || t('monitoring.loadError'));
    } finally { setLoading(false); }
  }, [zone, t]);

  useEffect(() => { load(); }, [load]);

  useWebSocket((event) => {
    if (event.type === 'sensor.reading') {
      setSensors(prev => prev.map(s =>
        s.id === event.sensor_id
          ? { ...s, latest_value: event.value, latest_read_at: event.measured_at }
          : s
      ));
    }
    if (event.type === 'sensor.status') {
      setSensors(prev => prev.map(s =>
        s.id === event.sensor_id ? { ...s, last_status: event.status } : s
      ));
    }
  });

  const activeSensors   = sensors.filter(s => s.is_active).length;
  const inactiveSensors = sensors.filter(s => !s.is_active).length;

  const [exporting, setExporting] = useState(false);

  const handleExport = async () => {
    setExporting(true);
    try {
      await exportsApi.generate('sensor_readings', {}, 'releves_capteurs.csv');
    } catch (err) {
      toast.error(err.message || t('history.exportError'));
    } finally {
      setExporting(false);
    }
  };

  const sensorTypes = [...new Set(sensors.map(s => s.type))];

  // Filter sensors by zone - exterieur only shows humidity and water_level
  const filteredSensors = sensors.filter(s => 
    zone === 'exterieur' 
      ? ['humidity', 'water_level'].includes(s.type)
      : true
  );

  const filteredSensorTypes = [...new Set(filteredSensors.map(s => s.type))];

  return (
    <PageScaffold
      title={zone === 'exterieur' ? 'Surveillance - Extérieur' : t('monitoring.title')}
      subtitle={zone === 'exterieur' ? 'Humidité sol et niveau d\'eau uniquement' : t('monitoring.subtitle')}
      icon={Activity}
      action={(
        <button
          type="button"
          onClick={handleExport}
          disabled={exporting}
          className="inline-flex items-center gap-2 h-11 px-4 rounded-2xl bg-emerald-600 text-white text-sm font-semibold shadow-sm hover:bg-emerald-700 transition-colors disabled:opacity-60 cursor-pointer disabled:cursor-not-allowed"
        >
          {exporting
            ? <span className="h-4 w-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
            : <Download size={16} className="text-white" />
          }
          {t('common.exportCsv')}
        </button>
      )}
    >

      {/* Summary pills */}
      <div className="flex flex-wrap gap-3">
        <div className="flex items-center gap-2 bg-white/65 backdrop-blur-md border border-white/60 ring-1 ring-black/5 rounded-2xl px-3 py-2 text-sm shadow-sm">
          <span className="h-2 w-2 rounded-full bg-emerald-500" />
          <span className="text-slate-900 font-semibold">{filteredSensors.filter(s => s.is_active).length} {filteredSensors.filter(s => s.is_active).length !== 1 ? `${t('common.active')}s` : t('common.active')}</span>
        </div>
        {filteredSensors.filter(s => !s.is_active).length > 0 && (
          <div className="flex items-center gap-2 bg-white/65 backdrop-blur-md border border-white/60 ring-1 ring-black/5 rounded-2xl px-3 py-2 text-sm shadow-sm">
            <span className="h-2 w-2 rounded-full bg-slate-400" />
            <span className="text-slate-900 font-semibold">{filteredSensors.filter(s => !s.is_active).length} {filteredSensors.filter(s => !s.is_active).length !== 1 ? `${t('common.inactive')}s` : t('common.inactive')}</span>
          </div>
        )}
        <div className="flex items-center gap-2 bg-white/65 backdrop-blur-md border border-white/60 ring-1 ring-black/5 rounded-2xl px-3 py-2 text-sm shadow-sm">
          <span className="text-slate-900 font-semibold">{filteredSensors.length} {t('sensors.total')}</span>
        </div>
      </div>

      {loading && (
        <div className="flex items-center gap-2 text-sm text-slate-600">
          <span className="h-4 w-4 border-2 border-emerald-600 border-t-transparent rounded-full animate-spin" />
          {t('common.loadingSensors')}
        </div>
      )}

      {/* Chart */}
      {chartData.length > 0 && (
        <Card title={t('monitoring.detailedHistory')}>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="time" tick={{ fontSize: 10, fill: '#94a3b8' }} tickLine={false} axisLine={false} interval={5} />
                <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} tickLine={false} axisLine={false} width={32} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: '11px', paddingTop: '8px' }} />
                {filteredSensorTypes.map((type, i) => (
                  <Line key={type} type="monotone" dataKey={type}
                    name={t(`sensors.${type}`) || SENSOR_META[type]?.label || type}
                    stroke={SENSOR_META[type]?.color || CHART_COLORS[i % CHART_COLORS.length]}
                    strokeWidth={2} dot={false} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}

      {/* Sensor table */}
      <div className="overflow-hidden bg-white/65 backdrop-blur-md border border-white/60 ring-1 ring-black/5 rounded-[22px] shadow-sm">
        <div className="px-5 py-4 border-b border-white/60 flex items-center justify-between gap-4">
          <h3 className="font-semibold text-slate-900 text-sm">{t('sensors.state')}</h3>
          <div className="flex items-center gap-2">
            <div className="flex items-center gap-2 px-3 h-9 rounded-xl bg-white/60 border border-white/60 ring-1 ring-black/5">
              <Search size={14} className="text-slate-500" />
              <input
                className="bg-transparent outline-none text-sm text-slate-800 placeholder:text-slate-400 w-40"
                placeholder={t('dashboard.search')}
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
              {searchQuery && (
                <button
                  onClick={() => setSearchQuery('')}
                  className="text-slate-400 hover:text-slate-600"
                >
                  <X size={14} />
                </button>
              )}
            </div>
          </div>
        </div>
        {filteredSensors.length === 0 ? (
          <p className="px-5 py-8 text-sm text-slate-600 text-center">{t('sensors.configuredNone')}</p>
        ) : filteredSensors.filter(s => {
          if (!searchQuery.trim()) return true;
          const query = searchQuery.toLowerCase();
          const nameMatch = s.name?.toLowerCase().includes(query);
          const typeMatch = s.type?.toLowerCase().includes(query);
          const translatedTypeMatch = t(`sensors.${s.type}`)?.toLowerCase().includes(query);
          return nameMatch || typeMatch || translatedTypeMatch;
        }).length === 0 ? (
          <p className="px-5 py-8 text-sm text-slate-600 text-center">{t('dashboard.noSearchResults')}</p>
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="text-slate-600 text-[12px] bg-white/40 font-bold uppercase tracking-wider border-b border-white/60">
              <tr>
                <th className="px-5 py-3">{t('sensors.sensor')}</th>
                <th className="px-5 py-3">{t('common.status')}</th>
                <th className="px-5 py-3">{t('sensors.lastMeasure')}</th>
                <th className="px-5 py-3">{t('sensors.lastReading')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/60">
              {filteredSensors
                .filter(sensor => {
                  if (!searchQuery.trim()) return true;
                  const query = searchQuery.toLowerCase();
                  const nameMatch = sensor.name?.toLowerCase().includes(query);
                  const typeMatch = sensor.type?.toLowerCase().includes(query);
                  const translatedTypeMatch = t(`sensors.${sensor.type}`)?.toLowerCase().includes(query);
                  return nameMatch || typeMatch || translatedTypeMatch;
                })
                .map(sensor => {
                const meta = SENSOR_META[sensor.type] || {};
                const Icon = meta.icon;
                return (
                  <tr key={sensor.id} className="hover:bg-white/55 transition-colors">
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-2.5">
                        <div className="h-9 w-9 rounded-2xl bg-white/60 border border-white/60 ring-1 ring-black/5 flex items-center justify-center">
                          {Icon && <Icon size={14} style={{ color: meta.color }} />}
                        </div>
                        <div>
                          <p className="font-semibold text-slate-900">
                            {t(`sensors.${sensor.type}`) || sensor.name}
                            {sensor.type === 'humidity' && (
                              <span className="ml-2 text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 font-medium">
                                {sensor.zone === 'exterieur' ? 'Ext.' : 'Serre'}
                              </span>
                            )}
                          </p>
                          <p className="text-[11px] text-slate-600 font-mono">{meta.model || sensor.type}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-1.5">
                        <span className={`h-1.5 w-1.5 rounded-full ${sensor.is_active ? 'bg-emerald-400' : 'bg-red-500'}`} />
                        <span className={`text-xs font-semibold ${sensor.is_active ? 'text-emerald-700' : 'text-rose-700'}`}>
                          {sensor.is_active ? t('common.active') : t('common.inactive')}
                        </span>
                      </div>
                    </td>
                    <td className="px-5 py-3.5 font-semibold text-slate-900">
                      {formatValue(sensor.latest_value, sensor.unit, locale)}
                    </td>
                    <td className="px-5 py-3.5 text-slate-600 text-xs">{formatLastSeen(sensor.latest_read_at, t)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </PageScaffold>
  );
}
