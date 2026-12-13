// Nucleo-L053R8 + ESP-01 (firmware AT 1.3, sans MQTT ni TLS)
// Capteurs   : DHT22, humidite du sol (capacitif), gaz (MQ-2 / MQ-135), photoresistance
// Actionneurs: ventilateur, pompe a eau, buzzer, LED d'alerte
//
// PRIORITE AUX ACTIONNEURS
//   - La regulation locale (pompe, ventilateur, alarmes) tourne en permanence,
//     y compris pendant les echanges AT avec l'ESP-01 (qui peuvent durer 30 s).
//   - Une panne Wi-Fi ou un ESP-01 absent ne bloque plus la carte : la serre
//     reste pilotee en mode local et le Wi-Fi est retente toutes les 60 s.
//   - Ordre de decision : 1) securite gaz  2) ventilation  3) arrosage
//     4) signalisation (buzzer, LED).
//
// L'ESP-01 envoie une requete HTTP simple au PC (relais "http_bridge", port 8081).
// Le relais republie sur Mosquitto exactement comme un ESP32 :
//   agrismart/readings/serre/temperature   {"value": 23.40, "zone": "serre"}
//   agrismart/readings/serre/air_humidity  {"value": 45.60, "zone": "serre"}
//   agrismart/readings/serre/humidity      {"value": 42.0,  "zone": "serre"}  (sol, %)
//   agrismart/readings/serre/co2           {"value": 870.0, "zone": "serre"}  (gaz, brut)
//   agrismart/readings/serre/luminosity    {"value": 64.0,  "zone": "serre"}  (lumiere, %)
//
// secrets.h doit definir : WIFI_SSID, WIFI_PASSWORD, MQTT_HOST (IP du PC),
// BRIDGE_PORT (8081) et API_KEY_ESP32 (cle de Backend/.env).
//
// SEUILS : ils se reglent dans l'application, pas ici. Chaque reponse du relais
// les transporte (ex. "ok 5 t_max=35 hr_max=80 sol_min=30 sol_max=80") ; la carte
// les verifie, les enregistre en EEPROM et continue avec les derniers seuils
// connus si le reseau ou le PC tombe. Seules les limites de SECURITE restent
// dans ce fichier (duree max de pompe, gaz, temperature critique minimale).

#include <DHT.h>
#include <EEPROM.h>
#include "secrets.h"

// ===================================================================
// Brochage (connecteur Arduino de la Nucleo-L053R8)
// ===================================================================
#define DHTPIN       A0     // PA0  - DHT22
#define DHTTYPE      DHT22
#define PIN_SOL      A1     // PA1  - capteur capacitif d'humidite du sol (alim 3,3 V)
#define PIN_GAZ      A2     // PA4  - MQ-2 / MQ-135, sortie AO via pont diviseur 5 V -> 3,3 V
#define PIN_LUM      A3     // PB0  - photoresistance (LDR) en pont avec 10 kOhms
#define PIN_BUZZER   PB5    // D4   - buzzer ACTIF (via transistor si > 20 mA)
#define PIN_LED      PB4    // D5   - LED d'alerte + resistance 220 ohms
#define PIN_VENTILO  PB10   // D6   - module relais / MOSFET du ventilateur
#define PIN_POMPE    PA8    // D7   - module relais / MOSFET de la pompe
#define PIN_TRIG     PC7    // D9   - HC-SR04 Trig (sortie)
#define PIN_ECHO     PB6    // D10  - HC-SR04 Echo (entree tolerante 5 V)

// La plupart des modules relais 5 V s'activent a l'etat BAS.
// Mettre false pour un MOSFET ou un relais actif a l'etat HAUT.
const bool RELAIS_ACTIF_BAS = true;

// ===================================================================
// Seuils de regulation : reglés dans l'application (voir en-tete)
// ===================================================================
// Valeurs recues de l'application, enregistrees en EEPROM.
// Les valeurs par defaut ne servent qu'avant la toute premiere reception.
struct Seuils {
  uint16_t magic;   // SEUILS_MAGIC = EEPROM deja initialisee
  float tMax;       // temperature.max   : le ventilateur demarre au-dessus (C)
  float hrMax;      // air_humidity.max  : le ventilateur demarre au-dessus (%)
  float solMin;     // humidity.min      : l'arrosage demarre en dessous (%)
  float solMax;     // humidity.max      : l'arrosage ne depasse jamais (%)
};
const uint16_t SEUILS_MAGIC = 0x5E01;
const int SEUILS_ADRESSE = 0;
Seuils seuils = { SEUILS_MAGIC, 28.0, 85.0, 35.0, 100.0 };

// Marges propres a la carte (hysteresis pour eviter que ca claque on/off)
const float MARGE_T_VENTILO  = 2.0;   // C  : arret a tMax - 2
const float MARGE_HR_VENTILO = 10.0;  // %  : arret a hrMax - 10
const float MARGE_SOL        = 20.0;  // %  : arret a solMin + 20 (sans depasser solMax)

// Securite : la temperature critique ne descend jamais sous cette valeur
const float T_CRITIQUE_MIN   = 38.0;  // C : alerte sonore
const float ECART_CRITIQUE   = 3.0;   // C : et toujours au moins tMax + 3

// Seuils effectifs, recalcules a partir de "seuils" par calculerSeuils()
float tVentiloOn, tVentiloOff, hrVentiloOn, hrVentiloOff, tCritique;
float solArroserSous, solArretAuDessus;

// Pompe : arrosage par cycles courts avec pause pour laisser l'eau diffuser
const unsigned long POMPE_MAX_MS   = 20000;  // duree max d'un cycle (securite anti-debordement)
const unsigned long POMPE_PAUSE_MS = 60000;  // pause minimale entre deux cycles

// Calibration du capteur de sol (valeurs brutes ADC 12 bits)
// Lis "Sol brut" dans le moniteur serie : sonde a l'air libre -> SEC, dans un verre d'eau -> EAU.
const int SOL_BRUT_SEC = 3000;
const int SOL_BRUT_EAU = 1300;

// Capteur de gaz (valeurs brutes ADC 12 bits, apres pont diviseur)
// Lis "Gaz brut" en air propre puis fixe l'alarme nettement au-dessus.
const int GAZ_SEUIL_ALARME = 1800;
const int GAZ_SEUIL_RETOUR = 1500;
const unsigned long PRECHAUFFE_GAZ_MS = 60000;  // le MQ doit chauffer avant d'etre fiable

// Reservoir d'eau (capteur a ultrasons HC-SR04 fixe au-dessus de l'eau, vers le bas).
// Mesure la distance capteur -> surface de l'eau :
//   DIST_VIDE_CM  = distance quand le reservoir est vide (capteur -> fond)  -> 0 %
//   DIST_PLEIN_CM = distance quand il est plein (capteur -> eau au maximum) -> 100 %
// Lis "Eau" dans le moniteur serie, reservoir vide puis plein, et reporte les distances ici.
const float DIST_VIDE_CM  = 22.0;
const float DIST_PLEIN_CM = 2.0;

// Envoi de l'humidite du sol (humidity) et du gaz (co2) au relais.
#define ENVOYER_SOL_ET_GAZ 1

// ===================================================================
// Objets et etat global
// ===================================================================
DHT dht(DHTPIN, DHTTYPE);

// ESP-01 : TX -> D2/PA10 (RX), RX -> D8/PA9 (TX)
Uart espSerial(PA10, PA9);

const char* ZONE = "serre";

// Toutes les secondes : on demande au relais s'il y a une commande de l'appli
// (requete courte, sans mesures) -> le ventilateur reagit en ~1 s.
// Toutes les secondes : la meme requete transporte aussi les mesures.
unsigned long dernierEnvoi = 0;
const unsigned long PERIODE_MS = 1000;
unsigned long dernierEnvoiMesures = 0;
const unsigned long PERIODE_MESURES_MS = 1000;
// Pendant les simples demandes de commandes, on n'affiche pas le detail AT
// (sinon le moniteur serie defile chaque seconde).
bool silencieux = false;
int echecsConsecutifs = 0;

bool espPresent = false;
bool wifiOk = false;
unsigned long derniereTentativeWifi = 0;
unsigned long derniereTentativeEsp = 0;
const unsigned long RETRY_WIFI_MS = 60000;

// Pendant un echange AT, on ne lit pas le DHT22 : sa lecture coupe les
// interruptions ~5 ms et ferait perdre des octets venant de l'ESP-01.
bool echangeEnCours = false;

// Mesures
float temperature = NAN;
float humiditeAir = NAN;
int   echecsDHT   = 0;
int   solBrut     = 0;
int   solPourcent = -1;    // -1 = capteur absent ou hors plage
int   gazBrut     = 0;
int   lumBrut     = 0;
int   lumPourcent = 0;     // 0 = obscurite, 100 = pleine lumiere
float distanceEau = -1;    // cm, -1 = pas d'echo (capteur absent ou hors portee)
int   niveauEau   = -1;    // %, -1 = inconnu

// Etat des actionneurs
bool ventiloOn  = false;
bool pompeOn    = false;
bool alarmeGaz  = false;
bool alerteTemp = false;
unsigned long debutPompe = 0;
unsigned long finPompe   = 0;
bool dejaArrose = false;

// Commandes manuelles venant de l'application (via la reponse du relais HTTP).
// Constantes plutot qu'un enum : l'IDE Arduino gere mal les enums en parametre.
const uint8_t MODE_AUTO = 0;
const uint8_t MODE_ON   = 1;
const uint8_t MODE_OFF  = 2;
// VENTILATEUR : pilote UNIQUEMENT par l'application. Il demarre arrete et ne
// change que sur commande de l'appli ("fan=on" / "fan=off"), sans limite de
// duree ; la carte ne l'allume jamais d'elle-meme (ni chaleur, ni gaz).
// Le bouton "Auto" de l'appli ("fan=auto") rend la main a la regulation locale.
uint8_t modeVentilo = MODE_OFF;
// POMPE : pilotee UNIQUEMENT par l'application, comme le ventilateur. Elle demarre
// arretee et n'arrose jamais d'elle-meme. "pump=on" la met en marche, "pump=off"
// l'arrete ; "pump=auto" rend la main a l'arrosage automatique (sol sec).
// SECURITE : une marche demandee par l'appli s'arrete seule au bout de
// POMPE_APPLI_MAX_MS (comptee depuis le dernier "On"), meme si le Wi-Fi ou le PC
// tombe ; la pompe attend alors un nouveau "On".
uint8_t modePompe   = MODE_OFF;
unsigned long debutManuelVentilo = 0;
unsigned long debutManuelPompe   = 0;
const unsigned long POMPE_APPLI_MAX_MS = 60000;   // 1 minute

// ===================================================================
// Actionneurs
// ===================================================================
void ecrireRelais(uint8_t pin, bool actif) {
  bool niveauHaut = RELAIS_ACTIF_BAS ? !actif : actif;
  digitalWrite(pin, niveauHaut ? HIGH : LOW);
}

void setVentilo(bool on) {
  if (on == ventiloOn) return;
  ventiloOn = on;
  ecrireRelais(PIN_VENTILO, on);
  Serial.println(on ? "[ACT] Ventilateur ON" : "[ACT] Ventilateur OFF");
}

void setPompe(bool on) {
  if (on == pompeOn) return;
  pompeOn = on;
  ecrireRelais(PIN_POMPE, on);
  if (on) {
    debutPompe = millis();
    Serial.println("[ACT] Pompe ON");
  } else {
    finPompe = millis();
    dejaArrose = true;
    Serial.println("[ACT] Pompe OFF");
  }
}

void initialiserActionneurs() {
  // Tout a l'arret des le demarrage, avant le Wi-Fi.
  pinMode(PIN_VENTILO, OUTPUT);
  ecrireRelais(PIN_VENTILO, false);
  pinMode(PIN_POMPE, OUTPUT);
  ecrireRelais(PIN_POMPE, false);
  pinMode(PIN_BUZZER, OUTPUT);
  digitalWrite(PIN_BUZZER, LOW);
  pinMode(PIN_LED, OUTPUT);
  digitalWrite(PIN_LED, LOW);

  // Petit test au demarrage : bip + LED
  digitalWrite(PIN_BUZZER, HIGH);
  digitalWrite(PIN_LED, HIGH);
  delay(150);
  digitalWrite(PIN_BUZZER, LOW);
  digitalWrite(PIN_LED, LOW);
}

// ===================================================================
// Capteurs
// ===================================================================
int lireAnalogMoyen(uint8_t pin) {
  long somme = 0;
  for (int i = 0; i < 8; i++) somme += analogRead(pin);
  return somme / 8;
}

void lireCapteurs() {
  static unsigned long dernierAnalog = 0;
  static unsigned long dernierDHT = 0;
  static unsigned long dernierUltrason = 0;
  unsigned long maintenant = millis();

  // Capteurs analogiques : rapides, lus souvent (aussi pendant les echanges AT)
  if (maintenant - dernierAnalog >= 250) {
    dernierAnalog = maintenant;

    solBrut = lireAnalogMoyen(PIN_SOL);
    // Hors plage = capteur debranche ou en court-circuit : on n'arrose pas a l'aveugle
    if (solBrut < 200 || solBrut > 4000) {
      solPourcent = -1;
    } else {
      solPourcent = constrain(map(solBrut, SOL_BRUT_SEC, SOL_BRUT_EAU, 0, 100), 0, 100);
    }

    gazBrut = lireAnalogMoyen(PIN_GAZ);

    // 3V3 -- LDR -- A3 -- 10 kOhms -- GND : plus de lumiere = tension plus haute
    lumBrut = lireAnalogMoyen(PIN_LUM);
    lumPourcent = constrain(map(lumBrut, 0, 4095, 0, 100), 0, 100);
  }

  // DHT22 : 1 lecture toutes les 2,5 s maximum, jamais pendant un echange AT
  if (!echangeEnCours && maintenant - dernierDHT >= 2500) {
    dernierDHT = maintenant;
    float t = dht.readTemperature();
    float h = dht.readHumidity();
    if (!isnan(t) && !isnan(h)) {
      temperature = t;
      humiditeAir = h;
      echecsDHT = 0;
    } else if (++echecsDHT >= 3) {
      // Mesure perimee : on l'oublie plutot que de reguler sur une vieille valeur
      temperature = NAN;
      humiditeAir = NAN;
    }
  }

  // HC-SR04 : 5 mesures par seconde (il faut au moins 60 ms entre deux mesures),
  // jamais pendant un echange AT (pulseIn bloque jusqu'a 25 ms, ce qui ferait
  // perdre des octets de l'ESP-01)
  if (!echangeEnCours && maintenant - dernierUltrason >= 200) {
    dernierUltrason = maintenant;
    mesurerNiveauEau();
  }
}

void mesurerNiveauEau() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  unsigned long duree = pulseIn(PIN_ECHO, HIGH, 25000UL);   // 25 ms = environ 4 m
  if (duree == 0) {
    distanceEau = -1;
    niveauEau = -1;
    return;
  }
  distanceEau = duree * 0.0343 / 2.0;   // vitesse du son : 343 m/s, aller-retour
  float pct = (DIST_VIDE_CM - distanceEau) * 100.0 / (DIST_VIDE_CM - DIST_PLEIN_CM);
  niveauEau = constrain((int)(pct + 0.5), 0, 100);
}

// ===================================================================
// Regulation (par ordre de priorite)
// ===================================================================
void piloterActionneurs() {
  unsigned long maintenant = millis();

  // 1) Securite gaz
  if (maintenant >= PRECHAUFFE_GAZ_MS) {
    if (!alarmeGaz && gazBrut >= GAZ_SEUIL_ALARME) {
      alarmeGaz = true;
      Serial.println("[ALERTE] Gaz detecte !");
    } else if (alarmeGaz && gazBrut <= GAZ_SEUIL_RETOUR) {
      alarmeGaz = false;
      Serial.println("[INFO] Niveau de gaz revenu a la normale.");
    }
  }

  // 2) Ventilateur : gaz, chaleur ou air trop humide
  static bool besoinTemp = false;
  static bool besoinHum = false;
  if (isnan(temperature)) {
    besoinTemp = false;
    besoinHum = false;
    alerteTemp = false;
  } else {
    if (temperature >= tVentiloOn) besoinTemp = true;
    else if (temperature <= tVentiloOff) besoinTemp = false;

    if (humiditeAir >= hrVentiloOn) besoinHum = true;
    else if (humiditeAir <= hrVentiloOff) besoinHum = false;

    alerteTemp = temperature >= tCritique;
  }
  // Ventilateur : l'application decide. Gaz et temperature critique ne le
  // forcent plus ; ils declenchent toujours le buzzer et la LED (voir plus bas).
  // Ils ne comptent que si l'appli a remis le ventilateur en "Auto".
  bool demandeVentilo;
  if (modeVentilo == MODE_ON)          demandeVentilo = true;
  else if (modeVentilo == MODE_OFF)    demandeVentilo = false;
  else                                 demandeVentilo = alarmeGaz || alerteTemp || besoinTemp || besoinHum;
  setVentilo(demandeVentilo);

  // 3) Pompe : l'application decide ; toujours limitee dans le temps
  if (modePompe == MODE_ON && maintenant - debutManuelPompe >= POMPE_APPLI_MAX_MS) {
    modePompe = MODE_OFF;   // limite de securite : on attend un nouveau "On"
    Serial.println("[APP] Pompe : limite d'1 minute atteinte, arret de securite");
  }
  if (pompeOn) {
    bool arret;
    if (modePompe == MODE_ON)       arret = false;   // limite geree juste au-dessus
    else if (modePompe == MODE_OFF) arret = true;
    else  // MODE_AUTO : cycles courts selon l'humidite du sol
      arret = (maintenant - debutPompe >= POMPE_MAX_MS) ||
              solPourcent < 0 || solPourcent >= solArretAuDessus;
    if (arret) setPompe(false);
  } else if (modePompe == MODE_ON) {
    setPompe(true);
  } else if (modePompe == MODE_AUTO) {
    bool pauseFinie = !dejaArrose || (maintenant - finPompe >= POMPE_PAUSE_MS);
    if (solPourcent >= 0 && solPourcent <= solArroserSous && pauseFinie) {
      setPompe(true);
    }
  }

  // 4) Buzzer : bips rapides = gaz, bip court chaque seconde = temperature critique
  bool buzzer = false;
  if (alarmeGaz) {
    buzzer = (maintenant % 400) < 200;
  } else if (alerteTemp) {
    buzzer = (maintenant % 1000) < 100;
  }
  digitalWrite(PIN_BUZZER, buzzer ? HIGH : LOW);

  // 5) LED
  //    clignotement rapide : gaz
  //    clignotement lent   : temperature critique, capteur en defaut ou Wi-Fi perdu
  //    allumee fixe        : pompe ou ventilateur en marche
  //    eteinte             : tout est normal
  bool defaut = alerteTemp || isnan(temperature) || solPourcent < 0 || !wifiOk;
  bool led;
  if (alarmeGaz)                 led = (maintenant % 200) < 100;
  else if (defaut)               led = (maintenant % 1000) < 500;
  else if (pompeOn || ventiloOn) led = true;
  else                           led = false;
  digitalWrite(PIN_LED, led ? HIGH : LOW);
}

// Appelee le plus souvent possible, y compris dans les attentes reseau.
void servirActionneurs() {
  lireCapteurs();
  piloterActionneurs();
}

// Remplace delay() : attend sans bloquer la regulation.
void attendreMs(unsigned long ms) {
  unsigned long debut = millis();
  while (millis() - debut < ms) servirActionneurs();
}

// ===================================================================
// ESP-01 (commandes AT)
// ===================================================================
// A 115200 bauds l'ESP-01 envoie ~11 octets par milliseconde. Pour n'en perdre
// aucun, la boucle de reception fait le strict minimum par octet :
//   - pas de recopie sur le moniteur serie pendant la reception (affichee a la fin),
//   - test de fin avec endsWith (court) au lieu de rechercher dans toute la reponse,
//   - la regulation ne tourne que quand le tampon est vide.
// Le tampon de reception est agrandi dans build_opt.h (64 -> 512 octets).
bool attendreReponse(const char* attendu, unsigned long delaiMs, String* capture = nullptr) {
  String reponse;
  reponse.reserve(capture ? 512 : 64);
  unsigned long debut = millis();
  bool resultat = false;
  bool erreur = false;
  echangeEnCours = true;

  while (millis() - debut < delaiMs) {
    if (!espSerial.available()) {
      servirActionneurs();   // les actionneurs restent pilotes pendant l'attente
      continue;
    }
    while (espSerial.available()) {
      reponse += (char)espSerial.read();
      if (reponse.endsWith(attendu)) { resultat = true; break; }
      if (reponse.endsWith("ERROR") || reponse.endsWith("FAIL")) { erreur = true; break; }
    }
    if (resultat || erreur) break;
  }
  echangeEnCours = false;

  if (!silencieux) Serial.println(reponse);
  if (erreur)        Serial.println("Reponse en erreur.");
  else if (!resultat) Serial.println("Delai depasse.");

  if (capture) *capture = reponse;
  return resultat;
}

// Lit "fan=on" / "fan=off" / "fan=auto" dans la reponse du relais.
void appliquerCommande(const String& reponse, const char* cle, const char* nom,
                       uint8_t& mode, unsigned long& debut) {
  int i = reponse.indexOf(cle);
  if (i < 0) return;
  String valeur = reponse.substring(i + strlen(cle), i + strlen(cle) + 4);

  if (valeur.startsWith("on"))        mode = MODE_ON;
  else if (valeur.startsWith("off"))  mode = MODE_OFF;
  else if (valeur.startsWith("auto")) mode = MODE_AUTO;
  else return;

  debut = millis();
  Serial.print("[APP] Commande recue : ");
  Serial.print(nom);
  Serial.print(" -> ");
  Serial.println(mode == MODE_ON ? "ON" : mode == MODE_OFF ? "OFF" : "AUTO");
}

// ===================================================================
// Seuils venant de l'application
// ===================================================================
// Pas de fonction qui prend "Seuils" en parametre : l'IDE Arduino genere ses
// prototypes avant la declaration du struct (meme souci que les enums).

// Plages acceptees : une valeur absurde (faute de frappe dans l'appli) est ignoree.
bool tMaxValide(float v)   { return !isnan(v) && v >= 15.0 && v <= 50.0; }
bool hrMaxValide(float v)  { return !isnan(v) && v >= 40.0 && v <= 100.0; }
bool solMinValide(float v) { return !isnan(v) && v >= 5.0 && v <= 80.0; }
bool solMaxValide(float v, float solMin) { return !isnan(v) && v >= solMin + 5.0 && v <= 100.0; }

// Recalcule les seuils effectifs (avec les marges de la carte).
void calculerSeuils() {
  tVentiloOn   = seuils.tMax;
  tVentiloOff  = seuils.tMax - MARGE_T_VENTILO;
  hrVentiloOn  = seuils.hrMax;
  hrVentiloOff = seuils.hrMax - MARGE_HR_VENTILO;
  float critique = seuils.tMax + ECART_CRITIQUE;
  tCritique    = (critique > T_CRITIQUE_MIN) ? critique : T_CRITIQUE_MIN;
  solArroserSous = seuils.solMin;
  float arret = seuils.solMin + MARGE_SOL;
  solArretAuDessus = (arret < seuils.solMax) ? arret : seuils.solMax;
}

void afficherSeuils() {
  Serial.print("[SEUILS] Ventilo ON >= ");  Serial.print(tVentiloOn, 1);
  Serial.print(" C (OFF <= ");              Serial.print(tVentiloOff, 1);
  Serial.print(") ou HR >= ");              Serial.print(hrVentiloOn, 0);
  Serial.print(" % (OFF <= ");              Serial.print(hrVentiloOff, 0);
  Serial.print(") | Alerte >= ");           Serial.print(tCritique, 1);
  Serial.print(" C | Arrosage si sol <= "); Serial.print(solArroserSous, 0);
  Serial.print(" %, arret a ");             Serial.print(solArretAuDessus, 0);
  Serial.println(" %");
}

// Au demarrage : seuils enregistres en EEPROM, sinon valeurs par defaut.
void chargerSeuils() {
  Seuils lu;
  EEPROM.get(SEUILS_ADRESSE, lu);
  if (lu.magic == SEUILS_MAGIC && tMaxValide(lu.tMax) && hrMaxValide(lu.hrMax) &&
      solMinValide(lu.solMin) && solMaxValide(lu.solMax, lu.solMin)) {
    seuils = lu;
    Serial.println("[SEUILS] Charges depuis l'EEPROM.");
  } else {
    Serial.println("[SEUILS] Aucun seuil enregistre : valeurs par defaut en attendant l'application.");
  }
  calculerSeuils();
  afficherSeuils();
}

// Lit le nombre qui suit "cle" dans la reponse (ex. " t_max=35.5").
bool lireNombre(const String& reponse, const char* cle, float& valeur) {
  int i = reponse.indexOf(cle);
  if (i < 0) return false;
  i += strlen(cle);
  int j = i;
  while (j < (int)reponse.length() &&
         (isDigit(reponse[j]) || reponse[j] == '.' || reponse[j] == '-')) {
    j++;
  }
  if (j == i) return false;
  valeur = reponse.substring(i, j).toFloat();
  return true;
}

void signalerRejet(const char* nom, float valeur) {
  Serial.print("[SEUILS] Valeur ignoree (hors plage) : ");
  Serial.print(nom);
  Serial.print("=");
  Serial.println(valeur);
}

bool different(float a, float b) { return fabs(a - b) > 0.01; }

// Applique les seuils recus ; n'ecrit l'EEPROM que s'ils ont change.
void appliquerSeuils(const String& reponse) {
  float tMax = seuils.tMax, hrMax = seuils.hrMax;
  float solMin = seuils.solMin, solMax = seuils.solMax;
  float v;

  if (lireNombre(reponse, " t_max=", v)) {
    if (tMaxValide(v)) tMax = v; else signalerRejet("t_max", v);
  }
  if (lireNombre(reponse, " hr_max=", v)) {
    if (hrMaxValide(v)) hrMax = v; else signalerRejet("hr_max", v);
  }
  if (lireNombre(reponse, " sol_min=", v)) {
    if (solMinValide(v)) solMin = v; else signalerRejet("sol_min", v);
  }
  if (lireNombre(reponse, " sol_max=", v)) {
    if (solMaxValide(v, solMin)) solMax = v; else signalerRejet("sol_max", v);
  }
  // sol_max absent ou devenu trop proche de sol_min : pas de plafond
  if (!solMaxValide(solMax, solMin)) solMax = 100.0;

  if (!different(tMax, seuils.tMax) && !different(hrMax, seuils.hrMax) &&
      !different(solMin, seuils.solMin) && !different(solMax, seuils.solMax)) {
    return;   // rien de nouveau : on n'use pas l'EEPROM
  }

  seuils.tMax = tMax;
  seuils.hrMax = hrMax;
  seuils.solMin = solMin;
  seuils.solMax = solMax;
  seuils.magic = SEUILS_MAGIC;
  calculerSeuils();
  EEPROM.put(SEUILS_ADRESSE, seuils);
  Serial.println("[SEUILS] Nouveaux seuils recus de l'application, enregistres.");
  afficherSeuils();
}

bool commandeAT(const String& commande,
                const char* attendu,
                unsigned long delaiMs = 5000,
                bool masquerCommande = false) {
  while (espSerial.available()) espSerial.read();

  if (masquerCommande) {
    Serial.println(">> commande masquee (mot de passe)");
  } else if (!silencieux) {
    Serial.print(">> ");
    Serial.println(commande);
  }

  espSerial.println(commande);
  return attendreReponse(attendu, delaiMs);
}

bool connecterWiFi() {
  derniereTentativeWifi = millis();
  if (!commandeAT("AT+CWMODE=1", "OK")) return false;

  String commande = "AT+CWJAP=\"";
  commande += WIFI_SSID;
  commande += "\",\"";
  commande += WIFI_PASSWORD;
  commande += "\"";

  Serial.print("Connexion au Wi-Fi : ");
  Serial.println(WIFI_SSID);

  if (!commandeAT(commande, "OK", 30000, true)) return false;

  // Affiche l'adresse IP recue par l'ESP-01
  return commandeAT("AT+CIFSR", "OK", 5000);
}

// Une requete GET vers le relais du PC. Avec avecMesures = false, elle sert
// seulement a recuperer les commandes de l'application (reponse "ok 0 ...").
bool envoyerAuRelais(bool avecMesures) {
  String requete = "GET /ingest?key=";
  requete += API_KEY_ESP32;
  requete += "&zone=";
  requete += ZONE;
  // Sans DHT22 valide on envoie quand meme le reste : la requete sert aussi
  // a recuperer les commandes de l'application.
  if (avecMesures && !isnan(temperature) && !isnan(humiditeAir)) {
    requete += "&temperature=";
    requete += String(temperature, 2);
    requete += "&air_humidity=";
    requete += String(humiditeAir, 2);
  }
#if ENVOYER_SOL_ET_GAZ
  if (avecMesures) {
  // Noms deja connus du relais et du backend (LIMITS de http_bridge) :
  //   humidity = humidite du sol (%), co2 = capteur de gaz (valeur brute ADC, pas des ppm)
  if (solPourcent >= 0) {
    requete += "&humidity=";
    requete += solPourcent;
  }
  if (millis() >= PRECHAUFFE_GAZ_MS) {
    requete += "&co2=";
    requete += gazBrut;
  }
  // luminosity = lumiere relative en % (pas des lux)
  requete += "&luminosity=";
  requete += lumPourcent;
  }
#endif
  // water_level = niveau du reservoir en % (deja connu du relais et du backend)
  if (avecMesures && niveauEau >= 0) {
    requete += "&water_level=";
    requete += niveauEau;
  }
  requete += " HTTP/1.0\r\nHost: ";
  requete += MQTT_HOST;
  requete += "\r\n\r\n";

  String connexion = "AT+CIPSTART=\"TCP\",\"";
  connexion += MQTT_HOST;
  connexion += "\",";
  connexion += BRIDGE_PORT;

  if (!silencieux) {
    Serial.print("Envoi au relais ");
    Serial.print(MQTT_HOST);
    Serial.print(":");
    Serial.println(BRIDGE_PORT);
  }

  bool ok = false;
  if (commandeAT(connexion, "OK", 8000)) {
    // L'ESP-01 repond par > lorsqu'il est pret pour le contenu.
    if (commandeAT("AT+CIPSEND=" + String(requete.length()), ">", 5000)) {
      espSerial.print(requete);
      // On lit toute la reponse jusqu'a la fermeture ("CLOSED") pour recuperer
      // les commandes de l'application, ex. : "ok 5 fan=on pump=off".
      String reponseRelais;
      attendreReponse("CLOSED", 8000, &reponseRelais);
      // 200 OK = accepte (401/400 = cle ou valeur refusee).
      ok = reponseRelais.indexOf("200 OK") >= 0;
      if (ok) {
        appliquerCommande(reponseRelais, " fan=", "Ventilateur", modeVentilo, debutManuelVentilo);
        appliquerCommande(reponseRelais, " pump=", "Pompe", modePompe, debutManuelPompe);
        appliquerSeuils(reponseRelais);
      }
    }
  }

  // Ferme la connexion (peut repondre ERROR si le relais l'a deja fermee : sans importance).
  espSerial.println("AT+CIPCLOSE");
  echangeEnCours = true;
  attendreMs(300);
  echangeEnCours = false;
  while (espSerial.available()) espSerial.read();
  return ok;
}

// ===================================================================
// Affichage
// ===================================================================
void afficherEtat() {
  Serial.print("T: ");
  if (isnan(temperature)) Serial.print("--"); else Serial.print(temperature, 1);
  Serial.print(" C | HR: ");
  if (isnan(humiditeAir)) Serial.print("--"); else Serial.print(humiditeAir, 1);
  Serial.print(" % | Sol: ");
  if (solPourcent < 0) Serial.print("--"); else Serial.print(solPourcent);
  Serial.print(" % (brut ");
  Serial.print(solBrut);
  Serial.print(") | Gaz brut: ");
  Serial.print(gazBrut);
  if (millis() < PRECHAUFFE_GAZ_MS) Serial.print(" (prechauffe)");
  Serial.print(" | Lum: ");
  Serial.print(lumPourcent);
  Serial.print(" % | Eau: ");
  if (niveauEau < 0) Serial.print("--");
  else { Serial.print(niveauEau); Serial.print(" % ("); Serial.print(distanceEau, 1); Serial.print(" cm)"); }
  Serial.print(" | Ventilo: ");
  Serial.print(ventiloOn ? "ON" : "OFF");
  Serial.print(modeVentilo == MODE_AUTO ? " (auto)" : " (appli)");
  Serial.print(" | Pompe: ");
  Serial.print(pompeOn ? "ON" : "OFF");
  Serial.print(modePompe == MODE_AUTO ? " (auto)" : " (appli)");
  Serial.println();

  if (isnan(temperature)) {
    Serial.println("Lecture DHT22 echouee : verifie son cablage sur A0.");
  }
  if (solPourcent < 0) {
    Serial.println("Capteur de sol hors plage : verifie son cablage sur A1 (pompe bloquee).");
  }
  if (niveauEau < 0) {
    Serial.println("Ultrasons : pas d'echo, verifie Trig sur D9 et Echo sur D10 (HC-SR04 en 5V).");
  }
}

// ===================================================================
// Programme principal
// ===================================================================
void setup() {
  // Actionneurs en premier : etat sur des la mise sous tension
  initialiserActionneurs();

  Serial.begin(115200);
  espSerial.begin(115200);
  analogReadResolution(12);
  dht.begin();
  pinMode(PIN_TRIG, OUTPUT);
  digitalWrite(PIN_TRIG, LOW);
  pinMode(PIN_ECHO, INPUT);

  delay(1500);
  Serial.println("\nSerre : DHT22 + sol + gaz + niveau d'eau | ventilo + pompe + buzzer + LED | ESP-01 -> relais HTTP");

  // Avant toute regulation : derniers seuils recus de l'application
  chargerSeuils();

  initialiserEsp();
}

// Detecte l'ESP-01 puis se connecte au Wi-Fi. Appelee au demarrage, puis toutes
// les 60 s tant que l'ESP-01 ne repond pas (alimentation instable, module
// branche apres coup...) : plus besoin d'appuyer sur RESET.
void initialiserEsp() {
  derniereTentativeEsp = millis();
  espPresent = commandeAT("AT", "OK", 3000);
  if (!espPresent) {
    Serial.println("Pas de reponse AT. Verifie alimentation 3,3 V, GND commun et TX/RX.");
    Serial.println("=> Mode local : la regulation continue sans reseau. Nouvel essai dans 60 s.");
    return;
  }
  Serial.println("ESP-01 detecte.");

  commandeAT("ATE0", "OK");
  commandeAT("AT+CIPMUX=0", "OK");   // une seule connexion TCP a la fois

  wifiOk = connecterWiFi();
  if (wifiOk) {
    Serial.println("Wi-Fi connecte.");
  } else {
    Serial.println("Echec Wi-Fi (secrets.h ? reseau 2,4 GHz ?). Mode local, nouvel essai dans 60 s.");
  }
}

void loop() {
  // Toujours en premier : la serre est pilotee a chaque tour de boucle.
  servirActionneurs();

  if (millis() - dernierEnvoi < PERIODE_MS) return;
  dernierEnvoi = millis();

  bool avecMesures = (millis() - dernierEnvoiMesures >= PERIODE_MESURES_MS);
  if (avecMesures) {
    dernierEnvoiMesures = millis();
    afficherEtat();
  }

  // Reseau : uniquement quand les actionneurs ont ete servis
  if (!espPresent) {
    if (millis() - derniereTentativeEsp >= RETRY_WIFI_MS) {
      Serial.println("Nouvelle tentative de detection de l'ESP-01...");
      initialiserEsp();
    }
    return;
  }

  if (!wifiOk) {
    if (millis() - derniereTentativeWifi >= RETRY_WIFI_MS) {
      Serial.println("Nouvelle tentative Wi-Fi...");
      wifiOk = connecterWiFi();
      if (wifiOk) Serial.println("Wi-Fi reconnecte.");
    }
    return;
  }

  silencieux = !avecMesures;   // pas de detail AT pour les simples demandes de commandes
  bool envoiOk = envoyerAuRelais(avecMesures);
  silencieux = false;

  if (envoiOk) {
    echecsConsecutifs = 0;
    if (avecMesures) Serial.println("Mesures envoyees.");
  } else {
    echecsConsecutifs++;
    Serial.print("Envoi echoue (");
    Serial.print(echecsConsecutifs);
    Serial.println("). Verifie MQTT_HOST, le port 8081 et le pare-feu.");
    if (echecsConsecutifs >= 3) {
      Serial.println("Reconnexion Wi-Fi...");
      wifiOk = connecterWiFi();
      echecsConsecutifs = 0;
    }
  }
}