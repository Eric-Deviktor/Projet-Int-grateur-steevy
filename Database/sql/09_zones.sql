-- ============================================================
-- 09_zones.sql
-- Add multi-zone support: serre (greenhouse) and exterieur (outdoor)
-- Each sensor and actuator now belongs to a zone.
-- The pump trigger picks the actuator from the same zone as the sensor.
-- ============================================================

-- ------------------------------------------------------------
-- ENUM: zone
-- ------------------------------------------------------------
DO $$ BEGIN
    CREATE TYPE zone AS ENUM ('serre', 'exterieur');
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

-- ------------------------------------------------------------
-- Add zone column to sensors
-- ------------------------------------------------------------
ALTER TABLE sensors
    ADD COLUMN IF NOT EXISTS zone zone NOT NULL DEFAULT 'serre';

-- ------------------------------------------------------------
-- Add zone column to actuators
-- ------------------------------------------------------------
ALTER TABLE actuators
    ADD COLUMN IF NOT EXISTS zone zone NOT NULL DEFAULT 'serre';

-- ------------------------------------------------------------
-- Backfill existing sample data
--   - Soil humidity sensor (Parcelle A) → exterieur
--   - All other existing sensors stay in 'serre'
--   - Existing pump stays in 'serre' (irrigation pump)
-- ------------------------------------------------------------
UPDATE sensors
SET zone = 'serre'
WHERE id IN (
    'aaaa0002-0000-0000-0000-000000000002',  -- Temperature
    'aaaa0003-0000-0000-0000-000000000003',  -- CO2
    'aaaa0004-0000-0000-0000-000000000004',  -- Luminosity
    'aaaa0005-0000-0000-0000-000000000005',  -- Water level (réservoir partagé)
    'aaaa0006-0000-0000-0000-000000000006'   -- Air humidity
);

-- ------------------------------------------------------------
-- Add a second soil humidity sensor for the outdoor zone
-- ------------------------------------------------------------
INSERT INTO sensors (id, name, type, unit, location, zone, is_active)
VALUES (
    'aaaa0007-0000-0000-0000-000000000007',
    'Capteur Humidité Sol Extérieur',
    'humidity',
    '%',
    'Air Libre',
    'exterieur',
    TRUE
)
ON CONFLICT (id) DO NOTHING;

-- Move the original soil humidity sensor to the greenhouse
UPDATE sensors SET zone = 'serre', name = 'Capteur Humidité Sol Serre', location = 'Serre 1'
WHERE id = 'aaaa0001-0000-0000-0000-000000000001';

-- ------------------------------------------------------------
-- Add a second pump for the outdoor zone
-- ------------------------------------------------------------
INSERT INTO actuators (id, name, type, status, zone)
VALUES (
    'bbbb0004-0000-0000-0000-000000000004',
    'Pompe Irrigation Extérieur',
    'pump',
    'off',
    'exterieur'
)
ON CONFLICT (id) DO NOTHING;

-- Rename and zone the existing pump to greenhouse
UPDATE actuators SET zone = 'serre', name = 'Pompe Irrigation Serre'
WHERE id = 'bbbb0001-0000-0000-0000-000000000001';

-- ------------------------------------------------------------
-- Add a status log row for the new sensor
-- ------------------------------------------------------------
INSERT INTO sensor_status_logs (sensor_id, status, reason, logged_at)
VALUES
    ('aaaa0007-0000-0000-0000-000000000007', 'online', 'Initial registration (outdoor zone)', NOW())
ON CONFLICT DO NOTHING;

-- ------------------------------------------------------------
-- Replace fn_check_threshold_and_alert to pick the actuator
-- in the SAME ZONE as the sensor that triggered the alert.
-- ------------------------------------------------------------
CREATE OR REPLACE FUNCTION fn_check_threshold_and_alert()
RETURNS TRIGGER AS $$
DECLARE
    v_threshold     thresholds%ROWTYPE;
    v_sensor        sensors%ROWTYPE;
    v_alert_type    alert_type;
    v_severity      alert_severity;
    v_message       TEXT;
    v_actuator_id   UUID;
BEGIN
    SELECT * INTO v_sensor FROM sensors WHERE id = NEW.sensor_id;
    SELECT * INTO v_threshold FROM thresholds WHERE sensor_type = v_sensor.type;

    IF NOT FOUND THEN
        RETURN NEW;
    END IF;

    -- Lower bound
    IF v_threshold.min_value IS NOT NULL AND NEW.value < v_threshold.min_value THEN
        CASE v_sensor.type
            WHEN 'humidity'      THEN v_alert_type := 'low_humidity';
            WHEN 'temperature'   THEN v_alert_type := 'low_temperature';
            WHEN 'luminosity'    THEN v_alert_type := 'low_luminosity';
            WHEN 'water_level'   THEN v_alert_type := 'low_water_level';
            ELSE RETURN NEW;
        END CASE;

        v_severity := 'high';
        v_message  := 'Sensor ' || v_sensor.name || ' value ' || NEW.value ||
                      ' ' || v_sensor.unit || ' is below minimum threshold of ' ||
                      v_threshold.min_value || ' ' || v_sensor.unit ||
                      ' (zone: ' || v_sensor.zone || ').';

        -- Pick actuator in SAME ZONE
        SELECT id INTO v_actuator_id
        FROM actuators
        WHERE zone = v_sensor.zone
          AND type = CASE v_sensor.type
                        WHEN 'humidity'   THEN 'pump'::actuator_type
                        WHEN 'luminosity' THEN 'lighting'::actuator_type
                        ELSE NULL
                     END
        LIMIT 1;

        INSERT INTO alerts (sensor_id, actuator_id, type, message, severity)
        VALUES (NEW.sensor_id, v_actuator_id, v_alert_type, v_message, v_severity);
    END IF;

    -- Upper bound
    IF v_threshold.max_value IS NOT NULL AND NEW.value > v_threshold.max_value THEN
        CASE v_sensor.type
            WHEN 'temperature'  THEN v_alert_type := 'high_temperature';
            WHEN 'air_humidity' THEN v_alert_type := 'high_air_humidity';
            WHEN 'co2'          THEN v_alert_type := 'high_co2';
            ELSE RETURN NEW;
        END CASE;

        v_severity := 'high';
        v_message  := 'Sensor ' || v_sensor.name || ' value ' || NEW.value ||
                      ' ' || v_sensor.unit || ' exceeded maximum threshold of ' ||
                      v_threshold.max_value || ' ' || v_sensor.unit ||
                      ' (zone: ' || v_sensor.zone || ').';

        -- Ventilation only exists in greenhouse → fall back if not found
        SELECT id INTO v_actuator_id
        FROM actuators
        WHERE type = 'ventilation'
          AND (zone = v_sensor.zone OR zone = 'serre')
        ORDER BY (zone = v_sensor.zone) DESC
        LIMIT 1;

        INSERT INTO alerts (sensor_id, actuator_id, type, message, severity)
        VALUES (NEW.sensor_id, v_actuator_id, v_alert_type, v_message, v_severity);
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- ------------------------------------------------------------
-- Helpful indexes
-- ------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_sensors_zone   ON sensors(zone);
CREATE INDEX IF NOT EXISTS idx_actuators_zone ON actuators(zone);
