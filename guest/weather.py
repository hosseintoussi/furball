"""The weather where the user lives, for the view outside and for Claude.

Only once they have named their city. The service, Open-Meteo, needs no account and gets the city's
position rounded to about ten kilometres, never an address or anything else about the user.
"""
import datetime as dt
import json
import pathlib
import time
import urllib.parse
import urllib.request

import assistant as life

SEEN = life.DATA / "weather.json"
PICTURES = pathlib.Path(__file__).parent / "sky"
KINDS = ("clear", "cloudy", "fog", "rain", "snow")
OLD = 3 * 3600  # after this what was seen is no longer the weather now


def ask(address, **what):
    url = f"https://{address}?{urllib.parse.urlencode(what)}"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "furball"}), timeout=15) as r:
        return json.loads(r.read(2_000_000))


def find(city, language="en"):
    """The place of that name, the best known first: "Lisbon", or "Lisbon, US" when there are several."""
    name, _, land = (p.strip() for p in city.partition(","))
    found = ask("geocoding-api.open-meteo.com/v1/search", name=name, count=10, language=language or "en", format="json").get("results") or []
    if land:
        found = [f for f in found if land.lower() in (f.get("country_code", "").lower(), f.get("country", "").lower(), f.get("admin1", "").lower())]
    if not found:
        return None
    f = found[0]
    return {"name": f["name"], "country": f.get("country", ""), "lat": round(f["latitude"], 1), "lon": round(f["longitude"], 1)}


def kind(code, clouds=0):
    """What the view outside shows for a code of the World Meteorological Organization."""
    if code in (45, 48):
        return "fog"
    if 71 <= code <= 77 or code in (85, 86):
        return "snow"
    if code >= 51:
        return "rain"
    return "cloudy" if code == 3 or clouds > 65 else "clear"


def fetch():
    """Ask for the weather at the user's place and keep it. Returns it, or None without a place or without a connection."""
    look = life.load().get("look") or {}
    place = look.get("place")
    if not place:
        SEEN.unlink(missing_ok=True)
        return None
    try:
        got = ask("api.open-meteo.com/v1/forecast", latitude=place["lat"], longitude=place["lon"], timezone="auto", forecast_days=7,
                  temperature_unit="fahrenheit" if (look.get("region") or "").endswith("-US") else "celsius",
                  current="temperature_2m,weather_code,cloud_cover", hourly="weather_code,temperature_2m,precipitation_probability",
                  daily="weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset")
        now, hours, days = got["current"], got["hourly"], got["daily"]
        seen = {"at": time.time(), "place": place["name"], "kind": kind(now["weather_code"], now["cloud_cover"]), "temp": round(now["temperature_2m"]),
                "hours": [[t, kind(c), round(d), p] for t, c, d, p in zip(hours["time"], hours["weather_code"], hours["temperature_2m"], hours["precipitation_probability"])
                          if t >= now["time"][:13]][:36],
                "days": [dict(zip(("day", "kind", "high", "low", "chance", "sunrise", "sunset"), (d, kind(c), round(a), round(b), p, up[11:], down[11:]))) for d, c, a, b, p, up, down in zip(
                    days["time"], days["weather_code"], days["temperature_2m_max"], days["temperature_2m_min"], days["precipitation_probability_max"], days["sunrise"], days["sunset"])]}
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None
    life.save(SEEN, seen)
    return seen


def seen():
    """The weather as last seen, unless that is too long ago or of another place."""
    s, place = life.load(SEEN, None), (life.load().get("look") or {}).get("place")
    return s if s and place and s.get("place") == place["name"] and time.time() - s["at"] < OLD else None


def next_change(s, now=None):
    """What to know before going out: when rain or snow begins within twelve hours, or ends. ("Rain from {t}", "15:00") or None."""
    now = now or dt.datetime.now()
    ahead = [(t[11:16], k) for t, k, _, chance in s["hours"] if f"{now:%Y-%m-%dT%H}" < t[:13] <= f"{now + dt.timedelta(hours=12):%Y-%m-%dT%H}" and (k not in ("rain", "snow") or chance is None or chance >= 40)]
    if s["kind"] in ("rain", "snow"):
        dry = next((t for t, k in ahead if k not in ("rain", "snow")), None)
        return ("Dry from {t}", dry) if dry else None
    wet = next(((t, k) for t, k in ahead if k in ("rain", "snow")), None)
    return (f"{wet[1].capitalize()} from {{t}}", wet[0]) if wet else None


def picture(light, now=None):
    """Which picture of the lake belongs to this moment."""
    now, s = now or dt.datetime.now(), seen()
    today = s["days"][0] if s else {}
    clock = f"{now:%H:%M}"

    def later(t, hours):
        h, m = map(int, t.split(":"))
        return f"{min(23, max(0, h + hours)):02d}:{m:02d}"
    if not light:
        time_ = "night"
    elif clock < later(today.get("sunrise") or "07:00", 2):
        time_ = "dawn"
    elif clock >= later(today.get("sunset") or "18:00", -2):
        time_ = "dusk"
    else:
        time_ = "day"
    if light and (now.hour < 6 or now.hour >= 21):  # they want it light at night
        time_ = "day"
    return PICTURES / f"{time_}-{s['kind'] if s else 'clear'}.jpg"
