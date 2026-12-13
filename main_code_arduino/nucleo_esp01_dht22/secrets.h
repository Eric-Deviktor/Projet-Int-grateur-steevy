//secrets.h

#pragma once

#define WIFI_SSID "WvK"
#define WIFI_PASSWORD "1234567899"

#define MQTT_HOST "10.131.15.249"
#define MQTT_PORT 1883
#define MQTT_CLIENT_ID "agrismart-nucleo"
#define MQTT_USERNAME ""
#define MQTT_PASSWORD ""

// HTTP -> MQTT BRIDGE(the PC, same IP as MQTT_HOST), key = API_KEY_ESP32 from Backend/.env
#define BRIDGE_PORT 8081
#define API_KEY_ESP32 "5-vU7ArlmigoXj-fEDlLd-1gJ_cCsPjF"