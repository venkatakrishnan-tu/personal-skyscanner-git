# Personal Skyscanner

Find cheaper travel destinations from your city using AWS Bedrock (Claude AI) + real-time Google Flights & Hotels data.

## What It Does

Given your origin, travel dates, and interests, it:
1. Uses Claude AI (via AWS Bedrock) to suggest 12 candidate destinations
2. Searches Google Flights + weather in parallel for all destinations
3. Filters by weather (60°F+ default, or snow-friendly mode)
4. Searches Google Hotels for qualifying destinations
5. Uses Claude AI to rank and present results as a table

## Architecture

```
AWS Bedrock (Claude Haiku)     — destination suggestions + ranking
Playwright (headless Chromium) — scrapes Google Flights & Hotels
Open-Meteo API                 — weather forecast (free, no key needed)
```

## Setup

### 1. AWS Credentials
```bash
brew install awscli
aws configure   # enter your Access Key ID + Secret
```
Then enable **Claude 3 Haiku** in AWS Console → Bedrock → Model access.

### 2. Install dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

### 3. Environment variables
```bash
cp .env.example .env
# No additional keys needed — AWS credentials are managed via aws configure
```

## Usage

```bash
python3 main.py \
  --origin 'Austin, TX' \
  --origin-iata AUS \
  --depart 2026-08-01 \
  --return 2026-08-08 \
  --interests 'beaches, hike, national parks' \
  --adults 2 \
  --children-ages 10 12 \
  --hotel-stars 4 \
  --max-stops 2 \
  --max-layover-hrs 3
```

## All Options

| Flag | Description | Default |
|---|---|---|
| `--origin` | Origin city | required |
| `--origin-iata` | Origin airport code | required |
| `--depart` | Departure date (YYYY-MM-DD) | required |
| `--return` | Return date (YYYY-MM-DD) | required |
| `--interests` | Travel interests | required |
| `--budget` | Max total per person (USD) | flexible |
| `--adults` | Number of adults (18+) | 1 |
| `--children-ages` | Age of each child e.g. `10 12` | none |
| `--infants` | Number of infants (under 2) | 0 |
| `--hotel-stars` | Hotel star rating (1-5) | any |
| `--max-stops` | Max flight stops (0-2) | any |
| `--max-layover-hrs` | Max layover in hours | any |
| `--snow` | Include cold/snow destinations | off |
| `--destinations` | Number of candidates to evaluate | 12 |
| `--model` | Bedrock model ID | Claude 3 Haiku |
| `--region` | AWS region | us-east-1 |

## Cost

Each run makes 2 AWS Bedrock calls using Claude 3 Haiku — approximately **$0.003–0.005 per run**.
Weather data via Open-Meteo is free. Flight and hotel data is scraped from Google.

## Notes

- Flight and hotel prices are scraped from Google Flights / Google Hotels in real time
- Weather beyond 16 days uses prior-year historical data as a climate proxy
- Prompt caching is enabled — repeated runs within 5 minutes get a cache discount on Bedrock
