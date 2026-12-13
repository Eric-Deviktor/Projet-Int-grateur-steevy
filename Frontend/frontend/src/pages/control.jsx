import { useState, useEffect, useCallback } from 'react';
import { Power, PowerOff, Settings2, Save, RotateCcw, Zap } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useApp } from '../context/AppContext';
import { useNavigate } from 'react-router-dom';
import { useToast } from '../context/ToastContext';
import { useI18n } from '../context/I18nContext';
import Card from '../components/common/card';
import PageScaffold from '../components/layout/PageScaffold';
import { useWebSocket } from '../hooks/useWebSocket';
import * as actuatorsApi  from '../services/actuators';
import * as thresholdsApi from '../services/thresholds';

function formatTime(iso, t) {
  if (!iso) return t('common.never');
  const diff = Math.floor((Date.now() - new Date(iso)) / 1000);
  if (diff < 60)   return t('time.secondsAgo', { value: diff });
  if (diff < 3600) return t('time.minutesAgo', { value: Math.floor(diff / 60) });
  return t('time.hoursAgo', { value: Math.floor(diff / 3600) });
}

export default function Control() {
  const navigate = useNavigate();
  const { user }  = useAuth();
  const { zone }  = useApp();
  const toast     = useToast();
  const { t } = useI18n();

  const [actuators,      setActuators]      = useState([]);
  const [thresholds,     setThresholds]     = useState([]);
  const [origThresholds, setOrigThresholds] = useState([]);
  const [loading,        setLoading]        = useState(true);
  const [toggling,       setToggling]       = useState(null);
  const [fanSpeed,       setFanSpeed]       = useState(50);
  const [savingFanSpeed, setSavingFanSpeed] = useState(false);
  const [resumingAuto,   setResumingAuto]   = useState(false);
  const [actuatorModes,  setActuatorModes]  = useState({});  // { [id]: 'auto'|'manual' }
  const [togglingMode,   setTogglingMode]   = useState(null);
  const [saving,         setSaving]         = useState(false);

  useEffect(() => { if (!user) navigate('/'); }, [user]);

  const load = useCallback(async () => {
    try {
      const [acts, thrs] = await Promise.all([
        actuatorsApi.list({ zone }),
        thresholdsApi.list(),
      ]);
      setActuators(acts);
      // Filter thresholds by zone:
      // - Serre: show all except water_level (light, co2, temp, humidity)
      // - Exterieur: only humidity (soil) for irrigation
      const filteredThrs = zone === 'serre'
        ? thrs.filter(t => t.sensor_type !== 'water_level')
        : thrs.filter(t => t.sensor_type === 'humidity');
      const mapped = filteredThrs.map(threshold => ({
        key:   threshold.sensor_type,
        label: t(`sensors.${threshold.sensor_type}`) || THRESHOLD_LABELS[threshold.sensor_type] || threshold.sensor_type,
        unit:  THRESHOLD_UNITS[threshold.sensor_type] || '',
        min:   threshold.min_value != null ? parseFloat(threshold.min_value) : 0,
        max:   threshold.max_value != null ? parseFloat(threshold.max_value) : 0,
      }));
      setThresholds(mapped);
      setOrigThresholds(mapped);
    } catch (err) {
      toast.error(err.message || t('control.loadError'));
    } finally { setLoading(false); }
  }, [t, zone]);

  useEffect(() => { load(); }, [load]);

  // Poll actuators every 3s as fallback if WebSocket misses updates
  useEffect(() => {
    const id = setInterval(() => {
      actuatorsApi.list({ zone }).then(setActuators).catch(() => {});
    }, 3000);
    return () => clearInterval(id);
  }, [zone]);

  useWebSocket((event) => {
    if (event.type === 'actuator.updated') {
      setActuators(prev => prev.map(a =>
        a.id === event.actuator_id
          ? { ...a, status: event.status, last_triggered_at: event.last_triggered_at }
          : a
      ));
    }
  });

  const toggleActuator = async (actuator) => {
    const action_type = actuator.status === 'on' ? 'turn_off' : 'turn_on';
    setToggling(actuator.id);
    try {
      const res = await actuatorsApi.trigger(actuator.id, action_type);
      setActuators(prev => prev.map(a => a.id === actuator.id ? res.actuator : a));
      toast.success(`${t(`actuators.${actuator.type}`) || actuator.name} ${action_type === 'turn_on' ? t('common.enabled').toLowerCase() : t('common.disabled').toLowerCase()}.`);
    } catch (err) {
      toast.error(err.message || t('control.actuatorError'));
    } finally {
      setToggling(null);
    }
  };

  const updateThreshold = (key, field, value) => {
    setThresholds(prev => prev.map(t => t.key === key ? { ...t, [field]: Number(value) } : t));
  };

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      await Promise.all(
        thresholds.map(t =>
          thresholdsApi.update(t.key, { min_value: t.min, max_value: t.max })
        )
      );
      setOrigThresholds(thresholds);
      toast.success(t('control.thresholdSuccess'));
    } catch (err) {
      toast.error(err.message || t('admin.updateError'));
    } finally {
      setSaving(false);
    }
  };

  const handleReset = () => setThresholds(origThresholds);

  return (
    <PageScaffold
      title={zone === 'exterieur' ? 'Contrôle - Extérieur' : t('control.title')}
      subtitle={zone === 'exterieur' ? 'Gestion de l\'irrigation extérieure' : t('control.subtitle')}
      icon={Settings2}
    >

      {loading && (
        <div className="flex items-center gap-2 text-sm text-slate-600">
          <span className="h-4 w-4 border-2 border-emerald-600 border-t-transparent rounded-full animate-spin" />
          {t('common.loadingActuatorsThresholds')}
        </div>
      )}

      {/* Actuators */}
      <Card title={t('control.actuatorsManual')} icon={Zap}>
        {actuators.length === 0 ? (
          <p className="text-sm text-slate-600">{t('control.noActuators')}</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {actuators
              .filter(a => !(zone === 'serre' && a.type === 'refill_pump'))  // Hide refill pump for serre zone
              .map(a => (
              <div
                key={a.id}
                className={[
                  'rounded-[22px] p-4 transition-shadow',
                  'bg-white/70 backdrop-blur-md border border-white/60 ring-1 ring-black/5',
                  'hover:shadow-md',
                ].join(' ')}
              >
                <div className="flex items-start justify-between mb-4">
                  <div>
                    <p className="text-sm font-semibold text-slate-900">
                      {t(`actuators.${a.type}`) || a.name}
                      {(a.type === 'pump' || a.type === 'refill_pump') && (
                        <span className="ml-1.5 text-[9px] px-1 py-0.5 rounded bg-slate-100 text-slate-600">
                          {a.zone === 'exterieur' ? 'Ext.' : 'Serre'}
                        </span>
                      )}
                    </p>
                    <p className="text-xs text-slate-600 mt-0.5">
                      {a.type === 'pump' ? "Pompe d'irrigation" : a.type === 'refill_pump' ? 'Pompe de remplissage' : a.type}
                    </p>
                  </div>
                  <span
                    className={[
                      'text-[11px] font-extrabold px-2.5 py-1 rounded-full ring-1 uppercase tracking-wide',
                      a.status === 'on'
                        ? 'bg-emerald-100 text-emerald-700 ring-emerald-200'
                        : 'bg-slate-200 text-slate-600 ring-slate-300',
                    ].join(' ')}
                  >
                    {a.status === 'on' ? t('common.active').toUpperCase() : t('common.inactive').toUpperCase()}
                  </span>
                </div>
                <p className="text-[12px] text-slate-600 mb-3">
                  {t('control.lastTrigger')}: <span className="font-semibold">{formatTime(a.last_triggered_at, t)}</span>
                </p>
                <button type="button"
                  disabled={toggling === a.id}
                  onClick={() => toggleActuator(a)}
                  className={[
                    'w-full flex items-center justify-center gap-2 h-11 rounded-2xl text-sm font-semibold',
                    'transition-all active:scale-[0.99] disabled:opacity-60',
                    a.status === 'on'
                      ? 'bg-rose-600 text-white hover:bg-rose-700 shadow-sm'
                      : 'bg-emerald-600 text-white hover:bg-emerald-700 shadow-sm',
                  ].join(' ')}
                >
                  {toggling === a.id ? (
                    <span className="h-4 w-4 border-2 border-current border-t-transparent rounded-full animate-spin" />
                  ) : a.status === 'on' ? (
                    <><PowerOff size={14} /> {t('control.deactivate')}</>
                  ) : (
                    <><Power size={14} /> {t('control.activate')}</>
                  )}
                </button>

                {/* Mode toggle: AUTO / MANUAL */}
                <div className="mt-3 flex items-center justify-between">
                  <span className="text-xs font-medium text-slate-600">{t('control.control')}:</span>
                  <button
                    type="button"
                    disabled={togglingMode === a.id}
                    onClick={async () => {
                      const typeMap = { 'ventilation': 'fan', 'lighting': 'light', 'pump': 'pump', 'refill_pump': 'pump' };
                      const target = typeMap[a.type] || a.type;
                      const currentMode = actuatorModes[a.id] || 'auto';
                      const newMode = currentMode === 'auto' ? 'manual' : 'auto';
                      setTogglingMode(a.id);
                      try {
                        await actuatorsApi.setActuatorMode(target, newMode, a.zone || zone);
                        setActuatorModes(prev => ({ ...prev, [a.id]: newMode }));
                        toast.success(`${t(`actuators.${a.type}`) || a.name}: mode ${newMode.toUpperCase()}`);
                      } catch (err) {
                        toast.error(err.message || t('control.modeError'));
                      } finally {
                        setTogglingMode(null);
                      }
                    }}
                    className={[
                      'px-3 py-1.5 rounded-lg text-[11px] font-bold transition-colors',
                      (actuatorModes[a.id] || 'auto') === 'auto'
                        ? 'bg-emerald-100 text-emerald-700 hover:bg-emerald-200'
                        : 'bg-amber-100 text-amber-700 hover:bg-amber-200',
                    ].join(' ')}
                  >
                    {togglingMode === a.id ? '...' : (actuatorModes[a.id] || 'AUTO').toUpperCase()}
                  </button>
                </div>

                {/* Fan speed slider for ventilation actuator - hidden for exterieur */}
                {a.type === 'ventilation' && zone !== 'exterieur' && (
                  <div className="mt-4 pt-4 border-t border-slate-200">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-xs font-medium text-slate-600">{t('control.fanPower')}</span>
                      <span className="text-xs font-bold text-emerald-600">{fanSpeed}%</span>
                    </div>
                    <input
                      type="range"
                      min="0"
                      max="100"
                      value={fanSpeed}
                      onChange={(e) => setFanSpeed(Number(e.target.value))}
                      className="w-full h-2 bg-slate-200 rounded-lg appearance-none cursor-pointer accent-emerald-600"
                    />
                    <div className="flex justify-between mt-2">
                      <span className="text-[10px] text-slate-400">0%</span>
                      <span className="text-[10px] text-slate-400">50%</span>
                      <span className="text-[10px] text-slate-400">100%</span>
                    </div>
                    <button
                      type="button"
                      disabled={savingFanSpeed}
                      onClick={async () => {
                        setSavingFanSpeed(true);
                        try {
                          await actuatorsApi.setFanSpeed(fanSpeed);
                          toast.success(t('control.speedSet', { value: fanSpeed }));
                        } catch (err) {
                          toast.error(err.message || t('control.speedError'));
                        } finally {
                          setSavingFanSpeed(false);
                        }
                      }}
                      className="w-full mt-3 h-9 bg-slate-800 text-white rounded-xl text-xs font-semibold hover:bg-slate-900 transition-colors disabled:opacity-60"
                    >
                      {savingFanSpeed ? t('control.sending') : t('control.applySpeed')}
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Resume auto mode button */}
        <div className="mt-4 flex justify-end">
          <button
            type="button"
            disabled={resumingAuto}
            onClick={async () => {
              setResumingAuto(true);
              try {
                await actuatorsApi.resumeAutoMode();
                // Reset all local mode states to auto
                setActuatorModes({});
                toast.success(t('control.autoModeResumed'));
              } catch (err) {
                toast.error(err.message || t('control.autoModeError'));
              } finally {
                setResumingAuto(false);
              }
            }}
            className="flex items-center gap-2 px-4 h-10 bg-slate-700 text-white rounded-xl text-sm font-semibold hover:bg-slate-800 transition-colors disabled:opacity-60"
          >
            {resumingAuto ? (
              <span className="h-4 w-4 border-2 border-current border-t-transparent rounded-full animate-spin" />
            ) : (
              <><Settings2 size={14} /> {t('control.autoMode')}</>
            )}
          </button>
        </div>
      </Card>

      {/* Thresholds */}
      <Card title={t('control.automationThresholds')} icon={Settings2}>
        {thresholds.length === 0 ? (
          <p className="text-sm text-slate-600">{t('control.noThresholds')}</p>
        ) : (
          <form onSubmit={handleSave} className="overflow-x-auto">
            <div className="min-w-[480px]">
              <div className="grid grid-cols-[1fr_80px_80px_60px_90px] sm:grid-cols-[1fr_100px_100px_70px_100px] gap-2 sm:gap-3 px-1 mb-2">
                <span className="text-[11px] font-bold text-slate-700 uppercase tracking-wider">{t('sensors.sensor')}</span>
                <span className="text-[11px] font-bold text-slate-700 uppercase tracking-wider text-center">Min</span>
                <span className="text-[11px] font-bold text-slate-700 uppercase tracking-wider text-center">Max</span>
                <span className="text-[11px] font-bold text-slate-700 uppercase tracking-wider text-center">{t('control.unit')}</span>
                <span className="text-[11px] font-bold text-slate-700 uppercase tracking-wider text-center">{t('history.actuator')}</span>
              </div>
              <div className="space-y-2">
                {thresholds.map(threshold => (
                  <div
                    key={threshold.key}
                    className="grid grid-cols-[1fr_80px_80px_60px_90px] sm:grid-cols-[1fr_100px_100px_70px_100px] gap-2 sm:gap-3 items-center bg-white/70 backdrop-blur-md border border-white/60 ring-1 ring-black/5 rounded-[18px] px-2 sm:px-3 py-2 sm:py-3"
                  >
                    <div className="flex flex-col min-w-0">
                      <span className="text-xs sm:text-sm font-semibold text-slate-900 truncate">{threshold.label}</span>
                      <span className="text-[10px] text-slate-500">{threshold.key}</span>
                    </div>
                    <input type="number" value={threshold.min} onChange={e => updateThreshold(threshold.key, 'min', e.target.value)}
                      className="w-full border border-white/60 bg-white/75 rounded-xl sm:rounded-2xl px-2 sm:px-3 py-1.5 sm:py-2 text-xs sm:text-sm text-center text-slate-900 ring-1 ring-black/5 focus:ring-2 focus:ring-emerald-400/60 outline-none transition-all" />
                    <input type="number" value={threshold.max} onChange={e => updateThreshold(threshold.key, 'max', e.target.value)}
                      className="w-full border border-white/60 bg-white/75 rounded-xl sm:rounded-2xl px-2 sm:px-3 py-1.5 sm:py-2 text-xs sm:text-sm text-center text-slate-900 ring-1 ring-black/5 focus:ring-2 focus:ring-emerald-400/60 outline-none transition-all" />
                    <span className="text-xs text-slate-600 text-center font-mono">{threshold.unit}</span>
                    <span className="text-[11px] text-emerald-700 text-center font-medium">
                      {t(THRESHOLD_ACTUATOR_KEYS[threshold.key] || '') || '—'}
                    </span>
                  </div>
                ))}
              </div>
            </div>
            <div className="flex flex-col sm:flex-row gap-3 mt-5">
              <button type="submit" disabled={saving}
                className="inline-flex items-center gap-2 h-11 px-5 bg-emerald-600 text-white rounded-2xl text-sm font-semibold hover:bg-emerald-700 transition-colors shadow-sm disabled:opacity-60">
                {saving
                  ? <span className="h-4 w-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  : <Save size={14} />
                }
                {t('common.save')}
              </button>
              <button type="button" onClick={handleReset}
                className="inline-flex items-center gap-2 h-11 px-5 bg-white/70 backdrop-blur-md border border-white/60 ring-1 ring-black/5 text-slate-900 rounded-2xl text-sm font-semibold hover:bg-white transition-colors">
                <RotateCcw size={14} />
                {t('control.reset')}
              </button>
            </div>
          </form>
        )}
      </Card>
    </PageScaffold>
  );
}

// Maps sensor_type to human-readable label.
// Note: keep DB keys (temperature, co2, etc.) unchanged — only labels change.
const THRESHOLD_LABELS = {
  temperature:  'Température',
  humidity:     'Humidité Sol',
  air_humidity: 'Humidité Air',
  co2:          'Gaz (MQ2)',     // MQ2 sensor detects gas/smoke/CO
  luminosity:   'Luminosité',
  water_level:  'Niveau Eau',
};

// Which actuator is auto-controlled by each sensor threshold (shown as hint).
const THRESHOLD_ACTUATOR = {
  temperature:  'Ventilateur',  // fan speed scales with temp overshoot
  co2:          'Ventilateur',  // fan speed scales with gas overshoot
  humidity:     'Pompe',         // pump based on soil moisture
  air_humidity: null,            // air humidity just for monitoring
  luminosity:   'Lumière LED',
};

const THRESHOLD_ACTUATOR_KEYS = {
  temperature:  'actuators.fan',
  co2:          'actuators.fan',
  humidity:     'actuators.pump',
  air_humidity: null,
  luminosity:   'actuators.ledLight',
};

const THRESHOLD_UNITS = {
  temperature:  '°C',
  humidity:     '%',
  air_humidity: '%',
  co2:          'ppm',
  luminosity:   'lx',
  water_level:  '%',
};
