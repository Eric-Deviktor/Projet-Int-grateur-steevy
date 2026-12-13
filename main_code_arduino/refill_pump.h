#ifndef REFILL_PUMP_H
#define REFILL_PUMP_H

#include <Arduino.h>

// Refill pump control
// This pump is used to refill the reservoir from an external water source
// when the water level is below the minimum threshold

bool refillPumpActive = false;

void setRefillPump(bool on, int pin) {
  digitalWrite(pin, on ? LOW : HIGH);  // Active LOW relay
  refillPumpActive = on;
  if (on) {
    Serial.println(F("[REFILL] Pompe de remplissage ACTIVEE"));
  } else {
    Serial.println(F("[REFILL] Pompe de remplissage DESACTIVEE"));
  }
}

void gererPompeRemplissage(int niveauPct, bool& etatPompe, const Settings& cfg, int pin) {
  // Activate refill pump when water level is below 20% (fixed threshold)
  bool needRefill = (niveauPct < 20);
  
  if (needRefill && !etatPompe) {
    digitalWrite(pin, LOW);  // ON (active LOW relay)
    etatPompe = true;
    Serial.println(F("[REFILL] Remplissage en cours... (niveau < 20%)"));
  } 
  else if (!needRefill && etatPompe) {
    digitalWrite(pin, HIGH);  // OFF (active LOW relay)
    etatPompe = false;
    Serial.println(F("[REFILL] Reservoir plein - Arret remplissage"));
  }
}

#endif
