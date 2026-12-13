# Logique d'Automation AgriSmart

## Vue d'ensemble

Ce document explique clairement quand chaque actionneur (pompe, lumière, ventilateur) s'allume en mode automatique.

---

## 📊 Tableau de correspondance Capteurs ↔ Actionneurs

| Capteur | Type MQTT | Seuil MIN | Seuil MAX | Actionneur lié |
|---------|-----------|-----------|-----------|----------------|
| **Humidité Sol** | `humidity` | `min` (ex: 40%) | `max` (ex: 80%) | **POMPE** |
| **Humidité Air** | `air_humidity` | `min` (ex: 30%) | `max` (ex: 85%) | *Alerte seule* |
| **Température** | `temperature` | `min` (ex: 18°C) | `max` (ex: 29°C) | **VENTILATION** (si > max) |
| **CO₂** | `co2` | - | `max` (ex: 1000 ppm) | **VENTILATION** (si > max) |
| **Luminosité** | `luminosity` | `min` (ex: 20%) | - | **LUMIÈRE** (si < min) |
| **Niveau Eau** | `water_level` | `min` (ex: 10%) | `max` (ex: 95%) | *Alerte seule* |

---

## 🔧 Logique détaillée

### 1. POMPE 💧

**Quand s'allume:**
- Humidité du SOL (`humidity`) < `min_threshold`
- Exemple: Si seuil min = 40% et sol = 35% → **POMPE ON**

**Quand s'éteint:**
- Humidité du SOL revient au-dessus du seuil min
- Ou passage en mode manuel + commande OFF

**Important:**
- L'humidité AIR (`air_humidity`) ne contrôle PAS la pompe!
- Le niveau d'eau (`water_level`) est seulement pour alerter (pas assez d'eau dans le réservoir)

---

### 2. LUMIÈRE 💡

**Quand s'allume:**
- Luminosité (`luminosity`) < `min_threshold`
- Exemple: Si seuil min = 20% et luminosité = 15% → **LUMIÈRE ON**

**Quand s'éteint:**
- Luminosité remonte au-dessus du seuil min
- Ou passage en mode manuel + commande OFF

---

### 3. VENTILATION 🌀

**Quand s'allume:**
- Température (`temperature`) > `max_threshold`
- OU Humidité AIR (`air_humidity`) > `max_threshold`
- OU CO₂ (`co2`) > `max_threshold`

**Quand s'éteint:**
- Toutes les valeurs reviennent sous les seuils max
- Ou passage en mode manuel + commande OFF

---

## 📝 Exemples concrets

### Exemple 1: Arrosage automatique
```
Configuration:
  - Capteur sol: humidity = 35%
  - Threshold min: 40%
  
Résultat:
  → ALERTE: low_humidity
  → ACTION: Pompe ON (arroser jusqu'à dépassement 40%)
```

### Exemple 2: Éclairage automatique
```
Configuration:
  - Capteur: luminosity = 15%
  - Threshold min: 20%
  
Résultat:
  → ALERTE: low_luminosity
  → ACTION: Lumière ON (éclairer jusqu'à dépassement 20%)
```

### Exemple 3: Ventilation (température haute)
```
Configuration:
  - Capteur: temperature = 32°C
  - Threshold max: 29°C
  
Résultat:
  → ALERTE: high_temperature
  → ACTION: Ventilation ON (refroidir jusqu'à redescente sous 29°C)
```

### Exemple 4: Niveau d'eau bas (alerte seule)
```
Configuration:
  - Capteur: water_level = 5%
  - Threshold min: 10%
  
Résultat:
  → ALERTE: low_water_level
  → ACTION: Aucune (alerte admin pour remplir réservoir)
  → Note: La pompe ne s'arrête pas automatiquement (à gérer manuellement)
```

---

## 🔄 Topics MQTT

### Backend s'abonne à:
```
agrismart/readings/#
agrismart/status/#
```

### Firmware publie sur:
```
agrismart/readings/humidity        → {"value": 35.0, "device_id": "soil_01"}
agrismart/readings/air_humidity    → {"value": 75.0, "device_id": "air_01"}
agrismart/readings/temperature     → {"value": 25.5, "device_id": "temp_01"}
agrismart/readings/co2             → {"value": 800, "device_id": "co2_01"}
agrismart/readings/luminosity      → {"value": 45.0, "device_id": "lux_01"}
agrismart/readings/water_level     → {"value": 60.0, "device_id": "level_01"}
```

### Backend publie commandes:
```
agrismart/commands/actuator/pump       → {"command": "turn_on"}
agrismart/commands/actuator/pump       → {"command": "turn_off"}
agrismart/commands/actuator/light      → {"command": "turn_on"}
agrismart/commands/actuator/fan_speed   → {"speed": 75}
agrismart/commands/actuator/mode        → {"target": "pump", "mode": "manual"}
agrismart/commands/actuator/auto         → {}  (reset all to auto)
```

---

## 🎮 Modes de contrôle

### Mode AUTO (par défaut)
- Actionneurs contrôlés par les seuils des capteurs
- Alertes créées automatiquement
- Commandes MQTT envoyées par backend

### Mode MANUEL
- Actionneurs contrôlés par l'utilisateur via interface web
- Les alertes continuent d'être créées mais n'actionnent pas les actionneurs
- L'ESP32 doit écouter les commandes manuelles et les exécuter

### Switch Auto ↔ Manuel
```
API: POST /api/actuators/mode/
Body: {"target": "pump", "mode": "manual"}
→ Backend publie: agrismart/commands/actuator/mode
→ ESP32 reçoit et passe en mode manuel (ignore les seuils pour cette pompe)
```

---

## ⚠️ Points d'attention

1. **Water level ne contrôle pas la pompe** - C'est juste une alerte pour l'admin
2. **Air humidity ne contrôle pas la pompe** - C'est la ventilation qui réagit
3. **Un seul capteur par type** - Le backend prend le premier capteur actif trouvé
4. **Seuils par type, pas par capteur** - Tous les capteurs de température partagent les mêmes seuils
