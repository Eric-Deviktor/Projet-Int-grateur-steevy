-- ============================================================
-- 10_refill_pump.sql
-- Differentiate between refill pump (for reservoir) and 
-- supply/irrigation pumps (for zones)
-- ============================================================

-- ------------------------------------------------------------
-- Add new actuator type for refill pump
-- ------------------------------------------------------------
ALTER TYPE actuator_type ADD VALUE IF NOT EXISTS 'refill_pump';

-- ------------------------------------------------------------
-- Update existing pumps to have specific purposes:
--   - bbbb0001 = Pompe Irrigation Serre (supply pump for greenhouse)
--   - bbbb0004 = Pompe Irrigation Extérieur (supply pump for outdoor)
--   - Add a refill pump for reservoir
-- ------------------------------------------------------------

-- Rename the existing pumps to be clear they are supply/irrigation pumps
UPDATE actuators 
SET name = 'Pompe Irrigation Serre (Supply)',
    type = 'pump'
WHERE id = 'bbbb0001-0000-0000-0000-000000000001';

UPDATE actuators 
SET name = 'Pompe Irrigation Extérieur (Supply)',
    type = 'pump'
WHERE id = 'bbbb0004-0000-0000-0000-000000000004';

-- Add a refill pump for the water reservoir (zone serre since reservoir is shared)
INSERT INTO actuators (id, name, type, status, zone)
VALUES (
    'bbbb0005-0000-0000-0000-000000000005',
    'Pompe Remplissage Réservoir (Refill)',
    'refill_pump',
    'off',
    'serre'  -- Reservoir is in serre zone
)
ON CONFLICT (id) DO NOTHING;

-- ------------------------------------------------------------
-- Update the alert trigger function to handle refill pump
-- when water_level is low (trigger refill pump)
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

        -- For water_level low, trigger the refill pump (any zone)
        IF v_sensor.type = 'water_level' THEN
            SELECT id INTO v_actuator_id
            FROM actuators
            WHERE type = 'refill_pump'
            LIMIT 1;
        ELSE
            -- For humidity low, trigger the supply pump in SAME ZONE
            SELECT id INTO v_actuator_id
            FROM actuators
            WHERE zone = v_sensor.zone
              AND type = 'pump'::actuator_type
            LIMIT 1;
        END IF;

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
-- Add helpful comment
-- ------------------------------------------------------------
COMMENT ON TABLE actuators IS 'Actuators: pump=irrigation/supply pump, refill_pump=reservoir refill pump, ventilation=fan, lighting=grow lights';
