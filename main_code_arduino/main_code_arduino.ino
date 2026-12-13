#include <DHT.h>
#include <EEPROM.h>

#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include "secrets.h"

// Topic on which the backend publishes the current thresholds (retained).
// Must match settings.MQTT_TOPIC_PREFIX (default "agrismart") + "/config/thresholds".
static const char* MQTT_TOPIC_CONFIG = "agrismart/config/thresholds";

// Topic to receive manual actuator commands from the Control page.
// The ESP32 subscribes to: agrismart/commands/actuator/+
// and dispatches to fan/light/pump handlers.
static const char* MQTT_TOPIC_CMD_FAN  = "agrismart/commands/actuator/fan";
static const char* MQTT_TOPIC_CMD_LIGHT= "agrismart/commands/actuator/light";
static const char* MQTT_TOPIC_CMD_PUMP = "agrismart/commands/actuator/pump";
static const char* MQTT_TOPIC_CMD_REFILL_PUMP = "agrismart/commands/actuator/refill_pump";
static const char* MQTT_TOPIC_CMD_FAN_SPEED = "agrismart/commands/actuator/fan_speed";
static const char* MQTT_TOPIC_CMD_MODE = "agrismart/commands/actuator/mode";  // Set mode: auto/manual

// Manual override flags: when true, auto-threshold control is ignored.
volatile bool fanManualOverride   = false;
volatile bool lightManualOverride   = false;
volatile bool pumpSerreManualOverride    = false;
volatile bool pumpExterieurManualOverride = false;
volatile bool pumpRefillManualOverride   = false;

// Pin mapping - Zone Serre (Greenhouse)
#define PIN_LDR           34
#define PIN_DHT            4
#define PIN_TRIG          12
#define PIN_ECHO          13
#define PIN_POMPE_SERRE   33  // Pump for greenhouse zone
// Fan motor driver (e.g. L298N / L9110 / DRV8871).
//   PIN_VENTILO_PWM = speed (PWM, 0-255)
//   PIN_VENTILO_DIR = direction (LOW = forward, kept LOW since we only blow out)
#define PIN_VENTILO_PWM    5
#define PIN_VENTILO_DIR   18
#define PIN_LED            2
#define PIN_SOL_HUM_SERRE 35  // Soil humidity sensor for greenhouse
#define PIN_GAZ           32

// Pin mapping - Zone Extérieur (Outdoor) - NEW
#define PIN_POMPE_EXTERIEUR  27  // Pump for outdoor zone (NEW PIN)
#define PIN_SOL_HUM_EXTERIEUR 36  // Soil humidity sensor for outdoor (GPIO 36 / A0)

// Pin mapping - Refill Pump (for reservoir)
#define PIN_POMPE_REFILL    14  // Refill pump for reservoir (NEW PIN)

// Fan PWM tuning. FAN_MIN_DUTY is the minimum duty that actually makes the
// motor spin (kickstart against friction). Below that, fan stays OFF.
#define FAN_MIN_DUTY      80    // ~31% — adjust to your motor
#define FAN_MAX_DUTY     255    // 100%
// How far past the threshold counts as "full speed".
#define FAN_TEMP_RANGE   5.0f   // tempMax + 5°C → full speed
#define FAN_CO2_RANGE    500    // gazMax + 500 ppm → full speed
#define FAN_HUM_RANGE    20     // humAirMax + 20% → full speed

#define TYPE_DHT      DHT11
#define EEPROM_SIZE   512

struct Settings {
  float tempMax;        // 30.0 °C
  float tempChaud;    
  float tempFroid;
  int   solHumMin;      // 35 %
  int   gazMax;         // 1000 PPM
  int   humAirMax;      // 70 % - air humidity threshold for fan
  int   ldrMinLux;      // 300 Lux
  int   niveauEauMin;   // 20 %
  float reservoirHauteur; 
  float reservoirOffset;
};

Settings config;
#include "ldr.h"
#include "ultrasonic.h"
#include "dht11.h"
#include "soil.h"
#include "gas.h"
#include "pompe.h"
#include "refill_pump.h"
#include "ventilation.h"
#include "lumiere.h"
#include "lcd.h"

DHT dht(PIN_DHT, TYPE_DHT);
bool pompeSerreActive = false;
bool pompeExterieurActive = false;
bool pompeRefillActive = false;
const unsigned long PERIODE_MS = 3000UL;  // 3 seconds

// Credentials & broker host live in secrets.h (gitignored).
// Edit secrets.h or copy secrets.example.h -> secrets.h and adjust.
static const char* kWifiSsid     = WIFI_SSID;
static const char* kWifiPassword = WIFI_PASSWORD;
static const char* kMqttHost     = MQTT_HOST;
static const uint16_t kMqttPort  = MQTT_PORT;
static const char* kMqttClientId = MQTT_CLIENT_ID;

WiFiClient wifiClient;
PubSubClient mqttClient(wifiClient);

void setup() {
  Serial.begin(115200);
  initialiserLCD();  // Initialize LCD early to show startup info
  dht.begin();
  EEPROM.begin(EEPROM_SIZE);
  pinMode(PIN_POMPE_SERRE, OUTPUT);
  pinMode(PIN_POMPE_EXTERIEUR, OUTPUT);
  pinMode(PIN_POMPE_REFILL, OUTPUT);
  pinMode(PIN_VENTILO_PWM, OUTPUT);
  pinMode(PIN_VENTILO_DIR, OUTPUT);
  pinMode(PIN_LED, OUTPUT);
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);

  digitalWrite(PIN_POMPE_SERRE, HIGH);  // Pumps OFF (active LOW relay)
  digitalWrite(PIN_POMPE_EXTERIEUR, HIGH);  // Pumps OFF (active LOW relay)
  digitalWrite(PIN_POMPE_REFILL, HIGH);  // Pump OFF (active LOW relay)
  digitalWrite(PIN_VENTILO_DIR, LOW);   // forward
  analogWrite(PIN_VENTILO_PWM, 0);      // off
  digitalWrite(PIN_LED, LOW);

  chargerParam();

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print(F("WiFi: connecting to "));
  Serial.println(WIFI_SSID);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print('.');
  }
  Serial.println();
  Serial.print(F("WiFi: connected, IP="));
  Serial.println(WiFi.localIP());

  // Larger buffer so retained config JSON fits. PubSubClient default is 256 bytes.
  mqttClient.setBufferSize(1024);
  mqttClient.setServer(MQTT_HOST, MQTT_PORT);
  mqttClient.setCallback(onMqttMessage);
  Serial.print(F("MQTT: broker="));
  Serial.print(MQTT_HOST);
  Serial.print(F(":"));
  Serial.println(MQTT_PORT);
}

void loop() {
  static unsigned long dernierCycle = 0;

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println(F("WiFi: disconnected, reconnecting..."));
    WiFi.disconnect();
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    unsigned long start = millis();
    while (WiFi.status() != WL_CONNECTED && millis() - start < 15000UL) {
      delay(500);
      Serial.print('.');
    }
    Serial.println();
    if (WiFi.status() == WL_CONNECTED) {
      Serial.print(F("WiFi: reconnected, IP="));
      Serial.println(WiFi.localIP());
    } else {
      Serial.println(F("WiFi: reconnect failed"));
    }
  }

  if (WiFi.status() == WL_CONNECTED && !mqttClient.connected()) {
    Serial.println(F("MQTT: connecting..."));
    if (mqttClient.connect(MQTT_CLIENT_ID)) {
      Serial.println(F("MQTT: connected"));
      // Subscribe to the retained config topic. The broker will re-send the last
      // retained payload immediately, so thresholds are applied even after reboot.
      bool ok1 = mqttClient.subscribe(MQTT_TOPIC_CONFIG, 1);
      Serial.print(F("MQTT: subscribed config: ")); Serial.println(ok1 ? "OK" : "FAIL");

      // Subscribe to actuator command topics (manual on/off from Control page).
      bool ok2 = mqttClient.subscribe(MQTT_TOPIC_CMD_FAN, 1);
      bool ok3 = mqttClient.subscribe(MQTT_TOPIC_CMD_LIGHT, 1);
      bool ok4 = mqttClient.subscribe(MQTT_TOPIC_CMD_PUMP, 1);
      bool ok4b = mqttClient.subscribe(MQTT_TOPIC_CMD_REFILL_PUMP, 1);
      bool ok5 = mqttClient.subscribe(MQTT_TOPIC_CMD_FAN_SPEED, 1);
      bool ok6 = mqttClient.subscribe(MQTT_TOPIC_CMD_MODE, 1);
      Serial.print(F("MQTT: subscribed cmds: "));
      Serial.print(ok2); Serial.print('/'); Serial.print(ok3); Serial.print('/'); Serial.print(ok4); Serial.print('/'); Serial.print(ok4b); Serial.print('/'); Serial.print(ok5); Serial.print('/'); Serial.println(ok6);
    } else {
      Serial.print(F("MQTT: connect failed, rc="));
      Serial.println(mqttClient.state());
    }
  }

  if (mqttClient.connected()) {
    mqttClient.loop();
  }

  if (Serial.available()) {
    String msg = Serial.readStringUntil('\n');
    msg.trim();
    traiterMessageWeb(msg);
  }

  if (millis() - dernierCycle >= PERIODE_MS) {
    dernierCycle = millis();

    //1.lecture - All sensors
    float t = dht.readTemperature();
    float h = dht.readHumidity();
    int ldrBrut = analogRead(PIN_LDR);
    int gazBrut = analogRead(PIN_GAZ);
    float dist = mesurerDistance(PIN_TRIG, PIN_ECHO, config.reservoirHauteur, config.reservoirOffset);
    int niveau = calculerNiveauPct(dist, config.reservoirHauteur, config.reservoirOffset);
    int solHumSerre = lireHumiditeSol(PIN_SOL_HUM_SERRE);
    int solHumExterieur = lireHumiditeSol(PIN_SOL_HUM_EXTERIEUR);


    //2.conversion en unités physiques
    int luxActuel = calculerLux(ldrBrut);
    int ppmActuel = calculerPPM(gazBrut);
    int niveauPct = calculerNiveauPct(dist, config.reservoirHauteur, config.reservoirOffset);

    //3.affichage et debug
    lireLDR(luxActuel, config); 
    lireDHT11(t, h, !isnan(t), dht, config);
    lireReservoir(dist, niveauPct, config);

    //4.gestion des actionneurs - Zone Serre (Greenhouse)
    // Pump Serre: auto-threshold control OR manual override from Control page
    if (!pumpSerreManualOverride) {
      gererPompeSerreAuto(niveauPct, t, solHumSerre);
    }
    
    // Pump Exterieur: auto-threshold control OR manual override from Control page
    if (!pumpExterieurManualOverride) {
      gererPompeExterieurAuto(niveauPct, solHumExterieur);
    }

    // Refill Pump: auto-control based on water level OR manual override
    if (!pumpRefillManualOverride) {
      gererPompeRemplissage(niveauPct, pompeRefillActive, config, PIN_POMPE_REFILL);
    }

    // Fan: auto-threshold control OR manual override from Control page
    int fanDuty = 0;
    if (!fanManualOverride) {
      fanDuty = gererVentilation(t, ppmActuel, h, config, PIN_VENTILO_PWM, PIN_VENTILO_DIR);
    }

    // Light: auto-threshold control OR manual override from Control page
    if (!lightManualOverride) {
      gererLumiere(luxActuel, config, PIN_LED);
    }

    //5.envoie des données
    envoyerDonneesWeb(t, h, luxActuel, niveauPct, solHumSerre, solHumExterieur, ppmActuel);

    if (mqttClient.connected()) {
      // Zone Serre (Greenhouse) readings - with zone in topic
      publishReadingZonedFloat("serre", "temperature", t, 2);
      publishReadingZonedFloat("serre", "air_humidity", h, 2);  // DHT11 air humidity
      publishReadingZonedInt("serre", "luminosity", luxActuel);
      publishReadingZonedInt("serre", "water_level", niveauPct);
      publishReadingZonedInt("serre", "humidity", solHumSerre);  // Soil humidity serre
      publishReadingZonedInt("serre", "co2", ppmActuel);
      
      // Zone Exterieur (Outdoor) readings - only humidity for outdoor
      publishReadingZonedInt("exterieur", "humidity", solHumExterieur);  // Soil humidity exterieur
      // Note: water_level is shared (same reservoir) but we publish it for both zones
      publishReadingZonedInt("exterieur", "water_level", niveauPct);
      
      // Fan speed (duty %) kept local for serial debug only. Not published as a
      // reading because the DB enum sensor_type has no 'fan_speed' value.
      (void)fanDuty;
    } else {
      Serial.println(F("MQTT: not connected, skipping publish"));
    }

    // Update LCD display - includes refill pump status
    rafrachirAffichageMultiZone(t, h, solHumSerre, solHumExterieur, niveauPct, luxActuel, ppmActuel,
                                fanDuty, pompeSerreActive, pompeExterieurActive, pompeRefillActive,
                                fanManualOverride, lightManualOverride, pumpSerreManualOverride, pumpExterieurManualOverride,
                                pumpRefillManualOverride, mqttClient.connected());
  }
}

void publishReadingZonedFloat(const char* zone, const char* sensorKey, float value, int decimals) {
  if (!mqttClient.connected()) return;
  if (isnan(value)) {
    Serial.print(F("MQTT: skip (NaN) sensor="));
    Serial.print(sensorKey);
    Serial.print(F(" zone="));
    Serial.println(zone);
    return;
  }

  char topic[128];
  snprintf(topic, sizeof(topic), "agrismart/readings/%s/%s", zone, sensorKey);

  char payload[128];
  char num[24];
  dtostrf(value, 0, decimals, num);
  snprintf(payload, sizeof(payload), "{\"value\": %s, \"zone\": \"%s\"}", num, zone);

  bool ok = mqttClient.publish(topic, payload);
  Serial.print(F("MQTT PUB: "));
  Serial.print(topic);
  Serial.print(F(" -> "));
  Serial.print(payload);
  Serial.print(F(" | ok="));
  Serial.println(ok ? "true" : "false");
}

void publishReadingZonedInt(const char* zone, const char* sensorKey, int value) {
  if (!mqttClient.connected()) return;
  char topic[128];
  snprintf(topic, sizeof(topic), "agrismart/readings/%s/%s", zone, sensorKey);

  char payload[128];
  snprintf(payload, sizeof(payload), "{\"value\": %d, \"zone\": \"%s\"}", value, zone);

  bool ok = mqttClient.publish(topic, payload);
  Serial.print(F("MQTT PUB: "));
  Serial.print(topic);
  Serial.print(F(" -> "));
  Serial.print(payload);
  Serial.print(F(" | ok="));
  Serial.println(ok ? "true" : "false");
}

// Legacy functions for backward compatibility
void publishReadingFloat(const char* sensorKey, float value, int decimals) {
  publishReadingZonedFloat("serre", sensorKey, value, decimals);
}

void publishReadingInt(const char* sensorKey, int value) {
  publishReadingZonedInt("serre", sensorKey, value);
}

// Zone Serre (Greenhouse) pump logic - NOTE: no water level check, controlled by soil humidity only
void gererPompeSerreAuto(int niveauPct, float temp, int solHum) {
  (void)niveauPct; // Unused - no water level check
  //déclenchement si le sol est trop sec ou si la température est trop haute
  bool besoinEau = (solHum < config.solHumMin) || (temp > config.tempMax);
  setPompeSerre(besoinEau);
}

void setPompeSerre(bool activer) {
  if (activer != pompeSerreActive) {
    pompeSerreActive = activer;
    digitalWrite(PIN_POMPE_SERRE, activer ? LOW : HIGH);  // Active LOW relay
    Serial.print(F("POMPE SERRE: ")); Serial.println(activer ? "ON" : "OFF");
  }
}

// Zone Exterieur (Outdoor) pump logic - NO temperature check, only soil humidity
void gererPompeExterieurAuto(int niveauPct, int solHum) {
  (void)niveauPct; // Unused - no water level check
  // Outdoor: only soil humidity check (no temperature sensor)
  bool besoinEau = (solHum < config.solHumMin);
  setPompeExterieur(besoinEau);
}

void setPompeExterieur(bool activer) {
  if (activer != pompeExterieurActive) {
    pompeExterieurActive = activer;
    digitalWrite(PIN_POMPE_EXTERIEUR, activer ? LOW : HIGH);  // Active LOW relay
    Serial.print(F("POMPE EXTERIEUR: ")); Serial.println(activer ? "ON" : "OFF");
  }
}

void envoyerDonneesWeb(float t, float h, int l, int n, int soilSerre, int soilExterieur, int g) {
  Serial.print(F("{\"temp\":")); Serial.print(t,1);
  Serial.print(F(",\"humid\":")); Serial.print(h,1);
  Serial.print(F(",\"ldr\":")); Serial.print(l);
  Serial.print(F(",\"niveau\":")); Serial.print(n);
  Serial.print(F(",\"soilSerre\":")); Serial.print(soilSerre);
  Serial.print(F(",\"soilExterieur\":")); Serial.print(soilExterieur);
  Serial.print(F(",\"gas\":")); Serial.print(g);
  Serial.print(F(",\"pompeSerre\":")); Serial.print(pompeSerreActive ? "true" : "false");
  Serial.print(F(",\"pompeExterieur\":")); Serial.print(pompeExterieurActive ? "true" : "false");
  Serial.println(F("}"));
}

void chargerParam() {
  EEPROM.get(0, config);
  if (isnan(config.tempMax) || config.solHumMin <= 0) {
    config.tempMax = 30.0f;
    config.tempChaud = 35.0f;
    config.tempFroid = 15.0f;
    config.solHumMin = 35;
    config.gazMax = 1000;
    config.humAirMax = 70;      // 70% air humidity threshold for fan
    config.ldrMinLux = 300;
    config.niveauEauMin = 20;
    config.reservoirHauteur = 20.0f;
    config.reservoirOffset = 2.0f;
    EEPROM.put(0, config);
    EEPROM.commit();
    Serial.println(F("EEPROM : valeurs par defaut initialisees"));
  }
}

// Apply a threshold JSON payload (from the backend) to the in-memory config
// struct and persist it to EEPROM.
//
// Expected shape:
// {
//   "updated_at": "...",
//   "thresholds": {
//     "temperature": { "min": 15.0, "max": 30.0 },
//     "humidity":    { "min": 35,   "max": null },
//     "co2":         { "min": null, "max": 1000 },
//     "luminosity":  { "min": 300,  "max": null },
//     "water_level": { "min": 20,   "max": null }
//   }
// }
void appliquerConfigDepuisJson(const char* payload, size_t length) {
  // Document size: thresholds × 2 values + keys. 512 is plenty for 5 sensors.
  StaticJsonDocument<512> doc;
  DeserializationError err = deserializeJson(doc, payload, length);
  if (err) {
    Serial.print(F("CONFIG: JSON parse error: "));
    Serial.println(err.c_str());
    return;
  }

  JsonObject th = doc["thresholds"].as<JsonObject>();
  if (th.isNull()) {
    Serial.println(F("CONFIG: no 'thresholds' field in payload"));
    return;
  }

  bool changed = false;

  // temperature.max -> tempMax (float)
  if (!th["temperature"]["max"].isNull()) {
    float v = th["temperature"]["max"].as<float>();
    if (v != config.tempMax) { config.tempMax = v; changed = true; }
  }
  // humidity.min -> solHumMin (int) -- soil humidity threshold
  if (!th["humidity"]["min"].isNull()) {
    int v = th["humidity"]["min"].as<int>();
    if (v != config.solHumMin) { config.solHumMin = v; changed = true; }
  }
  // co2.max -> gazMax (int)
  if (!th["co2"]["max"].isNull()) {
    int v = th["co2"]["max"].as<int>();
    if (v != config.gazMax) { config.gazMax = v; changed = true; }
  }
  // air_humidity.max -> humAirMax (int) - for fan control
  if (!th["air_humidity"]["max"].isNull()) {
    int v = th["air_humidity"]["max"].as<int>();
    if (v != config.humAirMax) { config.humAirMax = v; changed = true; }
  }
  // luminosity.min -> ldrMinLux (int)
  if (!th["luminosity"]["min"].isNull()) {
    int v = th["luminosity"]["min"].as<int>();
    if (v != config.ldrMinLux) { config.ldrMinLux = v; changed = true; }
  }
  // water_level.min -> niveauEauMin (int)
  if (!th["water_level"]["min"].isNull()) {
    int v = th["water_level"]["min"].as<int>();
    if (v != config.niveauEauMin) { config.niveauEauMin = v; changed = true; }
  }

  if (changed) {
    EEPROM.put(0, config);
    EEPROM.commit();
    Serial.println(F("CONFIG: thresholds updated from MQTT, saved to EEPROM."));
    Serial.print(F("  tempMax="));      Serial.println(config.tempMax);
    Serial.print(F("  solHumMin="));    Serial.println(config.solHumMin);
    Serial.print(F("  gazMax="));       Serial.println(config.gazMax);
    Serial.print(F("  humAirMax="));    Serial.println(config.humAirMax);
    Serial.print(F("  ldrMinLux="));    Serial.println(config.ldrMinLux);
    Serial.print(F("  niveauEauMin=")); Serial.println(config.niveauEauMin);
  } else {
    Serial.println(F("CONFIG: thresholds received, no change."));
  }
}

// Parse an incoming actuator command JSON payload and apply it.
// Expected JSON: {"actuator_type":"fan","command":"turn_on"}
void handleActuatorCommand(const char* payload, unsigned int length, const char* actuatorName) {
  StaticJsonDocument<256> doc;
  DeserializationError err = deserializeJson(doc, payload, length);
  if (err) {
    Serial.print(F("CMD: JSON parse failed: ")); Serial.println(err.c_str());
    return;
  }
  const char* cmd = doc["command"] | "";
  bool turnOn = strcmp(cmd, "turn_on") == 0;
  bool turnOff = strcmp(cmd, "turn_off") == 0;

  if (strcmp(actuatorName, "fan") == 0) {
    fanManualOverride = true; // Stop auto-threshold control
    if (turnOn) {
      analogWrite(PIN_VENTILO_PWM, FAN_MAX_DUTY);
      Serial.println(F("[CMD] Fan ON (manual override)"));
    } else if (turnOff) {
      analogWrite(PIN_VENTILO_PWM, 0);
      Serial.println(F("[CMD] Fan OFF (manual override)"));
    }
  }
  else if (strcmp(actuatorName, "light") == 0) {
    lightManualOverride = true;
    digitalWrite(PIN_LED, turnOn ? HIGH : LOW);
    Serial.print(F("[CMD] Light ")); Serial.println(turnOn ? F("ON") : (turnOff ? F("OFF") : F("?")));
  }
  else if (strcmp(actuatorName, "pump") == 0) {
    // Check for zone in the command to determine which pump to control
    const char* pumpZone = doc["zone"] | "serre";  // Default to serre if no zone specified
    
    if (strcmp(pumpZone, "exterieur") == 0) {
      pumpExterieurManualOverride = true;
      pompeExterieurActive = turnOn;
      digitalWrite(PIN_POMPE_EXTERIEUR, turnOn ? LOW : HIGH);  // Active LOW relay
      Serial.print(F("[CMD] Pump Exterieur ")); Serial.println(turnOn ? F("ON") : (turnOff ? F("OFF") : F("?")));
    } else {
      pumpSerreManualOverride = true;
      pompeSerreActive = turnOn;
      digitalWrite(PIN_POMPE_SERRE, turnOn ? LOW : HIGH);  // Active LOW relay
      Serial.print(F("[CMD] Pump Serre ")); Serial.println(turnOn ? F("ON") : (turnOff ? F("OFF") : F("?")));
    }
  }
  else if (strcmp(actuatorName, "refill_pump") == 0) {
    pumpRefillManualOverride = true;
    pompeRefillActive = turnOn;
    digitalWrite(PIN_POMPE_REFILL, turnOn ? LOW : HIGH);  // Active LOW relay
    Serial.print(F("[CMD] Refill Pump ")); Serial.println(turnOn ? F("ON") : (turnOff ? F("OFF") : F("?")));
  }
  else if (strcmp(actuatorName, "fan_speed") == 0) {
    // Manual fan speed control via slider (0-100%)
    fanManualOverride = true;
    int speedPercent = doc["value"] | 0;
    if (speedPercent < 0) speedPercent = 0;
    if (speedPercent > 100) speedPercent = 100;
    int duty = (speedPercent * FAN_MAX_DUTY) / 100;
    analogWrite(PIN_VENTILO_PWM, duty);
    Serial.print(F("[CMD] Fan speed set to ")); Serial.print(speedPercent); Serial.println(F("%"));
  }
  else if (strcmp(actuatorName, "mode") == 0) {
    // Set mode: auto or manual for specific actuator
    const char* target = doc["target"] | "";
    const char* mode = doc["mode"] | "";
    bool toManual = (strcmp(mode, "manual") == 0);

    if (strcmp(target, "fan") == 0) {
      fanManualOverride = toManual;
      if (toManual) {
        // Turn OFF when switching to manual (safety default)
        analogWrite(PIN_VENTILO_PWM, 0);
        Serial.println(F("[MODE] Fan: MANUAL -> OFF"));
      } else {
        Serial.println(F("[MODE] Fan: AUTO"));
      }
    }
    else if (strcmp(target, "light") == 0) {
      lightManualOverride = toManual;
      if (toManual) {
        digitalWrite(PIN_LED, LOW);
        Serial.println(F("[MODE] Light: MANUAL -> OFF"));
      } else {
        Serial.println(F("[MODE] Light: AUTO"));
      }
    }
    else if (strcmp(target, "pump") == 0) {
      // Check for zone in the mode command
      const char* pumpZone = doc["zone"] | "all";
      
      if (strcmp(pumpZone, "serre") == 0) {
        pumpSerreManualOverride = toManual;
        pompeSerreActive = false;
        if (toManual) {
          digitalWrite(PIN_POMPE_SERRE, HIGH);  // OFF (active LOW)
          Serial.println(F("[MODE] Pump Serre: MANUAL -> OFF"));
        } else {
          Serial.println(F("[MODE] Pump Serre: AUTO"));
        }
      } else if (strcmp(pumpZone, "exterieur") == 0) {
        pumpExterieurManualOverride = toManual;
        pompeExterieurActive = false;
        if (toManual) {
          digitalWrite(PIN_POMPE_EXTERIEUR, HIGH);  // OFF (active LOW)
          Serial.println(F("[MODE] Pump Exterieur: MANUAL -> OFF"));
        } else {
          Serial.println(F("[MODE] Pump Exterieur: AUTO"));
        }
      } else {
        // All pumps (irrigation pumps, not refill)
        pumpSerreManualOverride = toManual;
        pumpExterieurManualOverride = toManual;
        pompeSerreActive = false;
        pompeExterieurActive = false;
        if (toManual) {
          digitalWrite(PIN_POMPE_SERRE, HIGH);  // OFF (active LOW)
          digitalWrite(PIN_POMPE_EXTERIEUR, HIGH);  // OFF (active LOW)
          Serial.println(F("[MODE] All Irrigation Pumps: MANUAL -> OFF"));
        } else {
          Serial.println(F("[MODE] All Irrigation Pumps: AUTO"));
        }
      }
    }
    else if (strcmp(target, "refill_pump") == 0) {
      pumpRefillManualOverride = toManual;
      pompeRefillActive = false;
      if (toManual) {
        digitalWrite(PIN_POMPE_REFILL, HIGH);  // OFF (active LOW)
        Serial.println(F("[MODE] Refill Pump: MANUAL -> OFF"));
      } else {
        Serial.println(F("[MODE] Refill Pump: AUTO"));
      }
    }
    else if (strcmp(target, "all") == 0) {
      fanManualOverride = toManual;
      lightManualOverride = toManual;
      pumpSerreManualOverride = toManual;
      pumpExterieurManualOverride = toManual;
      if (toManual) {
        // Turn everything OFF
        analogWrite(PIN_VENTILO_PWM, 0);
        digitalWrite(PIN_LED, LOW);
        digitalWrite(PIN_POMPE_SERRE, HIGH);  // OFF
        digitalWrite(PIN_POMPE_EXTERIEUR, HIGH);  // OFF
        pompeSerreActive = false;
        pompeExterieurActive = false;
        Serial.println(F("[MODE] ALL: MANUAL -> ALL OFF"));
      } else {
        Serial.println(F("[MODE] ALL: AUTO"));
      }
    }
  }
}

void onMqttMessage(char* topic, byte* payload, unsigned int length) {
  Serial.print(F("MQTT RX: topic="));
  Serial.print(topic);
  Serial.print(F(" len="));
  Serial.println(length);

  if (strcmp(topic, MQTT_TOPIC_CONFIG) == 0) {
    appliquerConfigDepuisJson((const char*)payload, length);
  }
  else if (strcmp(topic, MQTT_TOPIC_CMD_FAN) == 0) {
    handleActuatorCommand((const char*)payload, length, "fan");
  }
  else if (strcmp(topic, MQTT_TOPIC_CMD_LIGHT) == 0) {
    handleActuatorCommand((const char*)payload, length, "light");
  }
  else if (strcmp(topic, MQTT_TOPIC_CMD_PUMP) == 0) {
    handleActuatorCommand((const char*)payload, length, "pump");
  }
  else if (strcmp(topic, MQTT_TOPIC_CMD_REFILL_PUMP) == 0) {
    handleActuatorCommand((const char*)payload, length, "refill_pump");
  }
  else if (strcmp(topic, MQTT_TOPIC_CMD_FAN_SPEED) == 0) {
    handleActuatorCommand((const char*)payload, length, "fan_speed");
  }
  else if (strcmp(topic, MQTT_TOPIC_CMD_MODE) == 0) {
    handleActuatorCommand((const char*)payload, length, "mode");
  }
}

void traiterMessageWeb(String msg) {
  int idx = msg.indexOf(':');
  if (idx == -1) return;
  String cle = msg.substring(0, idx);
  float val = msg.substring(idx + 1).toFloat();

  if      (cle == "T_MAX")   config.tempMax = val;
  else if (cle == "SOL_MIN") config.solHumMin = (int)val;
  else if (cle == "GAZ_MAX") config.gazMax = (int)val;
  else if (cle == "HUM_AIR_MAX") config.humAirMax = (int)val;
  else if (cle == "LDR_MIN") config.ldrMinLux = (int)val;
  else if (cle == "H2O_MIN") config.niveauEauMin = (int)val;

  EEPROM.put(0, config);
  EEPROM.commit();
  Serial.print(F("Seuil mis a jour : ")); Serial.print(cle); Serial.print(F(" -> ")); Serial.println(val);
}