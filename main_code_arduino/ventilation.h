#ifndef VENTILATION_H
#define VENTILATION_H

#include <Arduino.h>

// Variable-speed fan control via a 2-pin motor driver (e.g. L298N / L9110 / DRV8871).
//   pinPwm = speed (PWM 0-255),  pinDir = direction (LOW = forward, kept LOW).
//
// Speed scales with how far temp/gas/humidity exceed their thresholds:
//   * exactly at the threshold            -> FAN_MIN_DUTY (just spinning)
//   * threshold + range -> FAN_MAX_DUTY (full speed)
//   * below all thresholds                -> 0 (off)
//
// Uses cfg.tempMax, cfg.gazMax, cfg.humAirMax
// Returns the duty applied (0..FAN_MAX_DUTY) so main.ino can use it.
inline int gererVentilation(float temp, int ppm, float humAir, const Settings& cfg,
                            int pinPwm, int pinDir) {
  // Normalise each "overshoot" to 0..1.
  float tempOver = 0.0f;
  if (!isnan(temp) && temp > cfg.tempMax) {
    tempOver = (temp - cfg.tempMax) / FAN_TEMP_RANGE;
  }
  
  float co2Over = 0.0f;
  if (ppm > cfg.gazMax) {
    co2Over = (float)(ppm - cfg.gazMax) / (float)FAN_CO2_RANGE;
  }
  
  float humOver = 0.0f;
  if (!isnan(humAir) && humAir > cfg.humAirMax) {
    humOver = (humAir - cfg.humAirMax) / (float)FAN_HUM_RANGE;
  }

  // Take the worst of the three; clamp to [0, 1].
  float over = tempOver;
  if (co2Over > over) over = co2Over;
  if (humOver > over) over = humOver;
  
  if (over > 1.0f) over = 1.0f;
  if (over < 0.0f) over = 0.0f;

  int duty = 0;
  if (over > 0.0f) {
    // Linear ramp from FAN_MIN_DUTY (just at threshold) to FAN_MAX_DUTY (way over).
    duty = FAN_MIN_DUTY + (int)((FAN_MAX_DUTY - FAN_MIN_DUTY) * over);
    if (duty > FAN_MAX_DUTY) duty = FAN_MAX_DUTY;
  }

  digitalWrite(pinDir, LOW);   // forward only
  analogWrite(pinPwm, duty);

  // Debug
  if (duty > 0) {
    Serial.print(F("[VENTILO] duty="));
    Serial.print(duty);
    Serial.print(F("/255 ("));
    Serial.print((duty * 100) / FAN_MAX_DUTY);
    Serial.print(F("%)"));
    if (temp > cfg.tempMax) { Serial.print(F(" Chaleur")); }
    if (ppm  > cfg.gazMax)  { Serial.print(F(" Gaz")); }
    if (humAir > cfg.humAirMax) { Serial.print(F(" HumAir")); }
    Serial.println();
  } else {
    Serial.println(F("[VENTILO] OFF"));
  }
  return duty;
}

#endif

