import { useEffect, useState, useCallback, useMemo } from 'react';
import {
  Thermometer,
  Droplets,
  Wind,
  Sun,
  Waves,
  AlertTriangle,
  Power,
  TrendingUp,
  TrendingDown,
  Minus,
  Search,
  ChevronRight,
  MapPin,
  Leaf,
  Cloud,
} from 'lucide-react';
import { AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import Card from '../components/common/card';
import { useAuth } from '../context/AuthContext';
import { useApp } from '../context/AppContext';
import { useNavigate } from 'react-router-dom';
import { useToast } from '../context/ToastContext';
import { useI18n } from '../context/I18nContext';
import { useWebSocket } from '../hooks/useWebSocket';
import * as sensorsApi   from '../services/sensors';
import * as alertsApi    from '../services/alerts';
import * as actuatorsApi from '../services/actuators';
import * as thresholdsApi from '../services/thresholds';
import heroMap from '../assets/farm1.png';
import serreHeroBg from '../assets/lumiere-serre-jardin.webp';

// ─── sensor metadata (static) ────────────────────────────────────────────────
const SENSOR_META = {
  temperature:  { label: 'Température',   unit: '°C',  icon: Thermometer, color: '#ef4444', gradientId: 'gTemp',     key: 'temperature'  },
  humidity:     { label: 'Humidité Sol',  unit: '%',   icon: Droplets,    color: '#8b5cf6', gradientId: 'gHumSoil',  key: 'humidity'     },
  air_humidity: { label: 'Humidité Air',  unit: '%',   icon: Cloud,       color: '#3b82f6', gradientId: 'gHumAir',   key: 'air_humidity' },
  co2:          { label: 'Gaz (MQ2)',     unit: 'ppm', icon: Wind,        color: '#10b981', gradientId: 'gCO2',      key: 'co2'          },
  luminosity:   { label: 'Luminosité',    unit: 'lx',  icon: Sun,         color: '#f59e0b', gradientId: 'gLight',    key: 'luminosity'   },
};

const STATUS_STYLES = {
  optimal: 'bg-emerald-50 text-emerald-700',
  normal:  'bg-blue-50 text-blue-700',
  warning: 'bg-amber-50 text-amber-700',
  critical:'bg-red-50 text-red-700',
};

const ALERT_STYLES = {
  high:   { bar: 'bg-red-500',   bg: 'bg-red-50 border-red-100',    txt: 'text-red-800',   sub: 'text-red-600'   },
  medium: { bar: 'bg-amber-500', bg: 'bg-amber-50 border-amber-100', txt: 'text-amber-800', sub: 'text-amber-600' },
  low:    { bar: 'bg-blue-500',  bg: 'bg-blue-50 border-blue-100',   txt: 'text-blue-800',  sub: 'text-blue-600'  },
};

function getSensorStatus(type, value, t) {
  const v = parseFloat(value);
  if (isNaN(v)) return { status: 'normal', label: t('status.normal') };
  const rules = {
    temperature:  [{ max: 30, s: 'optimal', l: t('status.optimal') }, { max: 35, s: 'warning', l: t('status.high') }, { s: 'critical', l: t('status.critical') }],
    humidity:     [{ min: 30, s: 'optimal', l: t('status.optimal') }, { max: 60, s: 'warning', l: t('status.high') }, { s: 'critical', l: t('status.critical') }],
    air_humidity: [{ max: 60, s: 'optimal', l: t('status.optimal') }, { max: 80, s: 'warning', l: t('status.high') }, { s: 'critical', l: t('status.critical') }],
    co2:          [{ max: 1000, s: 'optimal', l: t('status.optimal') }, { max: 1500, s: 'warning', l: t('status.high') }, { s: 'critical', l: t('status.critical') }],
    luminosity:   [{ max: 50000, s: 'normal', l: t('status.normal') }, { s: 'warning', l: t('status.intense') }],
    water_level:  [{ min: 30, s: 'optimal', l: t('status.optimal') }, { s: 'warning', l: t('status.low') }],
  };
  if (type === 'water_level') return v >= 30 ? { status: 'optimal', label: t('status.optimal') } : { status: 'warning', label: t('status.low') };
  const r = rules[type];
  if (!r) return { status: 'normal', label: t('status.normal') };
  for (const rule of r) {
    if (rule.max === undefined || v <= rule.max) return { status: rule.s, label: rule.l };
  }
  return { status: 'normal', label: t('status.normal') };
}

const TrendIcon = ({ trend }) => {
  if (trend === 'up')   return <TrendingUp   size={12} className="text-rose-500"    />;
  if (trend === 'down') return <TrendingDown  size={12} className="text-emerald-500" />;
  return                       <Minus         size={12} className="text-slate-400"   />;
};

const Pill = ({ icon: Icon, label, value, tone = 'light' }) => (
  <div
    className={[
      'h-10 px-3 rounded-2xl inline-flex items-center gap-2',
      'border ring-1 ring-black/5',
      tone === 'light'
        ? 'bg-white/60 border-white/60 text-slate-900'
        : 'bg-emerald-600/90 border-emerald-500/40 text-white',
    ].join(' ')}
  >
    {Icon && <Icon size={16} className={tone === 'light' ? 'text-emerald-700' : 'text-white'} />}
    <div className="leading-none">
      <div className="text-[11px] font-semibold opacity-80">{label}</div>
      <div className="text-sm font-extrabold tracking-tight">{value}</div>
    </div>
  </div>
);

const Ring = ({
  value = 64,
  label = 'Harvest',
  sub = 'Score',
  tone = 'emerald',
}) => (
  <div className="flex items-center gap-4">
    {/* Ring */}
    <div className="relative flex items-center justify-center h-24 w-24 rounded-full bg-white/55 border border-white/60 ring-1 ring-black/5 shrink-0">
      <svg
        className="absolute inset-0 h-full w-full"
        viewBox="0 0 120 120"
      >
        {/* Background circle */}
        <circle
          cx="60"
          cy="60"
          r="44"
          fill="none"
          stroke="rgba(15,23,42,0.10)"
          strokeWidth="10"
        />

        {/* Progress circle */}
        <circle
          cx="60"
          cy="60"
          r="44"
          fill="none"
          stroke={tone === 'amber' ? '#f59e0b' : '#10b981'}
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={`${2 * Math.PI * 44}`}
          strokeDashoffset={`${2 * Math.PI * 44 * (1 - value / 100)}`}
          transform="rotate(-90 60 60)"
        />
      </svg>

      {/* Center text */}
      <div className="absolute inset-0 flex flex-col items-center justify-center leading-none scale-90">
        <div className="text-lg font-extrabold text-slate-900">
          {value}%
        </div>
        <div className="text-[9px] font-semibold text-slate-500 mt-1">
          {sub}
        </div>
      </div>
    </div>

    {/* Label */}
    <div className="min-w-0 flex flex-col justify-center">
      <div className="text-base font-bold text-slate-900 truncate">
        {label}
      </div>
      <div className="text-sm text-slate-600 truncate">
        {sub}
      </div>
    </div>
  </div>
);

function SensorCard({ sensor, history, t, locale }) {
  const meta = SENSOR_META[sensor.type] || {};
  const { status, label: statusLabel } = getSensorStatus(sensor.type, sensor.latest_value, t);
  const { icon: Icon, color, gradientId, key, unit } = meta;

  const miniData = useMemo(() => (history || []).slice(-12).map((r, i) => ({ i, [key]: parseFloat(r.value) })), [history, key]);

  const value = sensor.latest_value != null ? parseFloat(sensor.latest_value).toLocaleString(locale) : '—';

  return (
    <div className="rounded-2xl p-4 bg-white/70 backdrop-blur-md border border-white/60 ring-1 ring-black/5 hover:shadow-md transition-shadow">
      <div className="flex items-start justify-between mb-3">
        <div className="flex items-center gap-2">
          <div className="h-9 w-9 rounded-2xl flex items-center justify-center" style={{ backgroundColor: `${color}18` }}>
            {Icon && <Icon size={16} style={{ color }} />}
          </div>
          <div className="flex flex-col">
            <span className="text-xs font-semibold text-slate-900">
              {t(`sensors.${sensor.type}`) || sensor.name}
              {sensor.type === 'humidity' && (
                <span className="ml-1 text-[9px] px-1 py-0.5 rounded bg-slate-100 text-slate-600">
                  {sensor.zone === 'exterieur' ? 'Ext.' : 'Serre'}
                </span>
              )}
            </span>
          </div>
        </div>
        <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${STATUS_STYLES[status]} ring-1 ring-black/5`}>
          {statusLabel}
        </span>
      </div>
      <div className="flex items-end justify-between">
        <div>
          <span className="text-2xl font-bold text-slate-900">{value}</span>
          <span className="text-sm text-slate-500 ml-1">{unit || sensor.unit}</span>
        </div>
        <div className="flex items-center gap-1 text-[11px] text-slate-500">
          <TrendIcon trend="stable" />
          <span>—</span>
        </div>
      </div>
      {miniData.length > 0 && (
        <div className="h-12 mt-3 -mx-1">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={miniData} margin={{ top: 0, right: 0, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%"  stopColor={color} stopOpacity={0.15} />
                  <stop offset="95%" stopColor={color} stopOpacity={0}    />
                </linearGradient>
              </defs>
              <Area type="monotone" dataKey={key} stroke={color} strokeWidth={1.5} fill={`url(#${gradientId})`} dot={false} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

function formatTime(iso, t) {
  if (!iso) return '—';
  const d = new Date(iso);
  const diff = Math.floor((Date.now() - d) / 1000);
  if (diff < 60)   return t('time.secondsAgo', { value: diff });
  if (diff < 3600) return t('time.minutesAgo', { value: Math.floor(diff / 60) });
  return t('time.hoursAgo', { value: Math.floor(diff / 3600) });
}

function formatValue(value, unit, locale) {
  if (value == null) return '—';
  const v = parseFloat(value);
  if (Number.isNaN(v)) return '—';
  const u = unit || '';
  return `${v.toLocaleString(locale)} ${u}`.trim();
}

function clamp(n, min, max) {
  return Math.max(min, Math.min(max, n));
}

function avgReading(readings, fromTs, toTs) {
  if (!Array.isArray(readings) || readings.length === 0) return null;
  const from = fromTs instanceof Date ? fromTs.getTime() : new Date(fromTs).getTime();
  const to = toTs instanceof Date ? toTs.getTime() : new Date(toTs).getTime();
  let sum = 0;
  let count = 0;
  for (const r of readings) {
    const t = new Date(r.measured_at).getTime();
    if (Number.isFinite(t) && t >= from && t < to) {
      const v = parseFloat(r.value);
      if (!Number.isNaN(v)) {
        sum += v;
        count += 1;
      }
    }
  }
  if (count === 0) return null;
  return sum / count;
}

function formatSignedDelta(n, decimals = 0) {
  if (n == null || Number.isNaN(n)) return '—';
  const x = Number(n);
  const sign = x >= 0 ? '+' : '';
  return `${sign}${x.toFixed(decimals)}`;
}

export default function Dashboard() {
  const navigate = useNavigate();
  const { user }  = useAuth();
  const { zone }  = useApp();
  const toast     = useToast();
  const { t, locale } = useI18n();

  const [sensors,   setSensors]   = useState([]);
  const [histories, setHistories] = useState({});
  const [alerts,    setAlerts]    = useState([]);
  const [actuators, setActuators] = useState([]);
  const [thresholds, setThresholds] = useState([]);
  const [loadingSensors, setLoadingSensors] = useState(true);
  const [loadingAlerts, setLoadingAlerts] = useState(true);
  const [loadingActuators, setLoadingActuators] = useState(true);
  const [loadingThresholds, setLoadingThresholds] = useState(true);
  const [loadingHistories, setLoadingHistories] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');

  useEffect(() => { if (!user) navigate('/'); }, [user]);

  const load = useCallback(async () => {
    setLoadingSensors(true);
    setLoadingAlerts(true);
    setLoadingActuators(true);
    setLoadingThresholds(true);
    setLoadingHistories(true);

    sensorsApi
      .list({ zone })
      .then((sData) => {
        setSensors(sData || []);
        setLoadingSensors(false);

        const now   = new Date();
        const from  = new Date(now - 48 * 3600 * 1000).toISOString();
        const hists = {};
        return Promise.all(
          (sData || []).map(async (s) => {
            try {
              hists[s.id] = await sensorsApi.readings(s.id, { from });
            } catch { hists[s.id] = []; }
          })
        ).then(() => {
          setHistories(hists);
          setLoadingHistories(false);
        });
      })
      .catch((err) => {
        toast.error(err.message || t('monitoring.loadError'));
        setLoadingSensors(false);
        setLoadingHistories(false);
      });

    alertsApi
      .list({ acknowledged: false })
      .then((aData) => {
        setAlerts(aData || []);
        setLoadingAlerts(false);
      })
      .catch((err) => {
        toast.error(err.message || t('alerts.loadError'));
        setLoadingAlerts(false);
      });

    actuatorsApi
      .list({ zone })
      .then((actData) => {
        setActuators(actData || []);
        setLoadingActuators(false);
      })
      .catch((err) => {
        toast.error(err.message || t('control.loadError'));
        setLoadingActuators(false);
      });

    thresholdsApi
      .list()
      .then((thData) => {
        setThresholds(thData || []);
        setLoadingThresholds(false);
      })
      .catch((err) => {
        toast.error(err.message || t('control.loadError'));
        setLoadingThresholds(false);
      });
  }, [t, zone]);

  const metrics = useMemo(() => {
    const byType = {};
    for (const s of sensors) byType[s.type] = s;
    const thresholdsByType = {};
    for (const t of thresholds || []) thresholdsByType[t.sensor_type] = t;
    const now = Date.now();
    const cut = now - 24 * 3600 * 1000;
    const prevFrom = now - 48 * 3600 * 1000;

    const getSensorHistory = (type) => {
      const s = byType[type];
      if (!s) return [];
      return histories[s.id] || [];
    };

    const deltaFor = (type) => {
      const hist = getSensorHistory(type);
      const prevAvg = avgReading(hist, new Date(prevFrom), new Date(cut));
      const currAvg = avgReading(hist, new Date(cut), new Date(now));
      if (prevAvg == null || currAvg == null) return null;
      return currAvg - prevAvg;
    };

    const latestFor = (type) => {
      const s = byType[type];
      if (!s || s.latest_value == null) return null;
      const v = parseFloat(s.latest_value);
      return Number.isNaN(v) ? null : v;
    };

    const last24hMinMax = (type) => {
      const s = byType[type];
      if (!s) return null;
      const hist = histories[s.id] || [];
      const from = new Date(cut).getTime();
      const to = new Date(now).getTime();
      let min = Infinity;
      let max = -Infinity;
      for (const r of hist) {
        const t = new Date(r.measured_at).getTime();
        if (Number.isFinite(t) && t >= from && t < to) {
          const v = parseFloat(r.value);
          if (!Number.isNaN(v)) {
            min = Math.min(min, v);
            max = Math.max(max, v);
          }
        }
      }
      if (min === Infinity || max === -Infinity) return null;
      return { min, max };
    };

    const waterLevel = latestFor('water_level');
    const luminosity = latestFor('luminosity');

    const sunRange = last24hMinMax('luminosity');
    const sunIndex = (luminosity == null || !sunRange)
      ? null
      : clamp(
        Math.round(((luminosity - sunRange.min) / Math.max(1e-6, (sunRange.max - sunRange.min))) * 100),
        0,
        100
      );

    const riskPart = (type, value) => {
      if (value == null) return null;
      const th = thresholdsByType[type];
      const min = th?.min_value != null ? parseFloat(th.min_value) : null;
      const max = th?.max_value != null ? parseFloat(th.max_value) : null;
      if ((min == null || Number.isNaN(min)) && (max == null || Number.isNaN(max))) return null;

      let score = 0;
      if (min != null && !Number.isNaN(min) && value < min) {
        const denom = Math.max(1e-6, Math.abs(min));
        score = clamp(((min - value) / denom) * 100, 0, 100);
      } else if (max != null && !Number.isNaN(max) && value > max) {
        const denom = Math.max(1e-6, Math.abs(max));
        score = clamp(((value - max) / denom) * 100, 0, 100);
      }
      return score;
    };

    const harvestRisk = (() => {
      const parts = [
        riskPart('temperature', latestFor('temperature')),
        riskPart('humidity', latestFor('humidity')),
        riskPart('air_humidity', latestFor('air_humidity')),
        riskPart('co2', latestFor('co2')),
        riskPart('water_level', latestFor('water_level')),
      ].filter((x) => x != null);
      if (parts.length === 0) return 0;
      const avg = parts.reduce((a, b) => a + b, 0) / parts.length;
      return clamp(Math.round(avg), 0, 100);
    })();

    // Air humidity percentage for ring display
    const airHumidity = latestFor('air_humidity');
    const soilHumidity = latestFor('humidity');

    return {
      deltaMoist: deltaFor('humidity'),
      deltaHeat: deltaFor('temperature'),
      deltaCO2: deltaFor('co2'),
      waterLevel: waterLevel == null ? null : clamp(Math.round(waterLevel), 0, 100),
      sunIndex,
      harvestRisk,
      // Estimated harvest for exterieur based on soil humidity (30-70% is optimal)
      estimatedHarvest: soilHumidity == null ? null : (soilHumidity >= 30 && soilHumidity <= 70 ? 85 : soilHumidity < 30 ? 40 : 60),
      latestTemp: latestFor('temperature'),
      latestCO2: latestFor('co2'),
      latestSun: sunIndex,
      airHumidity: airHumidity == null ? null : clamp(Math.round(airHumidity), 0, 100),
      soilHumidity: soilHumidity == null ? null : clamp(Math.round(soilHumidity), 0, 100),
    };
  }, [sensors, histories, thresholds]);

  useEffect(() => { load(); }, [load]);

  // Real-time WebSocket updates
  useWebSocket((event) => {
    if (event.type === 'sensor.reading') {
      setSensors(prev => prev.map(s =>
        s.id === event.sensor_id ? { ...s, latest_value: event.value, latest_read_at: event.measured_at } : s
      ));
      setHistories(prev => {
        const curr = prev[event.sensor_id] || [];
        return {
          ...prev,
          [event.sensor_id]: [...curr.slice(-499), { value: event.value, measured_at: event.measured_at }],
        };
      });
    }
    if (event.type === 'alert.new') {
      setAlerts(prev => [
        { id: event.alert_id, type: event.alert_type, severity: event.severity,
          message: event.message, sensor_name: event.sensor_name,
          actuator_name: event.actuator_name, triggered_at: event.triggered_at,
          is_acknowledged: false },
        ...prev,
      ]);
    }
    if (event.type === 'actuator.updated') {
      setActuators(prev => prev.map(a =>
        a.id === event.actuator_id
          ? { ...a, status: event.status, last_triggered_at: event.last_triggered_at }
          : a
      ));
    }
  });

  // Build chart data from histories (merge all sensors onto a time axis)
  const chartData = useMemo(() => {
    const allReadings = [];
    Object.entries(histories).forEach(([sensorId, rList]) => {
      const sensor = sensors.find(s => s.id === sensorId);
      if (!sensor) return;
      // Only include sensors from current zone for the chart
      if (sensor.zone !== zone) return;
      (rList || []).forEach(r => {
        allReadings.push({ sensorType: sensor.type, value: parseFloat(r.value), time: r.measured_at, zone: sensor.zone });
      });
    });
    // Group by hour bucket
    const buckets = {};
    allReadings.forEach(({ sensorType, value, time }) => {
      const h = new Date(time).getHours();
      const key = `${h}h`;
      if (!buckets[key]) buckets[key] = { time: key };
      buckets[key][sensorType] = value;
    });
    return Object.values(buckets).sort((a, b) => parseInt(a.time) - parseInt(b.time));
  }, [histories, sensors, zone]);

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-900 tracking-tight">
            {zone === 'exterieur' ? 'Zone Extérieure' : 'Serre'}
          </h2>
          <p className="text-sm text-slate-600 mt-1">
            {zone === 'exterieur' ? 'Air libre - Irrigation seulement' : t('dashboard.subtitle')}
          </p>
        </div>
        <div className="hidden md:flex items-center gap-2">
          <div className="flex items-center gap-2 px-3 h-11 rounded-2xl bg-white/65 backdrop-blur-md border border-white/60 ring-1 ring-black/5">
            <Search size={16} className="text-slate-500" />
            <input
              className="bg-transparent outline-none text-sm text-slate-800 placeholder:text-slate-400 w-56"
              placeholder={t('dashboard.search')}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </div>
          <button
            type="button"
            onClick={() => {
              const query = searchQuery.trim();
              if (query) {
                navigate(`/monitoring?search=${encodeURIComponent(query)}`);
              } else {
                navigate('/monitoring');
              }
            }}
            className="h-11 px-4 rounded-2xl bg-emerald-600 text-white text-sm font-semibold shadow-sm hover:bg-emerald-700 transition-colors"
          >
            {t('dashboard.explore')}
          </button>
        </div>
      </div>

      {/* “Field” layout like the reference image */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-12">
          <div className="relative overflow-hidden rounded-[36px] border border-white/60 ring-1 ring-black/5 shadow-sm bg-white/45 backdrop-blur-md min-h-[520px]">
            <div
              className="absolute inset-0"
              style={{
                backgroundImage:
                  `linear-gradient(115deg, rgba(10,25,18,0.05), rgba(10,25,18,0.12)), url(${zone === 'serre' ? serreHeroBg : heroMap})`,
                backgroundSize: 'cover',
                backgroundPosition: 'center',
              }}
            />
            <div
              className="absolute inset-0 opacity-90"
              style={{
                backgroundImage:
                  'radial-gradient(900px 600px at 22% 18%, rgba(16,185,129,0.42), transparent 62%),' +
                  'radial-gradient(900px 650px at 78% 28%, rgba(34,197,94,0.28), transparent 58%),' +
                  'radial-gradient(900px 650px at 60% 92%, rgba(245,158,11,0.12), transparent 55%)',
              }}
            />

            {/* top-left: title */}
            <div className="relative p-6 lg:p-8">
              <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-6">
                <div className="flex items-center gap-3">
                  <span className="h-10 w-10 rounded-2xl bg-white/70 border border-white/60 ring-1 ring-black/5 flex items-center justify-center">
                    <Leaf className="text-emerald-700" size={18} />
                  </span>
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-xl font-extrabold text-white drop-shadow-sm">
                        {zone === 'exterieur' ? 'Zone Extérieure' : 'Serre'}
                      </h3>
                      <span className="text-[11px] font-bold text-white/75">{t('sensors.humidity').toUpperCase()}</span>
                    </div>
                    <div className="flex items-center gap-2 text-xs text-white/80 mt-1">
                      <MapPin size={14} />
                      <span>Harvesta</span>
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  {zone === 'exterieur' ? (
                    <Pill icon={Droplets} label={t('sensors.humidity')} value={loadingSensors ? t('app.loading') : (metrics.soilHumidity == null ? '—' : `${metrics.soilHumidity}%`)} />
                  ) : (
                    <>
                      <Pill icon={Thermometer} label={t('sensors.temperature')} value={loadingSensors ? t('app.loading') : (metrics.latestTemp == null ? '—' : `${metrics.latestTemp.toFixed(1)}°C`)} />
                      <Pill icon={Wind} label="CO₂" value={loadingSensors ? t('app.loading') : (metrics.latestCO2 == null ? '—' : `${Math.round(metrics.latestCO2)}`)} />
                      <Pill icon={Sun} label={t('sensors.luminosity')} value={(loadingSensors || loadingHistories) ? t('app.loading') : (metrics.latestSun == null ? '—' : `${metrics.latestSun}%`)} />
                    </>
                  )}
                </div>
              </div>

              {/* overlay row */}
              <div className="mt-7 grid grid-cols-12 gap-4 items-stretch">
                <div className="col-span-12 lg:col-span-4">
                  <div className="h-full rounded-[26px] bg-white/55 backdrop-blur-md border border-white/60 ring-1 ring-black/5 p-5 flex flex-col justify-between">
                    <Ring value={(loadingSensors || loadingThresholds) ? 0 : (zone === 'exterieur' ? metrics.soilHumidity : metrics.harvestRisk)} label={zone === 'exterieur' ? t('sensors.humidity') : t('dashboard.harvest')} sub={zone === 'exterieur' ? 'Humidité sol' : t('dashboard.risk')} />
                    <div className="mt-4 grid grid-cols-3 gap-2">
                      <button 
                        onClick={() => navigate('/control')}
                        className="h-10 rounded-2xl bg-white/70 border border-white/60 ring-1 ring-black/5 text-xs font-bold text-slate-900 hover:bg-white transition-colors flex items-center justify-center gap-1"
                      >
                        <Power size={14} /> {t('nav.control')}
                      </button>
                      <button 
                        onClick={() => navigate('/alerts')}
                        className="h-10 rounded-2xl bg-white/70 border border-white/60 ring-1 ring-black/5 text-xs font-bold text-slate-900 hover:bg-white transition-colors flex items-center justify-center gap-1"
                      >
                        <AlertTriangle size={14} /> {t('nav.alerts')}
                      </button>
                      <button 
                        onClick={() => navigate('/monitoring')}
                        className="h-10 rounded-2xl bg-emerald-600/90 border border-emerald-500/50 ring-1 ring-black/10 text-xs font-bold text-white hover:bg-emerald-700 transition-colors flex items-center justify-center gap-1"
                      >
                        <Search size={14} /> {t('nav.monitoring')}
                      </button>
                    </div>
                  </div>
                </div>

                {/* center: empty "map" interactions placeholder */}
<div className="hidden lg:block col-span-5">
  <div className="h-full rounded-[26px] bg-white/20 backdrop-blur-md border border-white/20 p-5 flex flex-col">
    <h4 className="text-white text-sm font-bold mb-4">{t('dashboard.fieldAnalytics')}</h4>

    <div className="h-[240px] flex-1 min-h-0">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={chartData}>
          <defs>
            <linearGradient id="fieldGraph" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#10b981" stopOpacity={0.35} />
              <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
            </linearGradient>
          </defs>

          <CartesianGrid
            strokeDasharray="3 3"
            vertical={false}
            stroke="rgba(255,255,255,0.12)"
          />

          <XAxis
            dataKey="time"
            tick={{ fontSize: 11, fill: '#fff' }}
            tickLine={false}
            axisLine={false}
          />

          <YAxis hide />

          <Tooltip
            contentStyle={{
              borderRadius: '12px',
              backgroundColor: 'rgba(255,255,255,0.85)',
              border: 'none',
              fontSize: '12px',
            }}
          />

          <Area
            type="monotone"
            dataKey="humidity"
            stroke="#10b981"
            strokeWidth={3}
            fill="url(#fieldGraph)"
            dot={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  </div>
</div>

                {/* right: farmer info card */}
                <div className="col-span-12 lg:col-span-3">
                  <div className="rounded-[26px] bg-white/55 backdrop-blur-md border border-white/60 ring-1 ring-black/5 p-5 h-full flex flex-col justify-between">
                    <div>
                      <p className="text-sm font-semibold text-slate-900">
                        {t('dashboard.idealConditions')}
                      </p>
                      <p className="text-xs text-slate-600 mt-2">
                        {t('dashboard.controlHint')}
                      </p>
                      <button
                        type="button"
                        onClick={() => navigate('/control')}
                        className="mt-4 h-10 px-4 rounded-2xl bg-emerald-600 text-white text-sm font-bold hover:bg-emerald-700 transition-colors"
                      >
                        {t('dashboard.seeDetails')}
                      </button>
                    </div>
                    <div className="mt-5 flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <div className="h-11 w-11 rounded-2xl bg-emerald-50 ring-1 ring-emerald-100 flex items-center justify-center text-emerald-800 font-extrabold">
                          AS
                        </div>
                        <div>
                          <div className="text-sm font-bold text-slate-900 leading-none">{t('dashboard.agronomist')}</div>
                          <div className="text-xs text-slate-500 mt-0.5">{t('dashboard.today')}</div>
                        </div>
                      </div>
                      <span className="h-9 w-9 rounded-2xl bg-white/70 border border-white/60 ring-1 ring-black/5 flex items-center justify-center">
                        <ChevronRight size={16} className="text-slate-600" />
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              {/* bottom: staggered widgets (different disposition, same theme) */}
              <div className="mt-7 grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
                {/* For exterieur: two balanced cards - humidity and water level */}
                {zone === 'exterieur' ? (
                  <>
                    <div className="lg:col-span-6">
                      <Card title="Estimation Récolte" className="h-full">
                        <div className="flex flex-col items-center justify-center h-full py-4">
                          <Ring value={loadingSensors ? 0 : (metrics.estimatedHarvest == null ? 0 : metrics.estimatedHarvest)} label="%" sub={loadingSensors ? t('app.loading') : 'Rendement estimé'} tone="emerald" />
                          <p className="text-sm text-slate-600 mt-3 text-center">
                            {metrics.soilHumidity == null
                              ? '—'
                              : metrics.soilHumidity < 30
                                ? 'Sol trop sec - Irrigation nécessaire'
                                : metrics.soilHumidity > 70
                                  ? 'Sol humide - Récolte à risque'
                                  : 'Conditions optimales pour la récolte'}
                          </p>
                        </div>
                      </Card>
                    </div>
                    <div className="lg:col-span-6">
                      <Card title={t('sensors.water_level')} className="h-full">
                        <div className="flex flex-col items-center justify-center h-full py-4">
                          <Ring value={loadingSensors ? 0 : (metrics.waterLevel == null ? 0 : metrics.waterLevel)} label="%" sub={loadingSensors ? t('app.loading') : 'Réservoir'} tone="amber" />
                          <p className="text-sm text-slate-600 mt-3 text-center">
                            {metrics.waterLevel == null
                              ? '—'
                              : metrics.waterLevel < 30
                                ? 'Niveau critique - Remplissage nécessaire'
                                : metrics.waterLevel > 80
                                  ? 'Réservoir plein'
                                  : 'Niveau normal'}
                          </p>
                        </div>
                      </Card>
                    </div>
                  </>
                ) : (
                  <div className="lg:col-span-5">
                    <Card title={t('dashboard.landCondition')} className="h-full">
                      <div className="grid grid-cols-3 gap-3">
                        <div className="rounded-2xl bg-white/70 border border-white/60 ring-1 ring-black/5 p-3 text-center">
                          <div className="text-lg font-extrabold text-slate-900">{loadingHistories ? '…' : formatSignedDelta(metrics.deltaMoist, 0)}</div>
                          <div className="text-[11px] font-semibold text-slate-500 mt-1">{t('dashboard.moist')}</div>
                        </div>
                        <div className="rounded-2xl bg-white/70 border border-white/60 ring-1 ring-black/5 p-3 text-center">
                          <div className="text-lg font-extrabold text-slate-900">{loadingHistories ? '…' : formatSignedDelta(metrics.deltaHeat, 1)}</div>
                          <div className="text-[11px] font-semibold text-slate-500 mt-1">{t('dashboard.heat')}</div>
                        </div>
                        <div className="rounded-2xl bg-white/70 border border-white/60 ring-1 ring-black/5 p-3 text-center">
                          <div className="text-lg font-extrabold text-slate-900">{loadingHistories ? '…' : formatSignedDelta(metrics.deltaCO2, 0)}</div>
                          <div className="text-[11px] font-semibold text-slate-500 mt-1">CO₂</div>
                        </div>
                      </div>
                      <div className="mt-4">
                        <Ring value={loadingSensors ? 0 : (metrics.waterLevel == null ? 0 : metrics.waterLevel)} label={t('sensors.water_level')} sub={loadingSensors ? t('app.loading') : t('dashboard.level')} tone="amber" />
                      </div>
                    </Card>
                  </div>
                )}

                <div className="lg:col-span-3">
                  <Card
                    title={t('dashboard.fieldWork')}
                    className="h-full"
                    action={null}
                  >
                    {loadingActuators ? (
                      <p className="text-sm text-slate-600">{t('dashboard.loadingActuators')}</p>
                    ) : actuators.length === 0 ? (
                      <p className="text-sm text-slate-600">{t('dashboard.noActuators')}</p>
                    ) : (
                      <div className="space-y-3">
                        {actuators
                          .filter(a => zone === 'exterieur' ? a.zone === 'exterieur' || a.type === 'refill_pump' : true)
                          .map((a) => {
                          const isOn = a.status === 'on';
                          return (
                            <div key={a.id} className="flex items-center justify-between gap-3">
                              <div className="min-w-0">
                                <div className="text-sm font-semibold text-slate-900 truncate">
                                  {t(`actuators.${a.type}`) || a.name}
                                  {a.type === 'pump' && (
                                    <span className="ml-1.5 text-[9px] px-1 py-0.5 rounded bg-slate-100 text-slate-600">
                                      {a.zone === 'exterieur' ? 'Ext.' : 'Serre'}
                                    </span>
                                  )}
                                </div>
                                <div className="text-[11px] text-slate-600 font-mono truncate">
                                  {a.type === 'pump' ? "Pompe d'irrigation" : a.type === 'refill_pump' ? 'Pompe de remplissage' : a.type}
                                  {a.last_triggered_at ? ` • ${formatTime(a.last_triggered_at, t)}` : ''}
                                </div>
                              </div>
                              <div className="text-right shrink-0">
                                <div className={`text-[11px] font-extrabold px-2 py-1 rounded-full ring-1 ring-black/5 ${isOn ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-700'}`}>
                                  {isOn ? t('dashboard.on') : t('dashboard.off')}
                                </div>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </Card>
                </div>

                <div className="lg:col-span-4">
                  <Card title={t('dashboard.devicesStatus')} className="h-full">
                    {loadingSensors ? (
                      <p className="text-sm text-slate-600">{t('dashboard.loadingDevices')}</p>
                    ) : sensors.length === 0 ? (
                      <p className="text-sm text-slate-600">{t('sensors.configuredNone')}</p>
                    ) : (
                      <div className="space-y-3">
                        {sensors
                          .filter(s => s.type !== 'water_level')
                          .filter(s => zone === 'exterieur' ? s.zone === 'exterieur' : s.zone !== 'exterieur')
                          .map((sensor) => {
                          const meta = SENSOR_META[sensor.type] || {};
                          const Icon = meta.icon;
                          return (
                            <div key={sensor.id} className="flex items-center justify-between gap-3">
                              <div className="flex items-center gap-2.5 min-w-0">
                                <span className="h-9 w-9 rounded-2xl bg-white/60 border border-white/60 ring-1 ring-black/5 flex items-center justify-center shrink-0">
                                  {Icon ? (
                                    <Icon size={16} style={{ color: meta.color }} />
                                  ) : (
                                    <Leaf size={16} className="text-emerald-700" />
                                  )}
                                </span>
                                <div className="min-w-0">
                                  <div className="flex items-center gap-2 min-w-0">
                                    <span className="text-sm font-semibold text-slate-900 truncate">
                                      {t(`sensors.${sensor.type}`) || sensor.name}
                                      {sensor.type === 'humidity' && (
                                        <span className="ml-1.5 text-[9px] px-1 py-0.5 rounded bg-slate-100 text-slate-600">
                                          {sensor.zone === 'exterieur' ? 'Ext.' : 'Serre'}
                                        </span>
                                      )}
                                    </span>
                                    <span className={`h-1.5 w-1.5 rounded-full ${sensor.is_active ? 'bg-emerald-400' : 'bg-rose-500'}`} />
                                  </div>
                                  <div className="text-[11px] text-slate-600 font-mono truncate">
                                    {sensor.type}
                                    {sensor.latest_read_at ? ` • ${formatTime(sensor.latest_read_at, t)}` : ''}
                                  </div>
                                </div>
                              </div>

                              <div className="text-right shrink-0">
                                <div className="text-sm font-extrabold text-slate-900">
                                  {formatValue(sensor.latest_value, sensor.unit, locale)}
                                </div>
                                <div className={`text-[11px] font-semibold ${sensor.is_active ? 'text-emerald-700' : 'text-rose-700'}`}>
                                  {sensor.is_active ? t('common.active') : t('common.inactive')}
                                </div>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </Card>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Sensor overview (harmonized cards) */}
      <div className="space-y-3">
        <div className="flex items-end justify-between gap-3">
          <div>
            <h3 className="text-sm font-extrabold text-slate-900 tracking-tight">{t('dashboard.sensorsOverview')}</h3>
            <p className="text-xs text-slate-600 mt-1">{t('dashboard.liveValues')}</p>
          </div>
          <button
            type="button"
            onClick={() => navigate('/monitoring')}
            className="h-10 px-4 rounded-2xl bg-white/65 backdrop-blur-md border border-white/60 ring-1 ring-black/5 text-slate-900 text-xs font-extrabold hover:bg-white transition-colors"
          >
            {t('dashboard.openMonitoring')}
          </button>
        </div>

        {loadingSensors ? (
          <div className="rounded-[26px] bg-white/65 backdrop-blur-md border border-white/60 ring-1 ring-black/5 p-6 text-sm text-slate-600">
            {t('common.loadingSensors')}
          </div>
        ) : sensors.length === 0 ? (
          <div className="rounded-[26px] bg-white/65 backdrop-blur-md border border-white/60 ring-1 ring-black/5 p-6 text-sm text-slate-600">
            {t('sensors.configuredNone')}
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-4">
            {sensors
              .filter(s => {
                // For exterieur zone: only show humidity sensor, NO water_level in sensor overview
                if (zone === 'exterieur') {
                  return s.type === 'humidity' && s.zone === 'exterieur';
                }
                // For serre zone: show all sensors except exterieur humidity and NO water_level in overview
                return s.zone !== 'exterieur' && s.type !== 'water_level';
              })
              .filter(s => {
                if (!searchQuery.trim()) return true;
                const query = searchQuery.toLowerCase();
                const nameMatch = s.name?.toLowerCase().includes(query);
                const typeMatch = s.type?.toLowerCase().includes(query);
                const translatedTypeMatch = t(`sensors.${s.type}`)?.toLowerCase().includes(query);
                return nameMatch || typeMatch || translatedTypeMatch;
              })
              .map((s) => (
                <SensorCard key={s.id} sensor={s} history={histories[s.id]} t={t} locale={locale} />
              ))}
          </div>
        )}
      </div>

    </div>
  );
}
