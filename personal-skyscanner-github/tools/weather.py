import requests
from datetime import datetime, timedelta

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
HISTORICAL_URL = "https://archive-api.open-meteo.com/v1/archive"


def get_coordinates(city_name: str) -> tuple[float, float, str] | None:
    for attempt in range(3):
        try:
            resp = requests.get(GEOCODE_URL, params={"name": city_name, "count": 1}, timeout=20)
            resp.raise_for_status()
            results = resp.json().get("results")
            if not results:
                return None
            r = results[0]
            if "latitude" not in r or "longitude" not in r:
                return None
            return r["latitude"], r["longitude"], r.get("country", "")
        except requests.exceptions.Timeout:
            if attempt == 2:
                return None
    return None


def get_weather(city_name: str, start_date: str, end_date: str = None) -> dict:
    coords = get_coordinates(city_name)
    if coords is None:
        return {"error": f"Could not geocode {city_name}", "city": city_name}

    lat, lon, country = coords
    end_date = end_date or start_date
    today = datetime.utcnow().date()
    start = datetime.strptime(start_date, "%Y-%m-%d").date()
    forecast_limit = today + timedelta(days=16)

    try:
        if start <= forecast_limit:
            # Use forecast API
            resp = requests.get(FORECAST_URL, params={
                "latitude": lat,
                "longitude": lon,
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,weathercode",
                "temperature_unit": "fahrenheit",
                "start_date": start_date,
                "end_date": min(end_date, str(forecast_limit)),
                "timezone": "auto",
            }, timeout=20)
        else:
            # Use historical archive with same month from prior year as climate proxy
            prior_year_start = start.replace(year=start.year - 1)
            prior_year_end = datetime.strptime(end_date, "%Y-%m-%d").date().replace(year=start.year - 1)
            resp = requests.get(HISTORICAL_URL, params={
                "latitude": lat,
                "longitude": lon,
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
                "temperature_unit": "fahrenheit",
                "start_date": str(prior_year_start),
                "end_date": str(prior_year_end),
                "timezone": "auto",
            }, timeout=20)

        resp.raise_for_status()
        daily = resp.json().get("daily", {})

        temps_max = daily.get("temperature_2m_max", [])
        temps_min = daily.get("temperature_2m_min", [])

        if not temps_max:
            return {"error": "No temperature data", "city": city_name}

        valid = [t for t in temps_max if t is not None]
        avg_high = round(sum(valid) / len(valid), 1) if valid else None

        valid_min = [t for t in temps_min if t is not None]
        avg_low = round(sum(valid_min) / len(valid_min), 1) if valid_min else None

        precipitation = daily.get("precipitation_sum", [])
        total_precip = round(sum(p for p in precipitation if p is not None), 1)

        return {
            "city": city_name,
            "country": country,
            "avg_high_f": avg_high,
            "avg_low_f": avg_low,
            "total_precip_mm": total_precip,
            "data_source": "forecast" if start <= forecast_limit else "historical_avg",
        }

    except Exception as e:
        return {"error": str(e), "city": city_name}
