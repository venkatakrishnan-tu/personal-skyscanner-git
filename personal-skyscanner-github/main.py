#!/usr/bin/env python3
"""
Travel Finder — powered by AWS Bedrock + Playwright

Usage:
  python main.py \
    --origin "Austin, TX" \
    --origin-iata AUS \
    --depart 2025-11-24 \
    --return 2025-12-01 \
    --interests "beaches, snorkeling, seafood, nightlife" \
    --budget 2000 \
    --adults 2 \
    --children 2 \
    --infants 0
"""

import argparse
import sys
from dotenv import load_dotenv

load_dotenv()

from display import print_header, print_progress, print_results
from travel_agent import TravelAgent


def parse_args():
    p = argparse.ArgumentParser(
        description="Find cheaper travel destinations using AWS Bedrock"
    )
    p.add_argument("--origin", required=True, help='Origin city e.g. "Austin, TX"')
    p.add_argument("--origin-iata", required=True, help="Origin airport IATA code e.g. AUS")
    p.add_argument("--depart", required=True, help="Departure date YYYY-MM-DD")
    p.add_argument("--return", dest="return_date", required=True, help="Return date YYYY-MM-DD")
    p.add_argument(
        "--interests",
        required=True,
        help='Your travel interests e.g. "beaches, hiking, local food"',
    )
    p.add_argument("--budget", type=float, default=None, help="Total budget per person in USD")
    p.add_argument(
        "--snow",
        action="store_true",
        help="Include cold/snow destinations (disables 60°F weather filter)",
    )
    p.add_argument("--adults", type=int, default=1, help="Number of adult travelers (18+)")
    p.add_argument(
        "--children-ages",
        nargs="*",
        type=int,
        default=[],
        metavar="AGE",
        help="Age of each child e.g. --children-ages 5 8 12",
    )
    p.add_argument("--infants", type=int, default=0, help="Number of infants (under 2, lap seated)")
    p.add_argument("--hotel-stars", type=int, choices=[1, 2, 3, 4, 5], default=None,
                   help="Hotel star rating e.g. --hotel-stars 4")
    p.add_argument("--max-stops", type=int, choices=[0, 1, 2], default=None,
                   help="Maximum flight stops e.g. --max-stops 2")
    p.add_argument("--max-layover-hrs", type=int, default=None,
                   help="Maximum layover duration in hours e.g. --max-layover-hrs 3")
    p.add_argument(
        "--destinations",
        type=int,
        default=12,
        help="Number of candidate destinations to evaluate (default 12)",
    )
    p.add_argument(
        "--model",
        default="us.anthropic.claude-3-haiku-20240307-v1:0",
        help="Bedrock model ID",
    )
    p.add_argument("--region", default="us-east-1", help="AWS region for Bedrock")
    return p.parse_args()


def main():
    args = parse_args()
    print_header(args)

    agent = TravelAgent(model_id=args.model, region=args.region)

    try:
        result = agent.find_trips(
            origin_city=args.origin,
            origin_iata=args.origin_iata.upper(),
            depart_date=args.depart,
            return_date=args.return_date,
            interests=args.interests,
            budget=args.budget,
            snow_ok=args.snow,
            adults=args.adults,
            children_ages=args.children_ages,
            infants=args.infants,
            hotel_stars=args.hotel_stars,
            max_stops=args.max_stops,
            max_layover_hrs=args.max_layover_hrs,
            num_destinations=args.destinations,
            on_progress=print_progress,
        )
        print_results(result)
    except KeyboardInterrupt:
        print("\nCancelled.")
        sys.exit(0)
    except Exception as e:
        print(f"\n[ERROR] {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
