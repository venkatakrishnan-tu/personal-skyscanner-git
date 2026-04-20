import re
import time
from urllib.parse import quote

from playwright.sync_api import sync_playwright


def _build_url(origin_iata: str, dest_iata: str, departure_date: str,
               return_date: str | None, adults: int,
               children_ages: list[int] = None, infants: int = 0,
               max_stops: int = None, max_layover_hrs: int = None) -> str:
    children_ages = children_ages or []
    parts = [f"{adults} adult" if adults == 1 else f"{adults} adults"]
    if children_ages:
        ages_str = ", ".join(str(a) for a in children_ages)
        n = len(children_ages)
        parts.append(f"{n} child ages {ages_str}" if n == 1 else f"{n} children ages {ages_str}")
    if infants:
        parts.append(f"{infants} infant" if infants == 1 else f"{infants} infants")
    pax = ", ".join(parts)
    query = f"round trip flights {origin_iata} to {dest_iata} {departure_date} {pax}"
    if return_date:
        query += f" returning {return_date}"
    if max_stops is not None:
        query += f" max {max_stops} stop" if max_stops == 1 else f" max {max_stops} stops"
    if max_layover_hrs is not None:
        query += f" max {max_layover_hrs} hour layover"
    # &stops= parameter: 0=nonstop, 1=1 stop, 2=2 stops (Google Flights URL filter)
    stops_param = f"&stops={max_stops}" if max_stops is not None else ""
    return f"https://www.google.com/travel/flights?q={quote(query)}&curr=USD{stops_param}"


def _extract_prices(text: str) -> list[int]:
    raw = re.findall(r'\$([0-9,]+)', text)
    prices = []
    for p in raw:
        val = int(p.replace(",", ""))
        if 50 < val < 15000:
            prices.append(val)
    return prices


def search_flights(origin_iata: str, destination_iata: str, departure_date: str,
                   return_date: str = None, adults: int = 1,
                   children_ages: list[int] = None, infants: int = 0,
                   max_stops: int = None, max_layover_hrs: int = None) -> dict:
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page()

            url = _build_url(origin_iata, destination_iata, departure_date, return_date,
                             adults, children_ages, infants, max_stops, max_layover_hrs)
            page.goto(url, timeout=30_000, wait_until="domcontentloaded")
            time.sleep(4)

            text = page.inner_text("body")
            prices = _extract_prices(text)
            browser.close()

            if not prices:
                return {"error": "No prices found on Google Flights", "destination": destination_iata}

            return {
                "destination": destination_iata,
                "price_usd": min(prices),
                "currency": "USD",
                "source": "Google Flights",
            }
    except Exception as e:
        return {"error": str(e), "destination": destination_iata}
