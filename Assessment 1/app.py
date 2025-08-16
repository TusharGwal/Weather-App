
from flask import Flask, render_template, request, jsonify
import requests, os, re
from collections import defaultdict, Counter
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()
app = Flask(__name__)

OPENWEATHER_KEY = os.environ.get("OPENWEATHER_KEY", "3d023d286ceba6756311029b4504f73d")

OW_GEOCODE = "https://api.openweathermap.org/geo/1.0/direct"
OW_CURRENT = "https://api.openweathermap.org/data/2.5/weather"
OW_FORECAST = "https://api.openweathermap.org/data/2.5/forecast"

def parse_query_to_coords(q: str):
    q = q.strip()
    m = re.match(r'^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$', q)
    if m:
        lat = float(m.group(1)); lon = float(m.group(2))
        return lat, lon, f"{lat:.4f}, {lon:.4f}"
    data = requests.get(OW_GEOCODE, params={"q": q, "limit": 1, "appid": OPENWEATHER_KEY}).json()
    top = data[0]
    name_bits = [top.get("name"), top.get("state"), top.get("country")]
    return float(top["lat"]), float(top["lon"]), ", ".join([b for b in name_bits if b])

def get_current(lat: float, lon: float, units: str):
    return requests.get(OW_CURRENT, params={"lat": lat, "lon": lon, "units": units, "appid": OPENWEATHER_KEY}).json()

def get_forecast(lat: float, lon: float, units: str):
    data = requests.get(OW_FORECAST, params={"lat": lat, "lon": lon, "units": units, "appid": OPENWEATHER_KEY}).json()
    by_date = defaultdict(lambda: {"temps": [], "icons": [], "wind": [], "pop": []})
    for item in data["list"]:
        date = item["dt_txt"].split(" ")[0]
        by_date[date]["temps"].append(item["main"]["temp"])
        by_date[date]["wind"].append(item["wind"]["speed"])
        by_date[date]["icons"].append(item["weather"][0]["icon"])
        by_date[date]["pop"].append(item.get("pop", 0))
    days = sorted(by_date.keys())[:5]
    out = []
    for d in days:
        entry = by_date[d]
        icon = Counter(entry["icons"]).most_common(1)[0][0]
        out.append({
            "date": d,
            "temp_min": round(min(entry["temps"]), 1),
            "temp_max": round(max(entry["temps"]), 1),
            "wind_max": round(max(entry["wind"]), 1),
            "pop_max": int(round(max(entry["pop"]) * 100)),
            "icon_url": f"https://openweathermap.org/img/wn/{icon}@2x.png"
        })
    return out, data["city"]

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/weather")
def api_weather():
    q = request.args.get("q", "").strip()
    lat = request.args.get("lat", type=float)
    lon = request.args.get("lon", type=float)
    units = request.args.get("units", "metric")  # metric | imperial | standard

    if lat is None or lon is None:
        lat, lon, label = parse_query_to_coords(q)
    else:
        label = f"{lat:.4f}, {lon:.4f}"

    current = get_current(lat, lon, units)
    forecast, city_meta = get_forecast(lat, lon, units)

    w = current["weather"][0]
    main = current["main"]
    wind = current.get("wind", {})
    icon = w.get("icon")

    payload = {
        "location_label": label or ", ".join([x for x in [city_meta.get("name"), city_meta.get("country")] if x]),
        "coord": current.get("coord", {}),
        "current": {
            "time": datetime.fromtimestamp(current["dt"]).isoformat(),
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
        "units": {"temp": "°C" if units=="metric" else ("°F" if units=="imperial" else "K"),
                  "wind": "m/s" if units!="imperial" else "mph"},
    }
    return jsonify(payload)

if __name__ == "__main__":
    app.run(debug=True)
