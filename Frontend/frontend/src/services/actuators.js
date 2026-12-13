import { get, post } from './api';

export const list    = (params = {}) => {
  const qs = new URLSearchParams(params).toString();
  return get(`/api/actuators/${qs ? '?' + qs : ''}`);
};
export const trigger = (actuatorId, action_type, notes = '') =>
  post(`/api/actuators/${actuatorId}/action/`, { action_type, notes });
export const setFanSpeed = (speed) =>
  post('/api/actuators/fan/speed/', { speed });
export const resumeAutoMode = () =>
  post('/api/actuators/auto/', {});
export const setActuatorMode = (target, mode, zone = 'serre') =>
  post('/api/actuators/mode/', { target, mode, zone });
