// secrets.example.h — copy to secrets.h and edit.
// secrets.h is gitignored so your Wi-Fi/MQTT credentials never leak.

#pragma once

// --- Wi-Fi ---
//#define WIFI_SSID         "touche_pas_à_ma_box" // Box de Thibaud
// #define WIFI_SSID         "Unkown Network" // Box de Steevy
#define WIFI_SSID         "MTN HomeBox_964553" // Box Landry
//#define WIFI_PASSWORD     "Thiber@2007."    // Mdp de Thibaud
// #define WIFI_PASSWORD     "Bag0fa345561.."     // Mdp de Steevy
#define WIFI_PASSWORD     "25087CBF"     // Mdp de Landry

// --- MQTT broker (the LAN IP of the Mac running Mosquitto + Django) ---
#define MQTT_HOST         "192.168.1.114"
#define MQTT_PORT         1883
#define MQTT_CLIENT_ID    "agrismart-esp32"
// Optional auth (leave empty if your broker is open on LAN)
#define MQTT_USERNAME     ""
#define MQTT_PASSWORD     ""

// HTTP -> MQTT bridge (for ESP-01 with AT 1.x): same IP as MQTT_HOST
#define BRIDGE_PORT     8081
#define API_KEY_ESP32   "copy-from-Backend/.env"
