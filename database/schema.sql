-- Multi-Modal Global Supply Chain Carbon Audit & Dynamic Logistics Matrix
-- 3NF schema + constraints + triggers + composite B-Tree indexes + views
PRAGMA foreign_keys = ON;

-- Lookup: GLEC emission factors (gCO2e per tonne-km), one row per mode+fuel
CREATE TABLE emission_factors (
  transport_mode TEXT NOT NULL CHECK (transport_mode IN ('Road','Rail','Sea','Air')),
  fuel_type      TEXT NOT NULL,
  factor_g_tkm   REAL NOT NULL CHECK (factor_g_tkm > 0),
  PRIMARY KEY (transport_mode, fuel_type)
);

CREATE TABLE customers (
  customer_id   INTEGER PRIMARY KEY,
  customer_name TEXT NOT NULL UNIQUE
);

CREATE TABLE carriers (
  carrier_id     INTEGER PRIMARY KEY,
  carrier_name   TEXT NOT NULL UNIQUE,
  transport_mode TEXT NOT NULL,
  fuel_type      TEXT NOT NULL,
  FOREIGN KEY (transport_mode, fuel_type) REFERENCES emission_factors(transport_mode, fuel_type)
);

CREATE TABLE shipments (
  shipment_id         INTEGER PRIMARY KEY,
  customer_id         INTEGER NOT NULL REFERENCES customers(customer_id) ON DELETE RESTRICT,
  origin              TEXT NOT NULL,
  destination         TEXT NOT NULL,
  total_weight_tonnes REAL NOT NULL CHECK (total_weight_tonnes > 0),
  created_at          TEXT NOT NULL DEFAULT (datetime('now')),
  CHECK (origin <> destination)
);

CREATE TABLE transit_legs (
  leg_id         INTEGER PRIMARY KEY,
  shipment_id    INTEGER NOT NULL REFERENCES shipments(shipment_id) ON DELETE CASCADE,
  carrier_id     INTEGER NOT NULL REFERENCES carriers(carrier_id) ON DELETE RESTRICT,
  distance_km    REAL NOT NULL CHECK (distance_km > 0),
  payload_tonnes REAL NOT NULL CHECK (payload_tonnes > 0)
);

CREATE TABLE carbon_emissions (
  emission_id   INTEGER PRIMARY KEY,
  leg_id        INTEGER NOT NULL UNIQUE REFERENCES transit_legs(leg_id) ON DELETE CASCADE,
  co2e_kg       REAL NOT NULL CHECK (co2e_kg >= 0),
  calculated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Candidate routes evaluated by the Dynamic Logistics Matrix
CREATE TABLE route_options (
  route_id       TEXT PRIMARY KEY,
  origin         TEXT NOT NULL,
  destination    TEXT NOT NULL,
  primary_mode   TEXT NOT NULL,
  cost_usd       REAL NOT NULL CHECK (cost_usd > 0),
  lead_time_hrs  REAL NOT NULL CHECK (lead_time_hrs > 0),
  co2e_kg        REAL NOT NULL CHECK (co2e_kg >= 0)
);

-- Module 1: staging table (raw telemetry in mixed units)
CREATE TABLE staging_telemetry (
  stage_id      INTEGER PRIMARY KEY,
  shipment_id   INTEGER,
  carrier_id    INTEGER,
  distance      REAL,
  distance_unit TEXT,   -- km | mi | nmi
  payload       REAL,
  payload_unit  TEXT,   -- t | kg | lb
  status        TEXT NOT NULL DEFAULT 'PENDING',
  reason        TEXT,
  received_at   TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE audit_log (
  audit_id   INTEGER PRIMARY KEY,
  event      TEXT NOT NULL,
  detail     TEXT NOT NULL,
  logged_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Materialized-view substitute: per-customer Scope 3 totals, kept fresh by triggers
CREATE TABLE mv_customer_scope3 (
  customer_id INTEGER PRIMARY KEY REFERENCES customers(customer_id) ON DELETE CASCADE,
  total_co2e_kg REAL NOT NULL,
  leg_count     INTEGER NOT NULL,
  refreshed_at  TEXT NOT NULL
);

-- Module 4: composite B-Tree indexes
CREATE INDEX idx_route_lookup  ON route_options (origin, destination, primary_mode);
CREATE INDEX idx_legs_ship_leg ON transit_legs (shipment_id, leg_id);
CREATE INDEX idx_ship_customer ON shipments (customer_id);
CREATE INDEX idx_legs_carrier  ON transit_legs (carrier_id);

-- Module 3: carbon calculation triggers
-- CO2e(kg) = distance_km * payload_tonnes * factor(g/tkm) / 1000
CREATE TRIGGER trg_leg_insert AFTER INSERT ON transit_legs
BEGIN
  INSERT INTO carbon_emissions (leg_id, co2e_kg)
  SELECT NEW.leg_id, NEW.distance_km * NEW.payload_tonnes * f.factor_g_tkm / 1000.0
  FROM carriers c JOIN emission_factors f
    ON f.transport_mode = c.transport_mode AND f.fuel_type = c.fuel_type
  WHERE c.carrier_id = NEW.carrier_id;
END;

CREATE TRIGGER trg_leg_update AFTER UPDATE OF distance_km, payload_tonnes, carrier_id ON transit_legs
BEGIN
  UPDATE carbon_emissions
  SET co2e_kg = NEW.distance_km * NEW.payload_tonnes * (
        SELECT f.factor_g_tkm FROM carriers c JOIN emission_factors f
          ON f.transport_mode = c.transport_mode AND f.fuel_type = c.fuel_type
        WHERE c.carrier_id = NEW.carrier_id) / 1000.0,
      calculated_at = datetime('now')
  WHERE leg_id = NEW.leg_id;
END;

-- Keep per-customer summary and audit trail fresh
CREATE TRIGGER trg_emission_insert AFTER INSERT ON carbon_emissions
BEGIN
  INSERT OR REPLACE INTO mv_customer_scope3
  SELECT s.customer_id, SUM(e.co2e_kg), COUNT(*), datetime('now')
  FROM carbon_emissions e JOIN transit_legs l ON l.leg_id = e.leg_id
  JOIN shipments s ON s.shipment_id = l.shipment_id
  WHERE s.customer_id = (SELECT s2.customer_id FROM transit_legs l2
        JOIN shipments s2 ON s2.shipment_id = l2.shipment_id WHERE l2.leg_id = NEW.leg_id)
  GROUP BY s.customer_id;
  INSERT INTO audit_log (event, detail)
  VALUES ('EMISSION_CALCULATED', 'Leg ' || NEW.leg_id || ' = ' || round(NEW.co2e_kg, 2) || ' kg CO2e');
END;

CREATE TRIGGER trg_emission_update AFTER UPDATE OF co2e_kg ON carbon_emissions
BEGIN
  INSERT OR REPLACE INTO mv_customer_scope3
  SELECT s.customer_id, SUM(e.co2e_kg), COUNT(*), datetime('now')
  FROM carbon_emissions e JOIN transit_legs l ON l.leg_id = e.leg_id
  JOIN shipments s ON s.shipment_id = l.shipment_id
  WHERE s.customer_id = (SELECT s2.customer_id FROM transit_legs l2
        JOIN shipments s2 ON s2.shipment_id = l2.shipment_id WHERE l2.leg_id = NEW.leg_id)
  GROUP BY s.customer_id;
  INSERT INTO audit_log (event, detail)
  VALUES ('EMISSION_RECALCULATED', 'Leg ' || NEW.leg_id || ' = ' || round(NEW.co2e_kg, 2) || ' kg CO2e');
END;

-- Module 1: sanitise staging rows, normalise units, load into production table
CREATE TRIGGER trg_stage_process AFTER INSERT ON staging_telemetry
BEGIN
  UPDATE staging_telemetry SET status = 'REJECTED',
    reason = CASE
      WHEN NEW.distance IS NULL OR NEW.payload IS NULL THEN 'Missing telemetry value'
      WHEN NEW.distance <= 0 OR NEW.payload <= 0 THEN 'Distance and payload must be positive'
      WHEN NEW.distance_unit NOT IN ('km','mi','nmi') THEN 'Unknown distance unit'
      WHEN NEW.payload_unit NOT IN ('t','kg','lb') THEN 'Unknown payload unit'
      WHEN NOT EXISTS (SELECT 1 FROM shipments WHERE shipment_id = NEW.shipment_id) THEN 'Unknown shipment'
      WHEN NOT EXISTS (SELECT 1 FROM carriers WHERE carrier_id = NEW.carrier_id) THEN 'Unknown carrier'
    END
  WHERE stage_id = NEW.stage_id AND (
       NEW.distance IS NULL OR NEW.payload IS NULL OR NEW.distance <= 0 OR NEW.payload <= 0
    OR NEW.distance_unit NOT IN ('km','mi','nmi') OR NEW.payload_unit NOT IN ('t','kg','lb')
    OR NOT EXISTS (SELECT 1 FROM shipments WHERE shipment_id = NEW.shipment_id)
    OR NOT EXISTS (SELECT 1 FROM carriers WHERE carrier_id = NEW.carrier_id));

  INSERT INTO transit_legs (shipment_id, carrier_id, distance_km, payload_tonnes)
  SELECT NEW.shipment_id, NEW.carrier_id,
    NEW.distance * CASE NEW.distance_unit WHEN 'mi' THEN 1.609344 WHEN 'nmi' THEN 1.852 ELSE 1 END,
    NEW.payload  * CASE NEW.payload_unit  WHEN 'kg' THEN 0.001 WHEN 'lb' THEN 0.000453592 ELSE 1 END
  WHERE (SELECT status FROM staging_telemetry WHERE stage_id = NEW.stage_id) = 'PENDING';

  UPDATE staging_telemetry SET status = 'LOADED'
  WHERE stage_id = NEW.stage_id AND status = 'PENDING';
END;

-- Views
CREATE VIEW v_leg_report AS
SELECT l.leg_id, s.shipment_id, cu.customer_name, s.origin, s.destination,
       c.carrier_name, c.transport_mode, c.fuel_type,
       l.distance_km, l.payload_tonnes, f.factor_g_tkm, e.co2e_kg
FROM transit_legs l
JOIN shipments s ON s.shipment_id = l.shipment_id
JOIN customers cu ON cu.customer_id = s.customer_id
JOIN carriers c ON c.carrier_id = l.carrier_id
JOIN emission_factors f ON f.transport_mode = c.transport_mode AND f.fuel_type = c.fuel_type
JOIN carbon_emissions e ON e.leg_id = l.leg_id;

CREATE VIEW v_mode_emissions AS
SELECT transport_mode, COUNT(*) AS legs, ROUND(SUM(co2e_kg),2) AS co2e_kg,
       ROUND(SUM(co2e_kg) * 1000.0 / SUM(distance_km * payload_tonnes), 2) AS g_per_tkm
FROM v_leg_report GROUP BY transport_mode;
