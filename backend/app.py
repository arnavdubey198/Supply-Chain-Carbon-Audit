"""Carbon Audit backend: Python standard library only (no pip install needed).
Run:  python backend/app.py   ->  http://localhost:8000
"""
import json, os, re, sqlite3, sys, threading, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "database", "carbon_audit.db")
SCHEMA = os.path.join(ROOT, "database", "schema.sql")
WEB = os.path.join(ROOT, "frontend")
PORT = int(os.environ.get("PORT", 8000))


def connect(readonly=False):
    if readonly:
        con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        con.execute("PRAGMA query_only = ON")
    else:
        con = sqlite3.connect(DB_PATH)
        con.execute("PRAGMA foreign_keys = ON")
    con.row_factory = sqlite3.Row
    return con


def rows(con, sql, args=()):
    return [dict(r) for r in con.execute(sql, args).fetchall()]


def init_db(reset=False):
    if reset and os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    if os.path.exists(DB_PATH):
        return
    con = connect()
    con.executescript(open(SCHEMA, encoding="utf-8").read())
    con.executescript("PRAGMA foreign_keys = ON;")
    # GLEC-style default factors (g CO2e / tonne-km)
    con.executemany("INSERT INTO emission_factors VALUES (?,?,?)", [
        ("Road", "Diesel", 62.0), ("Road", "Electric", 25.0),
        ("Rail", "Diesel", 22.0), ("Rail", "Electric", 8.0),
        ("Sea", "Heavy Fuel Oil", 16.0), ("Sea", "LNG", 12.0),
        ("Air", "Jet Fuel", 602.0)])
    con.executemany("INSERT INTO customers (customer_name) VALUES (?)",
                    [("Northwind Retail",), ("Apex Electronics",), ("GreenLeaf Foods",)])
    con.executemany("INSERT INTO carriers (carrier_name, transport_mode, fuel_type) VALUES (?,?,?)", [
        ("HeavyHaul Trucking", "Road", "Diesel"), ("VoltFreight Vans", "Road", "Electric"),
        ("EuroRail Cargo", "Rail", "Electric"), ("OceanLink Lines", "Sea", "Heavy Fuel Oil"),
        ("BlueWave LNG Shipping", "Sea", "LNG"), ("SkyCargo Express", "Air", "Jet Fuel")])
    con.executemany("INSERT INTO shipments (customer_id, origin, destination, total_weight_tonnes) VALUES (?,?,?,?)", [
        (1, "Shanghai", "Rotterdam", 20), (2, "Shenzhen", "Hamburg", 12), (3, "Mumbai", "Antwerp", 18)])
    con.executemany("INSERT INTO transit_legs (shipment_id, carrier_id, distance_km, payload_tonnes) VALUES (?,?,?,?)", [
        (1, 1, 120, 20), (1, 4, 19500, 20), (1, 3, 600, 20), (1, 2, 40, 20),
        (2, 6, 8800, 12), (2, 1, 90, 12),
        (3, 4, 12000, 18), (3, 3, 450, 18), (3, 1, 60, 18)])
    con.executemany("INSERT INTO route_options VALUES (?,?,?,?,?,?,?)", [
        ("R-101", "Shanghai", "Rotterdam", "Direct Air Cargo", 14500, 18, 12450),
        ("R-102", "Shanghai", "Rotterdam", "Deep Sea Ocean", 3200, 620, 850),
        ("R-103", "Shanghai", "Rotterdam", "Intermodal (Sea + Electric Rail)", 4800, 310, 1120),
        ("R-201", "Mumbai", "Antwerp", "Direct Air Cargo", 11800, 20, 9800),
        ("R-202", "Mumbai", "Antwerp", "Deep Sea Ocean", 2700, 480, 700),
        ("R-203", "Mumbai", "Antwerp", "Intermodal (Sea + Electric Rail)", 3900, 260, 900),
        ("R-301", "Shenzhen", "Hamburg", "Direct Air Cargo", 13200, 22, 11000),
        ("R-302", "Shenzhen", "Hamburg", "Intermodal (Sea + Electric Rail)", 4300, 330, 1000),
        ("R-303", "Shenzhen", "Hamburg", "Trans-Eurasian Rail", 6900, 400, 780)])
    con.commit()
    con.close()


MATRIX_SQL = """
WITH r AS (SELECT * FROM route_options WHERE origin = :o AND destination = :d)
SELECT route_id, origin, destination, primary_mode, cost_usd, lead_time_hrs, co2e_kg,
  ROUND(10.0 * (
    :w1 * COALESCE((cost_usd - MIN(cost_usd) OVER ()) * 1.0 / NULLIF(MAX(cost_usd) OVER () - MIN(cost_usd) OVER (), 0), 0) +
    :w2 * COALESCE((lead_time_hrs - MIN(lead_time_hrs) OVER ()) * 1.0 / NULLIF(MAX(lead_time_hrs) OVER () - MIN(lead_time_hrs) OVER (), 0), 0) +
    :w3 * COALESCE((co2e_kg - MIN(co2e_kg) OVER ()) * 1.0 / NULLIF(MAX(co2e_kg) OVER () - MIN(co2e_kg) OVER (), 0), 0)
  ), 2) AS score
FROM r ORDER BY score ASC
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_json(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        u = urlparse(self.path)
        if u.path.startswith("/api/"):
            return self.api("GET", u.path, parse_qs(u.query))
        name = "index.html" if u.path == "/" else u.path.lstrip("/")
        f = os.path.normpath(os.path.join(WEB, name))
        if not f.startswith(WEB) or not os.path.isfile(f):
            return self.send_json({"error": "Not found"}, 404)
        data = open(f, "rb").read()
        ctype = {"html": "text/html", "css": "text/css", "js": "text/javascript"}.get(f.rsplit(".", 1)[-1], "text/plain")
        self.send_response(200)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        self.api("POST", urlparse(self.path).path, {})

    def do_DELETE(self):
        self.api("DELETE", urlparse(self.path).path, {})

    def api(self, method, path, q):
        if path == "/api/reset" and method == "POST":
            init_db(reset=True)
            return self.send_json({"ok": True})
        try:
            con = connect()
            try:
                out = self.route(con, method, path, q)
                con.commit()
            finally:
                con.close()
            self.send_json(out)
        except sqlite3.IntegrityError as e:
            self.send_json({"error": f"Constraint violated: {e}"}, 400)
        except (sqlite3.Error, ValueError, KeyError, TypeError) as e:
            self.send_json({"error": str(e)}, 400)

    def route(self, con, method, path, q):
        g = lambda k, d="": q.get(k, [d])[0]
        if method == "GET":
            if path == "/api/lookups":
                return {"customers": rows(con, "SELECT * FROM customers"),
                        "carriers": rows(con, "SELECT * FROM carriers"),
                        "factors": rows(con, "SELECT * FROM emission_factors"),
                        "lanes": rows(con, "SELECT DISTINCT origin, destination FROM route_options")}
            if path == "/api/dashboard":
                return {"totals": rows(con, "SELECT COALESCE(SUM(co2e_kg),0) AS co2e, COUNT(*) AS legs FROM carbon_emissions")[0],
                        "shipments": con.execute("SELECT COUNT(*) FROM shipments").fetchone()[0],
                        "modes": rows(con, "SELECT * FROM v_mode_emissions ORDER BY co2e_kg DESC"),
                        "customers": rows(con, "SELECT c.customer_name, m.total_co2e_kg, m.leg_count, m.refreshed_at FROM mv_customer_scope3 m JOIN customers c USING (customer_id) ORDER BY m.total_co2e_kg DESC"),
                        "audit": rows(con, "SELECT * FROM audit_log ORDER BY audit_id DESC LIMIT 8")}
            if path == "/api/shipments":
                ships = rows(con, """SELECT s.*, cu.customer_name, COALESCE(SUM(e.co2e_kg),0) AS co2e_kg
                    FROM shipments s JOIN customers cu USING (customer_id)
                    LEFT JOIN transit_legs l ON l.shipment_id = s.shipment_id
                    LEFT JOIN carbon_emissions e ON e.leg_id = l.leg_id
                    GROUP BY s.shipment_id ORDER BY s.shipment_id DESC""")
                for s in ships:
                    s["legs"] = rows(con, "SELECT leg_id, carrier_name, transport_mode, fuel_type, distance_km, payload_tonnes, co2e_kg FROM v_leg_report WHERE shipment_id = ? ORDER BY leg_id", (s["shipment_id"],))
                return ships
            if path == "/api/staging":
                return rows(con, "SELECT * FROM staging_telemetry ORDER BY stage_id DESC LIMIT 15")
            if path == "/api/matrix":
                w = [float(g("w1", 1)), float(g("w2", 1)), float(g("w3", 1))]
                t = sum(w) or 1
                return rows(con, MATRIX_SQL, {"o": g("origin"), "d": g("destination"),
                                              "w1": w[0] / t, "w2": w[1] / t, "w3": w[2] / t})
            if path == "/api/explain":
                base = "SELECT * FROM route_options {} WHERE origin='Shanghai' AND destination='Rotterdam' AND primary_mode LIKE 'Intermodal%'"
                plan = lambda s: [r[3] for r in con.execute("EXPLAIN QUERY PLAN " + s)]
                return {"with_index": plan(base.format("")), "without_index": plan(base.format("NOT INDEXED")),
                        "schema": rows(con, "SELECT type, name, tbl_name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' AND type IN ('table','index','trigger','view') ORDER BY type, name")}
            if path == "/api/sql":
                sql = g("q").strip().rstrip(";")
                if not re.match(r"(?is)^(select|with|pragma table_info)\b", sql):
                    raise ValueError("Console accepts SELECT queries only")
                ro = connect(readonly=True)
                try:
                    cur = ro.execute(sql)
                    cols = [d[0] for d in cur.description or []]
                    return {"columns": cols, "rows": [list(r) for r in cur.fetchmany(200)]}
                finally:
                    ro.close()
        if method == "POST":
            d = self.body()
            if path == "/api/shipments":
                cur = con.execute("INSERT INTO shipments (customer_id, origin, destination, total_weight_tonnes) VALUES (?,?,?,?)",
                                  (int(d["customer_id"]), d["origin"].strip(), d["destination"].strip(), float(d["total_weight_tonnes"])))
                return {"shipment_id": cur.lastrowid}
            if path == "/api/legs":
                cur = con.execute("INSERT INTO transit_legs (shipment_id, carrier_id, distance_km, payload_tonnes) VALUES (?,?,?,?)",
                                  (int(d["shipment_id"]), int(d["carrier_id"]), float(d["distance_km"]), float(d["payload_tonnes"])))
                return {"leg_id": cur.lastrowid}
            if path == "/api/ingest":
                def num(x):
                    return None if x in (None, "") else float(x)
                cur = con.execute("INSERT INTO staging_telemetry (shipment_id, carrier_id, distance, distance_unit, payload, payload_unit) VALUES (?,?,?,?,?,?)",
                                  (d.get("shipment_id"), d.get("carrier_id"), num(d.get("distance")), d.get("distance_unit"), num(d.get("payload")), d.get("payload_unit")))
                return rows(con, "SELECT * FROM staging_telemetry WHERE stage_id = ?", (cur.lastrowid,))[0]
        if method == "DELETE":
            m = re.match(r"/api/(shipments|legs)/(\d+)$", path)
            if m:
                table, key = ("shipments", "shipment_id") if m.group(1) == "shipments" else ("transit_legs", "leg_id")
                con.execute(f"DELETE FROM {table} WHERE {key} = ?", (int(m.group(2)),))
                # refresh summary table (REFRESH MATERIALIZED VIEW equivalent)
                con.execute("DELETE FROM mv_customer_scope3")
                con.execute("""INSERT INTO mv_customer_scope3
                    SELECT s.customer_id, SUM(e.co2e_kg), COUNT(*), datetime('now')
                    FROM carbon_emissions e JOIN transit_legs l USING (leg_id)
                    JOIN shipments s USING (shipment_id) GROUP BY s.customer_id""")
                con.execute("INSERT INTO audit_log (event, detail) VALUES ('DELETE_CASCADE', ?)", (f"{table} #{m.group(2)} removed with dependent rows",))
                return {"deleted": True}
        raise ValueError("Unknown endpoint")


if __name__ == "__main__":
    init_db(reset="--reset" in sys.argv)
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://localhost:{PORT}"
    print(f"Carbon Audit running at {url}  (Ctrl+C to stop)")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
