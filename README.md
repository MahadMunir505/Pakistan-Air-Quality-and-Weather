# Pakistan Air Quality and Weather — Phase 01

An **ETL pipeline, exploratory data analysis (EDA) and interactive Streamlit dashboard** for hourly air-quality and weather data from 10 Pakistani cities.

Machine learning, PyTorch and MLflow belong to later phases and are not part of this one.

**Cities:** Lahore, Karachi, Islamabad, Rawalpindi, Faisalabad, Multan, Peshawar, Quetta, Rahim Yar Khan, Sialkot

## Features
- Live extraction from two APIs, with retries, rate-limit handling and API-key redaction
- Works without an API key (keyless fallback provider)
- Cleaning with pandas and row-level validation with Pydantic; rejected rows are quarantined with the reason
- Loads to CSV and SQLite; reruns never create duplicates
- Five data-driven EDA questions, correlations, distributions and an "ask your own question" tool
- 8-page dashboard with filters, 6 colour themes, light/dark mode and CSV download
- 16 offline tests and a viva demo script

## Quick start
Requires Python 3.10 or newer.

```bash
python -m venv venv
venv\Scripts\activate            # Windows
source venv/bin/activate         # Linux / macOS

pip install -r requirements.txt
python etl/etl_pipeline.py       # fetch, clean, validate, load
streamlit run streamlit_app.py   # open the dashboard
```

If no cleaned dataset exists, the dashboard runs the pipeline itself on first launch.

## API key (optional)
Weather always comes from Open-Meteo (no key). Pollutants come from OpenWeather if you have a key, otherwise from Open-Meteo.

1. [Sign up at OpenWeather](https://home.openweathermap.org/users/sign_up) and copy a key from [My API keys](https://home.openweathermap.org/api_keys).
2. Copy `.env.example` to `.env` (`copy` on Windows, `cp` elsewhere).
3. Set `OPENWEATHER_API_KEY=your_key_here` with your real key.
4. Check it with `python etl/openweather_client.py`. A new key can take about 2 hours to activate (HTTP 401 until then).

Never commit `.env`, and never put a real key in `.env.example`.

| Setting | Values | Default |
|---|---|---|
| `OPENWEATHER_API_KEY` | your key, or empty | empty |
| `AIR_PROVIDER` | `auto`, `openweather`, `open-meteo` | `auto` |
| `PAST_DAYS` | 1 to 92 | 60 |

## Pipeline options
```bash
python etl/etl_pipeline.py --past-days 30
python etl/etl_pipeline.py --air-provider open-meteo
python etl/etl_pipeline.py --source saved                      # reuse data/raw/api_raw.csv, offline
python etl/etl_pipeline.py --source csv --input my_data.csv    # use your own CSV
```

A supplied CSV needs: `timestamp`, `city`, `latitude`, `longitude`, `pm10`, `pm2_5`, `carbon_monoxide`, `nitrogen_dioxide`, `sulphur_dioxide`, `ozone`, `temperature`, `humidity`, `precipitation`, `wind_speed`, `wind_direction`, `pressure`.

## How it works
```mermaid
flowchart LR
    A[OpenWeather<br/>air pollution] --> E[Extract]
    B[Open-Meteo<br/>weather + fallback air] --> E
    E --> R[(api_raw.csv)]
    E --> T[Transform<br/>pandas]
    T --> V[Validate<br/>Pydantic]
    V -->|valid| L[Load]
    V -->|rejected| Q[(rejected_records.csv)]
    L --> C[(cleaned_dataset.csv)]
    L --> D[(air_quality.db)]
    L --> J[(etl_report.json)]
    C --> S[Streamlit dashboard + EDA]
```

**Extract.** HTTP 429, 5xx and network errors are retried (3 attempts). 401/403 stop the run at once so a bad key is not hidden. A city that fails is skipped with a warning. If no city can be downloaded, the saved raw copy is used.

**Transform.**
1. Drop optional pollutant columns that are entirely empty
2. Remove duplicate rows and duplicate (city, hour) pairs
3. Convert types and tidy city names
4. Fill gaps per city (interpolation up to 6 hours, then city median, then overall median)
5. Validate each row against physical limits (e.g. humidity 0–100, coordinates inside Pakistan)
6. Add calendar features, season, AQI and AQI category
7. Screen outliers (IQR and Z-score) and keep them, since pollution spikes are real events

**Load.** The CSV is overwritten and the SQLite table `air_quality` is replaced. The CSV is then read back to confirm there are no duplicate keys. The run report includes completeness, validity and uniqueness scores.

## Dashboard
| Page | Contents |
|---|---|
| Overview | Key figures, AQI trends, category shares, latest reading per city |
| ETL pipeline | Run the pipeline, see each step, quality scores, outliers, and try the validator |
| EDA | Five questions, distributions, statistics, correlation matrix, custom queries |
| Air quality | Pollutants by city, AQI category mix, hourly, weekday and daily patterns |
| Weather | Weather trends and AQI against each weather variable |
| Cities | Ranking, city-by-hour heat map, weekly comparison |
| Data | Search, choose columns, download filtered CSV |
| About | Project summary, sources and limits |

Themes are Ocean, Forest, Sunset, Violet, Rose and Slate (sidebar, or `?theme=Forest` in the URL). Fonts load from Google Fonts, with fallbacks when offline.

## Sample findings
From the saved run of 14,580 hourly rows, 16 October to 15 December 2026. These change whenever the data is refreshed.

| Question | Finding |
|---|---|
| Highest PM2.5? | Faisalabad, 135.8 µg/m³, about 9 times Quetta (15.2) |
| Worst time of day? | 22:00 (94.6 µg/m³); lowest at 15:00 (35.8) |
| Does wind clear the air? | Only weakly (r = -0.15) |
| Weekdays or weekends? | Weekends are 8.1% lower |
| How often is AQI 151 or more? | 45.7% of hours overall; Faisalabad 82.4%, Quetta 0.8% |

## Data dictionary
| Group | Columns |
|---|---|
| Identifiers | `timestamp` (Pakistan time), `date`, `city`, `latitude`, `longitude` |
| Pollutants (µg/m³) | `pm2_5`, `pm10`, `carbon_monoxide`, `nitrogen_dioxide`, `sulphur_dioxide`, `ozone` |
| Provider-specific | `nitrogen_monoxide`, `ammonia` (OpenWeather); `dust` (Open-Meteo) |
| Weather | `temperature` (°C), `humidity` (%), `precipitation` (mm), `wind_speed` (km/h), `wind_direction` (°), `pressure` (hPa) |
| AQI | `aqi`, `aqi_category` |
| Calendar | `year`, `month`, `month_name`, `day`, `week`, `day_of_week`, `hour`, `is_weekend`, `season` |

## Tests and demos
```bash
pip install -r requirements-dev.txt
python -m pytest -q tests        # 16 tests, no internet or key needed

python viva_demo.py              # all demos (run the pipeline first)
python viva_demo.py validation   # or: rerun, eda
```

## Project structure
```
config.py                   settings, paths, cities, variable names
etl/http_client.py          retries, status codes, key redaction
etl/openweather_client.py   air pollution (needs key)
etl/open_meteo_client.py    weather and fallback air quality
etl/extract.py              combines providers, reads CSV input
etl/schema.py               Pydantic model and validation
etl/etl_pipeline.py         transform, load, report, command line
eda/analysis.py             EDA functions and key questions
streamlit_app.py            dashboard
tests/                      pytest suite
viva_demo.py                live demos
assets/                     logo
data/                       raw and processed data
reports/                    ETL run report
```

## Limitations
- Air-quality values are model estimates, not ground-station readings.
- AQI is calculated from **each hour's PM2.5 alone** using US EPA breakpoints (2024). The official EPA AQI uses a 24-hour average and other pollutants, so treat it as an indicator.
- AQI and PM2.5 are therefore correlated by construction.
- Only recent history is covered (at most 92 days), so seasonal conclusions are limited.

## Data sources and licence
Air quality: [OpenWeather](https://openweathermap.org/api/air-pollution) (ODbL) or [Open-Meteo](https://open-meteo.com) (CC BY 4.0). Weather: Open-Meteo (CC BY 4.0). Code: MIT, see [LICENSE](LICENSE).
