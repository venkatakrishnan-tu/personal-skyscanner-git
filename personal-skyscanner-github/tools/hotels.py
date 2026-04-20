import re
import time
from urllib.parse import quote

from playwright.sync_api import sync_playwright


def _build_url(city_name: str, check_in: str, check_out: str,
               adults: int, hotel_stars: int = None) -> str:
    star_prefix = f"{hotel_stars} star " if hotel_stars else ""
    query = f"{star_prefix}hotels in {city_name}"
    star_param = f"&class={hotel_stars}" if hotel_stars else ""
    return (
        f"https://www.google.com/travel/hotels?q={quote(query)}"
        f"&dates={check_in},{check_out}&adults={adults}&curr=USD{star_param}"
    )


def _extract_prices(text: str) -> list[int]:
    raw = re.findall(r'\$([0-9,]+)', text)
    prices = []
    for p in raw:
        val = int(p.replace(",", ""))
        if 30 < val < 5000:
            prices.append(val)
    return prices


def search_hotels(city_name: str, city_iata: str, check_in: str,
                  check_out: str, adults: int = 1,
                  children_ages: list[int] = None, infants: int = 0,
                  hotel_stars: int = None) -> dict:
    children_ages = children_ages or []
    total_guests = adults + len(children_ages) + infants
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page()

            url = _build_url(city_name, check_in, check_out, total_guests, hotel_stars)
            page.goto(url, timeout=30_000, wait_until="domcontentloaded")
            time.sleep(4)

            text = page.inner_text("body")
            prices = _extract_prices(text)
            browser.close()

            if not prices:
                return {"error": "No hotel prices found on Google Hotels", "city": city_name}

            return {
                "city": city_name,
                "city_iata": city_iata,
                "total_price_usd": min(prices),
                "hotel_stars": hotel_stars,
                "check_in": check_in,
                "check_out": check_out,
                "source": "Google Hotels",
            }
    except Exception as e:
        return {"error": str(e), "city": city_name}
