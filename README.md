# Remote Observatory Suitability Analysis — V1.9 Community Beta

An open-source Meridian Astro Systems project for comparing historical potential imaging and electronically assisted astronomy (EAA) opportunities across remote observatory sites. Select your home time zone, sites, years and observing criteria. See Quick Start in the app.

## Run locally or deploy
Python 3.12 is recommended. Install `requirements.txt`, supply the 30 historical CSV files in `Data/` (2021–2025 and January–November 2026), and run `streamlit run app.py`. The optional `download_weather.py` script retrieves missing data for maintainers; visitors do not call the archive API. Respect Open-Meteo API terms. On Streamlit Community Cloud select `app.py` and Python 3.12.

## Methodology and limitations
Hourly historical modeled weather from Open-Meteo, with approximate site coordinates; not measured observatory uptime or guaranteed usable imaging. Cloud-only qualifying nights use at least 30% of modeled nighttime samples satisfying the cloud limit; clear nights use at least 80%. Imaging uses solar altitude and weather filters and optionally lunar altitude; EAA additionally uses the observer's local time window and minimum consecutive hourly samples. Hourly midpoint solar/lunar positions approximate continuous conditions. Humidity is not a direct dew prediction. Moon ignored is an upper bound, not guaranteed narrowband usability. Costs are user estimates in USD. Partial years should be compared over matching periods. The app does not model target-specific visibility or roof policies. Data coverage and exact model grid locations may differ from facility coordinates.

## License and data
Application source: GNU Affero General Public License v3.0 (see repository LICENSE). Lunar calculations use pysweph / Swiss Ephemeris, available under AGPL or commercial terms; see https://www.astro.com/swisseph/ and https://github.com/sailorfe/pysweph for upstream source and licensing. Weather data: [Open-Meteo](https://open-meteo.com/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); archived hourly weather is processed into derived observing statistics. CSV filenames identify sites; embedded metadata records modeled coordinates. Weather data retains its own license, separate from application code. No endorsement by listed facilities is implied.

Settings and costs are session-specific; no shared configuration is saved by the public interface. Cloud hosting resource limits and simultaneous use remain to be tested.
