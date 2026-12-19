# Pakistan Air Quality and Weather — Phase 01

![tests](https://github.com/MahadMunir505/Pakistan-Air-Quality-and-Weather/actions/workflows/ci.yml/badge.svg)

**Phase 01: ETL pipeline and structured exploratory data analysis (EDA)** for hourly air-quality and weather data of
10 Pakistani cities, presented in an interactive Streamlit dashboard with light and dark mode.

Scope: Phase 01 only. Machine learning, PyTorch and MLflow belong to later phases.

## Phase-01 requirements and where they are met
| Requirement | Implementation |
|---|---|
| Extract from an API | `etl/openweather_client.py` (air pollution, **free API key**), `etl/open_meteo_client.py` (weather, keyless), shared `etl/http_client.py` with timeouts, retries and status-code handling (200, 401/403, 429, 5xx, other 4xx) |
| API key kept out of the code | `config.py` `Settings` (**pydantic-settings**) reads `OPENWEATHER_API_KEY` from `.env`; `SecretStr`; `.env` is git-ignored; key is redacted from every error message |
| Transform with pandas | `etl/etl_pipeline.py`: duplicates, types, missing values (per-city interpolation then median), calendar features, AQI, outlier analysis; row counts before and after |
| Validate with Pydantic | `etl/schema.py` `AirQualityRecord` with `Field` constraints; bad rows are quarantined with the reason in `rejected_records.csv`, the pipeline never crashes on them |
| Load | cleaned CSV (`to_csv(index=False)`, overwritten each run) and a SQLite table; reloaded with `read_csv` to prove 0 duplicate keys |
| Structured EDA | `eda/analysis.py`: five questions, each with a plot and a finding computed from the data; correlation, distributions, an "ask your own question" tool |
| Reproducible and tested | `pytest` suite (no internet or key needed), GitHub Actions CI, `viva_demo.py` |

## Architecture
```mermaid
flowchart LR
    A[OpenWeather Air Pollution API<br/>free key from .env] --> E[Extract<br/>etl/extract.py]
    B[Open-Meteo Weather API<br/>keyless] --> E
    E -->|raw copy| R[(data/raw/api_raw.csv)]
    E --> T[Transform<br/>pandas]
    T --> V[Validate<br/>Pydantic]
    V -->|valid rows| L[Load]
    V -->|rejected + reason| Q[(rejected_records.csv)]
    L --> C[(cleaned_dataset.csv)]
    L --> D[(SQLite air_quality.db)]
    C --> S[Streamlit dashboard + EDA]
```

## Get your free API key (OpenWeather)
1. Create a free account at <https://home.openweathermap.org/users/sign_up> and confirm your e-mail.
2. Open **My API keys** (<https://home.openweathermap.org/api_keys>) and copy the key.
3. `copy .env.example .env` and paste it: `OPENWEATHER_API_KEY=your_key_here`
4. A new key can take up to about 2 hours to activate (HTTP 401 until then).
5. Test it: `python etl/openweather_client.py`

The free plan includes the Air Pollution API (current, forecast and history from 27 Nov 2020) with 60 calls/minute
and 1,000,000 calls/month. Weather history is not free there, so weather comes from Open-Meteo (no key).
Without a key the pipeline automatically uses Open-Meteo's keyless air-quality API (`AIR_PROVIDER=auto`).
Never commit `.env` or share the key.

## Setup and run
Python 3.10 or newer.
```bash
python -m venv venv
venv\Scripts\activate                # Windows  (Linux/macOS: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env               # then paste your key
python etl/etl_pipeline.py           # live API calls -> data/processed/cleaned_dataset.csv, SQLite, reports/etl_report.json
streamlit run streamlit_app.py       # dashboard; use the "Dark mode" toggle in the sidebar
```
Other pipeline options
```bash
python etl/etl_pipeline.py --past-days 30
python etl/etl_pipeline.py --air-provider open-meteo        # keyless provider
python etl/etl_pipeline.py --source saved                   # reuse data/raw/api_raw.csv, no internet
python etl/etl_pipeline.py --source csv --input path/to/dataset.csv   # a supplied CSV file
```
If the API is unreachable the pipeline falls back to the saved raw copy and records that in the report.
A wrong or missing key stops the run with a clear message instead of hiding the problem.

## Dashboard appearance
The dashboard uses a **kinetic typography** look: large uppercase variable-font headlines whose letters rise in and ripple,
a scrolling ticker band, outlined step numerals, hard-edged cards with an accent shadow on hover, and monospace micro-labels.
Fonts (Anybody, Inter, JetBrains Mono) load from Google Fonts, so the browser needs internet access; without it the
fallback fonts are used. All motion stops for visitors whose system asks for reduced motion.

Open the sidebar, **Appearance**:
- **Colour theme**: Ocean, Forest, Sunset, Violet, Rose or Slate. You can also choose it from the link, e.g. `http://localhost:8501/?theme=Forest`.
- **Mode**: Auto (follows Streamlit's own setting, top-right menu > Settings > Theme), Light or Dark.

This is appearance only. The ETL, validation, EDA and data are unchanged.

## Tests and demos
```bash
pip install -r requirements-dev.txt
python -m pytest -q tests          # 16 tests: ETL, validation, idempotent load, API errors, key handling
python viva_demo.py                # validation / rerun / EDA demos for the viva
```

## Project structure
```
config.py                   settings (pydantic-settings), paths, cities, variable metadata
etl/http_client.py          shared HTTP layer: retries, status codes, key redaction
etl/openweather_client.py   air pollution (needs key)
etl/open_meteo_client.py    weather (keyless) and fallback air quality
etl/extract.py              combines providers, reads CSV sources
etl/schema.py               Pydantic model AirQualityRecord + validate_records()
etl/etl_pipeline.py         transform + load + report, command-line entry point
eda/analysis.py             EDA functions and the five key questions
streamlit_app.py            dashboard (Overview, ETL pipeline, EDA, Air quality, Weather, Cities, Data, About)
tests/                      pytest suite
viva_demo.py                live demos
```

## Data dictionary
Identifiers: `timestamp`, `date`, `city`, `latitude`, `longitude`. Pollutants (µg/m³): `pm2_5`, `pm10`, `carbon_monoxide`,
`nitrogen_dioxide`, `sulphur_dioxide`, `ozone`, plus `nitrogen_monoxide` and `ammonia` (OpenWeather) or `dust` (Open-Meteo).
Weather: `temperature` (°C), `humidity` (%), `precipitation` (mm), `wind_speed` (km/h), `wind_direction` (°), `pressure` (hPa).
Derived: `aqi` and `aqi_category` (from PM2.5, US EPA breakpoints, 2024 revision), `year`, `month`, `month_name`, `day`, `week`,
`day_of_week`, `hour`, `is_weekend`, `season`.

## Design decisions
- **Missing values are imputed before validation**, so a small gap is repaired instead of rejecting a whole row. Physically impossible values are rejected.
- **Outliers are analysed (IQR, Z-score) but kept**: pollution spikes are real events.
- **Idempotent load**: CSV overwritten, SQLite table replaced, rows unique per city and hour.
- **A numeric AQI is derived from PM2.5 only**, so AQI and PM2.5 correlate by construction.

## Limitations
- Air-quality values from both providers are model estimates (CAMS-based), not ground-station readings.
- The APIs give the recent past (Open-Meteo weather: at most 92 days), so seasonal conclusions are limited.
- Row counts change on every run because the window moves; read them from the ETL page or `reports/etl_report.json`.

## Data sources and licences
Air quality: [OpenWeather](https://openweathermap.org/api/air-pollution) (ODbL) or [Open-Meteo](https://open-meteo.com) (CC BY 4.0).
Weather: Open-Meteo.com (CC BY 4.0). Code: MIT (see `LICENSE`).
