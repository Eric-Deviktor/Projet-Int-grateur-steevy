#ifndef LCD_H
#define LCD_H

#include <Wire.h>
#include <LiquidCrystal_I2C.h>

// I2C LCD on ESP32 - SDA=GPIO 21, SCL=GPIO 22 (default I2C pins)
// Initialize Wire with custom pins for ESP32
LiquidCrystal_I2C lcd(0x27, 16, 2);  // I2C address 0x27, 16 chars, 2 lines

// Icons and symbols (custom chars could be added here)
#define DEGREE_CHAR (char)223  // ° symbol

void initialiserLCD() {
  Wire.begin(21, 22);  // SDA = GPIO 21, SCL = GPIO 22 for ESP32
  lcd.init();
  lcd.backlight();
  lcd.clear();
  lcd.print("AGRI SMART");
  lcd.setCursor(0, 1);
  lcd.print("Starting...");
  delay(1500);
}

// Helper to print fixed-width numbers
void printPaddedInt(int val, int width) {
  if (val < 10 && width >= 2) lcd.print('0');
  if (val < 100 && width >= 3) lcd.print('0');
  lcd.print(val);
}

// Main LCD refresh function - shows 4 rotating pages with useful info
// Call this every loop cycle, it handles its own timing internally
// Parameters: temp, hum, soil%, water%, lux, gas(ppm), fanDuty(0-255), pumpOn,
//             fanManual, lightManual, pumpManual, mqttConnected
void rafraichirAffichage(float t, float h, int sol, int niveau, int lux, int gas,
                         int fanDuty, bool pompeOn,
                         bool fanManual, bool lightManual, bool pumpManual,
                         bool mqttConnected) {
  static unsigned long lastUpdate = 0;
  static uint8_t page = 0;           // 0,1,2,3 = 4 pages
  static const unsigned long PAGE_INTERVAL = 3000; // 3 seconds per page

  // Check if we need to switch page
  if (millis() - lastUpdate > PAGE_INTERVAL) {
    page = (page + 1) % 4;  // Cycle through 4 pages
    lastUpdate = millis();
    lcd.clear();
  }

  // Calculate fan speed percentage
  int fanPercent = (fanDuty * 100) / 255;

  switch (page) {
    case 0:  // Page 1: Temperature & Humidity + Network status
      lcd.setCursor(0, 0);
      lcd.print("T:");
      if (isnan(t)) {
        lcd.print("--");
      } else {
        lcd.print((int)t);
        lcd.print(DEGREE_CHAR);
        lcd.print("C");
      }
      lcd.print(" H:");
      if (isnan(h)) {
        lcd.print("--");
      } else {
        lcd.print((int)h);
        lcd.print("%");
      }

      lcd.setCursor(0, 1);
      // WiFi/MQTT status indicator
      lcd.print(mqttConnected ? "[MQTT OK] " : "[OFFLINE] ");
      // Fan indicator if running
      if (fanPercent > 0) {
        lcd.print("F:");
        lcd.print(fanPercent);
        lcd.print("%");
      }
      break;

    case 1:  // Page 2: Light & Gas (MQ2) - most critical for safety
      lcd.setCursor(0, 0);
      lcd.print("LUM:");
      printPaddedInt(lux, 4);
      lcd.print("lx");

      lcd.setCursor(0, 1);
      lcd.print("GAZ:");
      printPaddedInt(gas, 4);
      lcd.print("ppm");
      // Alert if gas is high
      if (gas > 1000) {
        lcd.print(" ALERT!");
      } else if (gas > 500) {
        lcd.print(" WARN");
      }
      break;

    case 2:  // Page 3: Soil & Water + Pump status + Mode
      lcd.setCursor(0, 0);
      lcd.print("SOL:");
      printPaddedInt(sol, 3);
      lcd.print("%");
      lcd.setCursor(8, 0);
      lcd.print(pumpManual ? "[M]" : "[A]");

      lcd.setCursor(0, 1);
      lcd.print("POMPE:");
      lcd.print(pompeOn ? "ON " : "OFF");
      lcd.print(" ");
      // Show water level
      printPaddedInt(niveau, 3);
      lcd.print("%");
      break;

    case 3:  // Page 4: All actuators modes
      lcd.setCursor(0, 0);
      lcd.print("MODES:");
      lcd.print("F");
      lcd.print(fanManual ? "M" : "A");
      lcd.print(" L");
      lcd.print(lightManual ? "M" : "A");
      lcd.print(" P");
      lcd.print(pumpManual ? "M" : "A");

      lcd.setCursor(0, 1);
      lcd.print("VENT:");
      if (fanPercent == 0) {
        lcd.print("OFF");
      } else {
        lcd.print(fanPercent);
        lcd.print("%");
      }
      lcd.setCursor(9, 1);
      lcd.print("L:");
      lcd.print(lightManual ? "M" : "A");
      break;
  }
}

// Multi-zone LCD refresh function - shows 2-zone info with refill pump status
void rafrachirAffichageMultiZone(float t, float h, int solSerre, int solExterieur, int niveau, int lux, int gas,
                                 int fanDuty, bool pompeSerreOn, bool pompeExterieurOn, bool pompeRefillOn,
                                 bool fanManual, bool lightManual, bool pumpSerreManual, bool pumpExterieurManual,
                                 bool pumpRefillManual, bool mqttConnected) {
  static unsigned long lastUpdate = 0;
  static uint8_t page = 0;
  static const unsigned long PAGE_INTERVAL = 3000; // 3 seconds per page

  if (millis() - lastUpdate > PAGE_INTERVAL) {
    page = (page + 1) % 4;
    lastUpdate = millis();
  }

  int fanPercent = (fanDuty * 100) / 255;

  // Only update display on page change to avoid flicker
  static uint8_t lastPage = 255;
  if (page != lastPage) {
    lastPage = page;
    lcd.clear();
  }

  lcd.setCursor(0, 0);

  switch (page) {
    case 0:  // Temperature & Humidity
      lcd.print("T:");
      lcd.print((int)t);
      lcd.print("C");
      lcd.setCursor(8, 0);
      lcd.print("H:");
      lcd.print((int)h);
      lcd.print("%");

      lcd.setCursor(0, 1);
      lcd.print(mqttConnected ? "[ON] " : "[OFF] ");
      if (fanPercent > 0) {
        lcd.print("F:");
        lcd.print(fanPercent);
        lcd.print("%");
      }
      break;

    case 1:  // Soil humidity both zones
      lcd.print("SOL S:");
      printPaddedInt(solSerre, 3);
      lcd.print("%");
      lcd.setCursor(0, 1);
      lcd.print("SOL E:");
      printPaddedInt(solExterieur, 3);
      lcd.print("%");
      break;

    case 2:  // Water level & Pumps status
      lcd.print("EAU:");
      printPaddedInt(niveau, 3);
      lcd.print("%");
      lcd.setCursor(10, 0);
      lcd.print(pompeRefillOn ? "R:ON" : "R:--");

      lcd.setCursor(0, 1);
      lcd.print("P");
      lcd.print(pompeSerreOn ? "S" : "-");
      lcd.print(pompeExterieurOn ? "E" : "-");
      lcd.print(pompeRefillOn ? "R" : "-");
      lcd.print(" ");
      lcd.print(pumpSerreManual || pumpExterieurManual || pumpRefillManual ? "[M]" : "[A]");
      break;

    case 3:  // Modes summary
      lcd.print("MODES:");
      lcd.print("F");
      lcd.print(fanManual ? "M" : "A");
      lcd.print(" L");
      lcd.print(lightManual ? "M" : "A");
      lcd.print(" P");
      lcd.print((pumpSerreManual || pumpExterieurManual) ? "M" : "A");

      lcd.setCursor(0, 1);
      lcd.print("REFILL:");
      lcd.print(pumpRefillManual ? "MAN" : "AUTO");
      break;
  }
}

#endif