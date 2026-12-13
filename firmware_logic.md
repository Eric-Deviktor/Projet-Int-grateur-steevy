# Logique de Contrôle & Firmware - AgriSmart

## 1. Conditions d'Allumage de la Pompe

### Seuil d'Humidité du Sol
La pompe se déclenche automatiquement quand l'**humidité du sol** (`humidity`) descend **sous le seuil minimum** défini dans `Thresholds`.

| Capteur | Actionneur | Condition de déclenchement |
|---------|-----------|---------------------------|
| `humidity` (Humidité sol) | **Pompe** (`pump`) | Si `valeur < min_threshold` → Pompe ON |
| `temperature` (Température) | Ventilateur (`fan`) | Si `valeur > max_threshold` → Fan ON |
| `co2` (CO2/Gaz) | Ventilateur (`fan`) | Si `valeur > max_threshold` → Fan ON |
| `luminosity` (Luminosité) | Lumière LED (`light`) | Si `valeur < min_threshold` → Light ON |
| `air_humidity` (Humidité air) | — | Monitoring uniquement, pas d'actionneur |

### Exemple concret
```
Seuil humidité: min = 40%, max = 80%
Lecture capteur: 35% → ALERTE LOW_HUMIDITY → Pompe s'allume
Lecture capteur: 85% → ALERTE HIGH (pas d'actionneur)
```

---

## 2. Mécanisme de Détection Capteur Défectueux

### Problème actuel
Le système ne détecte pas si un capteur est :
- ❌ Débranché physiquement
- ❌ En panne (valeurs aberrantes)
- ❌ Hors ligne depuis longtemps

### Solution proposée : Heartbeat + Validation

#### A. Heartbeat MQTT (Firmware ESP32)
Chaque capteur doit envoyer un message `status` régulièrement :

```cpp
// === FICHIER: firmware/sensor_node.ino ===

// Configuration
const char* SENSOR_TYPE = "humidity";  // ou "temperature", "co2", etc.
const unsigned long HEARTBEAT_INTERVAL = 30000; // 30 secondes
const unsigned long READING_INTERVAL = 5000;    // 5 secondes

unsigned long lastHeartbeat = 0;
unsigned long lastReading = 0;

// ... setup() et connexion MQTT ...

void loop() {
    unsigned long now = millis();
    
    // 1. Envoi des lectures régulières
    if (now - lastReading >= READING_INTERVAL) {
        lastReading = now;
        
        float value = readSensor();
        
        // Validation des valeurs
        if (isnan(value)) {
            // Capteur défectueux !
            publishStatus("error", "sensor_read_failure");
        } else if (value < MIN_VALID_VALUE || value > MAX_VALID_VALUE) {
            // Valeur hors plage plausible
            publishStatus("error", "out_of_range");
        } else {
            // Valeur OK
            publishReading(value);
            publishStatus("online");
        }
    }
    
    // 2. Heartbeat périodique
    if (now - lastHeartbeat >= HEARTBEAT_INTERVAL) {
        lastHeartbeat = now;
        publishStatus("online");
    }
    
    mqttClient.loop();
}

void publishReading(float value) {
    String topic = String("agrismart/readings/") + SENSOR_TYPE;
    String payload = "{\"value\":" + String(value, 2) + "}";
    mqttClient.publish(topic.c_str(), payload.c_str());
}

void publishStatus(const char* status, const char* reason = nullptr) {
    String topic = String("agrismart/status/") + SENSOR_TYPE;
    String payload = String("\"") + status + "\"";
    if (reason) {
        payload = "{\"status\":\"" + String(status) + "\",\"reason\":\"" + reason + "\"}";
    }
    mqttClient.publish(topic.c_str(), payload.c_str());
}
```

#### B. Backend - Détection Timeout
Dans `apps/iot/handler.py`, ajouter une tâche périodique qui vérifie les capteurs silencieux :

```python
# === FICHIER: Backend/apps/iot/monitor.py ===

from django.utils import timezone
from datetime import timedelta
from apps.sensors.models import Sensor, SensorStatusLog
from apps.alerts.models import Alert
from apps.iot.email import notify_sensor_offline

SILENCE_TIMEOUT = timedelta(minutes=5)  # 5 min sans nouvelles = problème


def check_silent_sensors():
    """Vérifie les capteurs qui n'ont pas envoyé de données récentes."""
    now = timezone.now()
    
    for sensor in Sensor.objects.filter(is_active=True):
        # Dernière lecture
        last_reading = sensor.readings.first()
        last_time = last_reading.measured_at if last_reading else sensor.created_at
        
        # Si silence prolongé
        if now - last_time > SILENCE_TIMEOUT:
            # Marquer hors ligne
            sensor.is_active = False
            sensor.save(update_fields=['is_active'])
            
            # Créer alerte
            Alert.objects.create(
                sensor=sensor,
                type=Alert.Type.SENSOR_FAILURE,
                severity=Alert.Severity.HIGH,
                message=f"Capteur {sensor.name} ne répond plus depuis {SILENCE_TIMEOUT}"
            )
            
            # Notifier
            notify_sensor_offline(sensor, 'silent_timeout')
            
            # Log
            SensorStatusLog.objects.create(
                sensor=sensor,
                status='offline',
                reason=f'No data for {now - last_time}'
            )
```

#### C. Détection Valeurs Aberrantes
```python
# Dans le handler de lecture

def validate_reading(sensor_type: str, value: float) -> tuple[bool, str]:
    """Valide si la lecture est plausible."""
    
    RANGES = {
        'humidity': (0, 100),        # %
        'temperature': (-40, 80),    # °C
        'air_humidity': (0, 100),    # %
        'co2': (0, 10000),           # ppm
        'luminosity': (0, 100000),   # lux
        'water_level': (0, 100),     # %
    }
    
    min_val, max_val = RANGES.get(sensor_type, (float('-inf'), float('inf')))
    
    if value < min_val or value > max_val:
        return False, f"Value {value} out of range [{min_val}, {max_val}]"
    
    # Détection de valeurs "stuck" (capteur bloqué sur une valeur)
    recent_readings = SensorReading.objects.filter(
        sensor__type=sensor_type,
        measured_at__gte=timezone.now() - timedelta(hours=1)
    ).values_list('value', flat=True)
    
    if len(recent_readings) >= 10:
        all_same = all(abs(r - value) < 0.01 for r in recent_readings[-10:])
        if all_same:
            return False, "Sensor appears stuck (same value for 10+ readings)"
    
    return True, "OK"
```

---

## 3. Table Récapitulative des États

| État Capteur | Détection | Action | LED/Indicateur |
|--------------|-----------|--------|----------------|
| 🟢 **Online** | Heartbeat OK, valeurs normales | Fonctionnement normal | Verte |
| 🟡 **Warning** | Valeurs proches seuils | Alerte basse | Jaune |
| 🔴 **Offline** | Pas de heartbeat depuis 5min | Alerte haute + email | Rouge clignotante |
| ⚫ **Error** | Valeurs aberrantes ou "stuck" | Désactivation auto + alerte | Rouge fixe |
| 🔵 **Maintenance** | Mode manuel activé par admin | Pas d'actions auto | Bleue |

---

## 4. Flux Complet avec Détection

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│   ESP32     │    │    MQTT     │    │   Backend   │    │   Action    │
│  (Capteur)  │───▶│   Broker    │───▶│   Handler   │───▶│  (Pompe)    │
└─────────────┘    └─────────────┘    └─────────────┘    └─────────────┘
       │
       │ 1. Publie "status:online" toutes les 30s
       │ 2. Publie "readings/humidity" toutes les 5s
       │
       │ Si ❌ pas de réponse depuis 5min:
       │    → Backend marque "offline"
       │    → Alerte "SENSOR_FAILURE"
       │
       │ Si ❌ valeur aberrante (ex: -999°C):
       │    → Rejet immédiat
       │    → Alerte "SENSOR_FAILURE"
       │
       │ Si ✅ valeur OK mais < seuil:
       │    → DB Trigger crée alerte "LOW_HUMIDITY"
       │    → Alerte liée à la pompe
       │    → Commande MQTT "pump/turn_on"
```

---

## 5. Configuration des Seuils (Frontend)

```javascript
// Dans control.jsx - THRESHOLD_ACTUATOR_KEYS
const THRESHOLD_ACTUATOR_KEYS = {
  temperature:  'actuators.fan',      // Ventilateur si trop chaud
  co2:          'actuators.fan',      // Ventilateur si CO2 élevé
  humidity:     'actuators.pump',     // POMPE si sol sec !!!
  air_humidity: null,                  // Pas d'action
  luminosity:   'actuators.ledLight', // Lumière si obscurité
};
```

**Pour la pompe spécifiquement :**
- Seuil défini dans la page "Contrôle" → "Seuils d'automatisation"
- Min = humidité en dessous de laquelle la pompe s'allume
- Max = humidité au-dessus de laquelle la pompe s'éteint (optionnel)

---

## 6. Points d'Attention

⚠️ **Cas particuliers à gérer :**

1. **Capteur débranché pendant fonctionnement**
   - Dernière valeur conservée → risque de faux positif
   - Solution : Timeout de 5min sans nouvelles

2. **Capteur retourne toujours 0 ou valeur fixe**
   - Détection "stuck sensor" après 10 lectures identiques

3. **Connexion MQTT instable**
   - Buffer côté ESP32 + retry avec backoff exponentiel

4. **Mode manuel vs Auto**
   - Si mode manuel : ignorer les seuils, attendre commande utilisateur
   - Si mode auto : appliquer les règles ci-dessus
