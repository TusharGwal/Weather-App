
from flask import Flask, render_template, request, redirect, url_for, jsonify, Response, flash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func
import os, re, requests, io, csv, json
from datetime import datetime
from collections import defaultdict, Counter
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///weather.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

OPENWEATHER_KEY = os.environ.get("OPENWEATHER_KEY", "3d023d286ceba6756311029b4504f73d")
YOUTUBE_API_KEY = os.environ.get("YOUTUBE_API_KEY", "AIzaSyApA19mByyxSj_ozAwyXOIi9nDJWb50l3M")
SITE_OWNER = os.environ.get("SITE_OWNER", "Tushar Gwal")

OW_GEOCODE = "https://api.openweathermap.org/geo/1.0/direct"
OW_CURRENT = "https://api.openweathermap.org/data/2.5/weather"
OW_FORECAST = "https://api.openweathermap.org/data/2.5/forecast"

class Record(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    query_text = db.Column(db.String(255), nullable=False)
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    location_label = db.Column(db.String(255), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    units = db.Column(db.String(16), default="metric")
    weather_json = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

def validate_dates(start_str, end_str):
    try:
        s = datetime.strptime(start_str, "%Y-%m-%d").date()
        e = datetime.strptime(end_str, "%Y-%m-%d").date()
    except ValueError:
        return None, None, "Use YYYY-MM-DD for dates."
    if e < s:
        return None, None, "End date must be after or same as start date."
    if (e - s).days > 7:
        return None, None, "Date range too long (max 7 days)."
    return s, e, None

def parse_location(q):
    q = (q or '').strip()
    m = re.match(r'^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$', q)
    if m:
        lat = float(m.group(1)); lon = float(m.group(2))
        return lat, lon, f"{lat:.4f}, {lon:.4f}"
    r = requests.get(OW_GEOCODE, params={'q': q, 'limit': 1, 'appid': OPENWEATHER_KEY}, timeout=12)
    r.raise_for_status()
    data = r.json()
    if not data:
        raise ValueError("Location not found")
    top = data[0]
    name_bits = [top.get('name'), top.get('state'), top.get('country')]
    lat, lon = float(top['lat']), float(top['lon'])
    label = ', '.join([b for b in name_bits if b])
    return lat, lon, label

def fetch_current(lat, lon, units='metric'):
    r = requests.get(OW_CURRENT, params={'lat': lat, 'lon': lon, 'units': units, 'appid': OPENWEATHER_KEY}, timeout=12)
    r.raise_for_status()
    return r.json()

def fetch_forecast(lat, lon, units='metric'):
    r = requests.get(OW_FORECAST, params={'lat': lat, 'lon': lon, 'units': units, 'appid': OPENWEATHER_KEY}, timeout=12)
    r.raise_for_status()
    data = r.json()
    by_date = defaultdict(lambda: {'temps': [], 'icons': [], 'wind': [], 'pop': []})
    for item in data.get('list', []):
        d = (item.get('dt_txt') or '').split(' ')[0] or datetime.utcfromtimestamp(
            item['dt'] + data.get('city', {}).get('timezone', 0)
        ).strftime('%Y-%m-%d')
        by_date[d]['temps'].append(item['main']['temp'])
        by_date[d]['icons'].append(item['weather'][0]['icon'])
        by_date[d]['wind'].append(item['wind']['speed'])
        by_date[d]['pop'].append(item.get('pop', 0.0))
    out = []
    for d in sorted(by_date.keys())[:5]:
        entry = by_date[d]
        icon = Counter(entry['icons']).most_common(1)[0][0]
        out.append({
            'date': d,
            'temp_min': round(min(entry['temps']), 1),
            'temp_max': round(max(entry['temps']), 1),
            'wind_max': round(max(entry['wind']), 1),
            'pop_max': int(round(max(entry['pop']) * 100)),
            'icon_url': f'https://openweathermap.org/img/wn/{icon}@2x.png'
        })
    return out, data.get('city', {})

def slice_by_daterange(days_list, start_d, end_d):
    def to_date(s): return datetime.strptime(s, "%Y-%m-%d").date()
    return [d for d in days_list if start_d <= to_date(d['date']) <= end_d]

def units_label(units):
    return {
        'metric':   {'temp': '°C', 'wind': 'm/s'},
        'imperial': {'temp': '°F', 'wind': 'mph'},
        'standard': {'temp': 'K',  'wind': 'm/s'}
    }.get(units, {'temp': '°C', 'wind': 'm/s'})

def fetch_youtube_videos(query, max_results=3):
    if not YOUTUBE_API_KEY:
        return []
    try:
        url = "https://www.googleapis.com/youtube/v3/search"
        params = {
            "part": "snippet",
            "q": f"{query} travel guide",
            "maxResults": max_results,
            "type": "video",
            "safeSearch": "moderate",
            "key": YOUTUBE_API_KEY,
        }
        r = requests.get(url, params=params, timeout=12)
        r.raise_for_status()
        items = r.json().get("items", [])
        vids = []
        for i in items:
            vid = i.get("id", {}).get("videoId")
            if not vid: 
                continue
            vids.append({
                "title": i["snippet"]["title"],
                "url": f"https://www.youtube.com/watch?v={vid}",
                "videoId": vid,
                "embed_url": f"https://www.youtube.com/embed/{vid}"
            })
        return vids
    except Exception:
        return []

def mock_safety_index(location_label):
    low = ["central", "downtown"]
    hi = ["suburb", "village", "park"]
    label = (location_label or "").lower()
    base = 70
    if any(w in label for w in low): base -= 8
    if any(w in label for w in hi):  base += 6
    score = max(30, min(90, base))
    advice = "Generally safe; stay alert in crowded areas."
    if score < 50: advice = "Exercise caution; avoid late-night isolated areas."
    if score > 80: advice = "Very safe overall; standard precautions suffice."
    return {"score": score, "advice": advice}

def best_time_to_visit(days):
    if not days:
        return "No forecast available; check again later."
    avg_temp = sum([(d['temp_min'] + d['temp_max']) / 2 for d in days]) / len(days)
    max_pop = max(d['pop_max'] for d in days)
    if avg_temp < 10:
        return "Chilly right now — consider warmer months."
    if 10 <= avg_temp <= 28 and max_pop < 60:
        return "Great time to visit! Comfortable weather and low rain odds."
    if avg_temp > 32:
        return "Quite hot — plan indoor activities or visit another season."
    if max_pop >= 70:
        return "High chance of rain — pack waterproofs or pick drier dates."
    return "Decent conditions; plan for changing weather."

@app.template_filter('datetimeformat')
def datetimeformat(ts):
    try:
        if isinstance(ts, (int, float)):
            return datetime.fromtimestamp(ts).isoformat()
        return str(ts)
    except Exception:
        return str(ts)

@app.context_processor
def inject_globals():
    return {'site_owner': SITE_OWNER}

@app.route("/")
def index():
    total = db.session.scalar(db.select(func.count()).select_from(Record))
    return render_template("index.html", total=total)

@app.route("/api/weather")
def api_weather():
    q = (request.args.get("q") or "").strip()
    units = request.args.get("units", "metric")
    lat = request.args.get("lat", type=float)
    lon = request.args.get("lon", type=float)
    try:
        if lat is None or lon is None:
            if not q:
                return jsonify({"error": "Provide ?q= or ?lat=&lon="}), 400
            lat, lon, label = parse_location(q)
        else:
            label = f"{lat:.4f}, {lon:.4f}"
        current_raw = fetch_current(lat, lon, units)
        forecast, city_meta = fetch_forecast(lat, lon, units)
        w = (current_raw.get("weather") or [{}])[0]
        main = current_raw.get("main", {})
        wind = current_raw.get("wind", {})
        icon = w.get("icon")
        payload = {
            "location_label": label or ", ".join([x for x in [city_meta.get("name"), city_meta.get("country")] if x]),
            "coord": {"lat": lat, "lon": lon},
            "current": {
                "time": datetime.fromtimestamp(current_raw["dt"]).isoformat() if "dt" in current_raw else None,
                "summary": w.get("main"),
                "description": w.get("description"),
                "icon_url": f"https://openweathermap.org/img/wn/{icon}@2x.png" if icon else None,
                "temperature": main.get("temp"),
                "feels_like": main.get("feels_like"),
                "humidity": main.get("humidity"),
                "pressure": main.get("pressure"),
                "wind_speed": wind.get("speed"),
            },
            "daily": forecast,
            "units": units_label(units),
            "youtube": fetch_youtube_videos(label, max_results=3),
            "safety": mock_safety_index(label),
            "visit_tip": best_time_to_visit(forecast),
        }
        return jsonify(payload)
    except Exception as ex:
        return jsonify({"error": str(ex)}), 400

@app.route("/records")
def records_list():
    rows = Record.query.order_by(Record.created_at.desc()).all()
    return render_template("records_list.html", rows=rows)

@app.route("/records/new", methods=["GET", "POST"])
def records_new():
    if request.method == "POST":
        q = request.form.get("query", "")
        s_str = request.form.get("start_date", "")
        e_str = request.form.get("end_date", "")
        units = request.form.get("units", "metric")
        s, e, err = validate_dates(s_str, e_str)
        if err:
            flash(err, "error"); return redirect(url_for("records_new"))
        try:
            lat, lon, label = parse_location(q)
        except Exception as ex:
            flash(f"Location error: {ex}", "error"); return redirect(url_for("records_new"))
        current = fetch_current(lat, lon, units)
        days, city_meta = fetch_forecast(lat, lon, units)
        days_in_range = slice_by_daterange(days, s, e)
        videos = fetch_youtube_videos(label, max_results=3)
        safety = mock_safety_index(label)
        visit_tip = best_time_to_visit(days_in_range or days)
        payload = {"query": q, "units": units, "current": current, "daily": days_in_range,
                   "city": city_meta, "youtube": videos, "safety": safety, "visit_tip": visit_tip}
        rec = Record(query_text=q, latitude=lat, longitude=lon, location_label=label,
                     start_date=s, end_date=e, units=units, weather_json=json.dumps(payload))
        db.session.add(rec); db.session.commit()
        return redirect(url_for("records_view", record_id=rec.id))
    return render_template("records_new.html")

@app.route("/records/<int:record_id>")
def records_view(record_id):
    rec = Record.query.get_or_404(record_id)
    data = json.loads(rec.weather_json)
    return render_template("records_view.html", rec=rec, data=data, units=units_label(rec.units),
                           videos=data.get("youtube") or [], safety=data.get("safety") or {},
                           visit_tip=data.get("visit_tip") or "")

@app.route("/records/<int:record_id>/edit", methods=["GET", "POST"])
def records_edit(record_id):
    rec = Record.query.get_or_404(record_id)
    if request.method == "POST":
        q = request.form.get("query", rec.query_text)
        s_str = request.form.get("start_date", rec.start_date.isoformat())
        e_str = request.form.get("end_date", rec.end_date.isoformat())
        units = request.form.get("units", rec.units)
        s, e, err = validate_dates(s_str, e_str)
        if err:
            flash(err, "error"); return redirect(url_for("records_edit", record_id=rec.id))
        lat, lon, label = parse_location(q)
        current = fetch_current(lat, lon, units)
        days, city_meta = fetch_forecast(lat, lon, units)
        days_in_range = slice_by_daterange(days, s, e)
        videos = fetch_youtube_videos(label, max_results=3)
        safety = mock_safety_index(label)
        visit_tip = best_time_to_visit(days_in_range or days)
        payload = {"query": q, "units": units, "current": current, "daily": days_in_range, "city": city_meta,
                   "youtube": videos, "safety": safety, "visit_tip": visit_tip}
        rec.query_text = q; rec.latitude = lat; rec.longitude = lon; rec.location_label = label
        rec.start_date = s; rec.end_date = e; rec.units = units; rec.weather_json = json.dumps(payload)
        db.session.commit()
        return redirect(url_for("records_view", record_id=rec.id))
    return render_template("records_edit.html", rec=rec)

@app.route("/records/<int:record_id>/delete", methods=["POST"])
def records_delete(record_id):
    rec = Record.query.get_or_404(record_id)
    db.session.delete(rec); db.session.commit()
    return redirect(url_for("records_list"))

@app.route("/export/csv")
def export_csv():
    rows = Record.query.order_by(Record.id.asc()).all()
    buf = io.StringIO()
    import csv as _csv
    w = _csv.writer(buf)
    w.writerow(['id','query_text','latitude','longitude','location_label','start_date','end_date','units','created_at','updated_at'])
    for r in rows:
        w.writerow([r.id, r.query_text, r.latitude, r.longitude, r.location_label, r.start_date, r.end_date, r.units, r.created_at, r.updated_at])
    return Response(buf.getvalue(), mimetype='text/csv',
                    headers={'Content-Disposition': 'attachment; filename=records.csv'})

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(host="0.0.0.0", port=5000, debug=True)
