#ifndef POMPE_H
#define POMPE_H

#include <Arduino.h>

void gererPompe(int niveauPct, int solHum, bool& etatPompe, const Settings& cfg, int pin) {
  // NOTE: Water level check removed - pumps controlled ONLY by soil humidity
  // Logique d'arrosage basée uniquement sur l'humidité du sol
  bool besoinEau = (solHum < cfg.solHumMin); // Utilise le seuil de 35% fixé

  if (besoinEau && !etatPompe) {
    digitalWrite(pin, LOW);  // ON (active LOW relay)
    etatPompe = true;
    Serial.println(F("[POMPE] ACTIVEE : Sol sec"));
  } 
  else if (!besoinEau && etatPompe) {
    digitalWrite(pin, HIGH);  // OFF (active LOW relay)
    etatPompe = false;
    Serial.println(F("[POMPE] DESACTIVEE : Humidite suffisante"));
  }
}

#endif
