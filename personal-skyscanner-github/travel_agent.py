import json
import boto3
import concurrent.futures
from datetime import datetime

from tools.flights import search_flights
from tools.hotels import search_hotels
from tools.weather import get_weather

DEFAULT_MODEL = "us.anthropic.claude-3-haiku-20240307-v1:0"
WEATHER_THRSHOLD_F = 60  # default minimum avg high


class TravelAgent:
    def __init__(self, model_id: str = DEFAULT_MODEL, region: str = "us-east-1"):
        self.bedrock = boto3.client("bedrock-runtime", region_name=region)
        self.model_id = model_id

    # ------------------------------------------------------------------
    # Phase 1: Ask Bedrock to suggest destinations
    # ------------------------------------------------------------------
    @staticmethod
    def _log_cache(usage: dict, label: str):
        read = usage.get("cacheReadInputTokens", 0)
        write = usage.get("cacheWriteInputTokens", 0)
        fresh = usage.get("inputTokens", 0)
        if read:
            print(f"  [cache] {label}: HIT  — {read} tokens from cache, {fresh} fresh")
        elif write:
            print(f"  [cache] {label}: MISS — {write} tokens written to cache, {fresh} fresh")

    def _suggest_destinations(self, origin_city: str, depart_date: str,
                               interests: str, num: int = 12) -> list[dict]:
        travel_month = datetime.strptime(depart_date, "%Y-%m-%d").strftime("%B")

        # Stable instructions → cached across runs within 5 minutes
        system_prompt = (
            "You are a travel expert. When asked to suggest destinations, reply with ONLY "
            "a JSON array — no markdown, no explanation, no code fences. "
            "Each element must have exactly these keys: city, country, iata, why. "
            "Example: "
            '[{"city":"Cancun","country":"Mexico","iata":"CUN","why":"beaches, snorkeling"},'
            '{"city":"Denver","country":"USA","iata":"DEN","why":"hiking, mountains"}]. '
            "Rules: include only destinations served by commercial airports; "
            "mix budget, mid-range, and exactly 1 adventurous pick; vary regions; "
            "never repeat the origin city."
        )

        # Variable part → always fresh
        user_prompt = (
            f"Suggest {num} destinations from {origin_city} in {travel_month}. "
            f"Interests: {interests}."
        )

        response = self.bedrock.converse(
            modelId=self.model_id,
            system=[{"text": system_prompt, "cacheControl": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": [{"text": user_prompt}]}],
            inferenceConfig={"maxTokens": 800, "temperature": 0.7},
        )
        self._log_cache(response.get("usage", {}), "suggest")

        text = response["output"]["message"]["content"][0]["text"].strip()
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        return json.loads(text.strip())

    # ------------------------------------------------------------------
    # Phase 2: Parallel fetch flights + weather for all destinations
    # ------------------------------------------------------------------
    def _fetch_destination(self, dest: dict, origin_iata: str,
                            depart_date: str, return_date: str,
                            adults: int, children_ages: list, infants: int,
                            max_stops: int = None, max_layover_hrs: int = None) -> dict:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            flight_future = ex.submit(
                search_flights, origin_iata, dest.get("iata", ""), depart_date, return_date,
                adults, children_ages, infants, max_stops, max_layover_hrs
            )
            weather_future = ex.submit(
                get_weather, dest.get("city", dest.get("iata", "")), depart_date, return_date
            )
            flight = flight_future.result()
            weather = weather_future.result()

        return {**dest, "flight": flight, "weather": weather}

    def _parallel_search(self, destinations: list[dict], origin_iata: str,
                          depart_date: str, return_date: str,
                          adults: int, children_ages: list, infants: int,
                          max_stops: int = None, max_layover_hrs: int = None) -> list[dict]:
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            futures = [
                ex.submit(self._fetch_destination, d, origin_iata, depart_date, return_date,
                          adults, children_ages, infants, max_stops, max_layover_hrs)
                for d in destinations
            ]
            return [f.result() for f in concurrent.futures.as_completed(futures)]

    # ------------------------------------------------------------------
    # Phase 3: Weather filter
    # ------------------------------------------------------------------
    def _filter_by_weather(self, results: list[dict], threshold_f: float | None,
                            snow_ok: bool) -> list[dict]:
        if snow_ok or threshold_f is None:
            return results

        passed = []
        for r in results:
            w = r.get("weather", {})
            avg_high = w.get("avg_high_f")
            if avg_high is None or "error" in w:
                passed.append(r)  # keep if we couldn't get weather
            elif avg_high >= threshold_f:
                passed.append(r)
        return passed

    # ------------------------------------------------------------------
    # Phase 4: Hotel search for weather-filtered destinations
    # ------------------------------------------------------------------
    def _fetch_hotels(self, results: list[dict], depart_date: str,
                       return_date: str, adults: int,
                       children_ages: list = None, infants: int = 0,
                       hotel_stars: int = None) -> list[dict]:
        def fetch(r):
            h = search_hotels(r.get("city", ""), r.get("iata", ""), depart_date, return_date,
                              adults, children_ages, infants, hotel_stars)
            return {**r, "hotel": h}

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            futures = [ex.submit(fetch, r) for r in results if "error" not in r.get("flight", {})]
            fetched = [f.result() for f in concurrent.futures.as_completed(futures)]

        # Keep destinations where at least flight was found (hotel may be missing)
        for r in results:
            if "error" in r.get("flight", {}):
                fetched.append({**r, "hotel": {"error": "skipped - no flight"}})

        return fetched

    # ------------------------------------------------------------------
    # Phase 5: Bedrock synthesizes and ranks
    # ------------------------------------------------------------------
    def _rank_and_summarize(self, results: list[dict], interests: str,
                             budget: float | None, snow_ok: bool) -> str:
        clean = []
        for r in results:
            flight = r.get("flight", {})
            hotel = r.get("hotel", {})
            weather = r.get("weather", {})
            if "error" in flight:
                continue
            flight_cost = flight.get("price_usd", 0)
            hotel_cost = hotel.get("total_price_usd", 0) if "error" not in hotel else 0
            total = flight_cost + hotel_cost
            clean.append({
                "destination": f"{r.get('city', r.get('iata', '?'))}, {r.get('country', '')}".strip(", "),
                "iata": r["iata"],
                "why": r.get("why", ""),
                "flight_usd": flight_cost,
                "hotel_usd": hotel_cost,
                "total_usd": round(total, 2),
                "avg_high_f": weather.get("avg_high_f"),
                "avg_low_f": weather.get("avg_low_f"),
                "flight_stops": flight.get("stops", "?"),
                "carrier": flight.get("carrier", "?"),
                "hotel_name": hotel.get("hotel_name", "N/A"),
            })

        # Send only the fields needed for ranking to minimize input tokens
        slim = [
            {k: v for k, v in r.items() if k in
             ("destination", "why", "flight_usd", "hotel_usd", "total_usd",
              "avg_high_f", "flight_stops", "carrier", "hotel_name")}
            for r in clean
        ]
        # Stable output format instructions → cached
        system_prompt = (
            "You are a travel advisor. When given destination pricing data, "
            "output a markdown table with exactly these columns: "
            "Rank | Destination | ✈️ Flight | 🏨 Hotel | 💰 Total | 🌡️ Avg High | Stops | Why Go. "
            "After the table, write exactly 2 sentences: "
            "first sentence names the best-value pick and why; "
            "second sentence names the most adventurous pick and why. "
            "Format prices as $X,XXX. Use --- for missing values."
        )

        # Variable part: user preferences + live price data → always fresh
        budget_str = f"${int(budget)}" if budget else "flexible"
        user_prompt = (
            f"Interests: {interests}. Budget: {budget_str}/person. Snow OK: {snow_ok}.\n"
            f"Data: {json.dumps(slim)}"
        )

        response = self.bedrock.converse(
            modelId=self.model_id,
            system=[{"text": system_prompt, "cacheControl": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": [{"text": user_prompt}]}],
            inferenceConfig={"maxTokens": 1000, "temperature": 0.4},
        )
        self._log_cache(response.get("usage", {}), "rank")
        return response["output"]["message"]["content"][0]["text"]

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------
    def find_trips(
        self,
        origin_city: str,
        origin_iata: str,
        depart_date: str,
        return_date: str,
        interests: str,
        budget: float = None,
        snow_ok: bool = False,
        adults: int = 1,
        children_ages: list = None,
        infants: int = 0,
        hotel_stars: int = None,
        max_stops: int = None,
        max_layover_hrs: int = None,
        weather_threshold_f: float = WEATHER_THRESHOLD_F,
        num_destinations: int = 12,
        on_progress=None,
    ) -> str:
        def progress(msg):
            if on_progress:
                on_progress(msg)

        progress(f"Asking Bedrock to suggest destinations based on: {interests}")
        destinations = self._suggest_destinations(origin_city, depart_date, interests, num_destinations)
        progress(f"Got {len(destinations)} destination suggestions")

        progress("Searching flights and weather in parallel...")
        results = self._parallel_search(destinations, origin_iata, depart_date, return_date, adults, children_ages, infants, max_stops, max_layover_hrs)

        threshold = None if snow_ok else weather_threshold_f
        results = self._filter_by_weather(results, threshold, snow_ok)
        progress(f"{len(results)} destinations passed weather filter (>={threshold}°F)")

        progress("Searching hotels for qualifying destinations...")
        results = self._fetch_hotels(results, depart_date, return_date, adults, children_ages, infants, hotel_stars)

        progress("Asking Bedrock to rank and summarize results...")
        summary = self._rank_and_summarize(results, interests, budget, snow_ok)

        return summary
