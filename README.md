# Project-Web — Compare travel options between Spain and Germany

Project-Web helps small groups plan a one-way trip between selected Spanish and German cities. Enter an origin, a destination, a departure date and the number of adults. Compare flight and coach fares in euros with scheduled train journeys, then ask for a recommendation that explains the trade-offs. Every data source is free, needs no card and is used through its documented API, without scraping. Zaragoza → Munich is the first demo scenario to validate.

## Run locally

From the repository root, create a virtual environment with Python 3.13, install the dependencies and start the development server.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

Before starting the server, fill in `.env`. Set `DATABASE_URL` to `sqlite:///./dev.db` and `SESSION_SECRET` to a long random string. Leave `ENV` empty or set it to `development`. The app stops with a message naming any required variable that is missing. `alembic upgrade head` creates or updates the database schema from the same `DATABASE_URL`; run it again after pulling new migrations. Create a new migration after changing `app/models.py` with `alembic revision --autogenerate -m "describe the change"`. All configuration comes from environment variables; `.env` is ignored by git.

In another terminal, check that the app is running.

```sh
curl -i http://127.0.0.1:8000/api/health
```

The endpoint returns HTTP 200 with the JSON body `{"status":"ok"}`. Open the interactive API documentation at <http://127.0.0.1:8000/docs>. To use the app in the browser, create an account at <http://127.0.0.1:8000/register> or log in at <http://127.0.0.1:8000/login>; both take you to the protected start page at <http://127.0.0.1:8000/>.

Run the tests from the repository root with the virtual environment active.

```sh
python -m pytest
```

The database tests run on SQLite by default. To also run them on PostgreSQL, start a throwaway container and point `TEST_POSTGRES_URL` at it. The tests create and drop the tables in that database.

```sh
docker run -d --rm --name pg-test -e POSTGRES_PASSWORD=test -p 55432:5432 postgres:17
TEST_POSTGRES_URL=postgresql://postgres:test@localhost:55432/postgres python -m pytest
docker stop pg-test
```

## Deploy

The app runs at <https://project-web-ansc.onrender.com> on Render, with a Neon PostgreSQL database. Every merge into `main` deploys automatically. [docs/deploy.md](docs/deploy.md) lists the current settings and how to set both up from scratch.

> **Project design.** Features below describe the intended first version. Provider coverage, sample routes and deployment are verified during implementation.

## 1. What we will build

| Feature | What the user gets |
| --- | --- |
| Accounts | Register, log in and log out. Each account has its own search history. |
| Search | Select two supported cities, one departure date and the number of adults. Use a small city list with coordinates and a predefined set of reachable departure and arrival airports. |
| Flights | See the available departure and arrival airports, local times, airlines, duration, stops and quoted EUR prices when returned. Show the source and quote timestamp. |
| Coaches | See BlaBlaCar Bus trips for the selected date and adult count, with departure and arrival times, transfers and quoted EUR fares. Show the source and quote timestamp. |
| Trains | See scheduled departure and arrival times, routes and transfers when the timetable provider returns them. Show “Fare unavailable” for these journeys. |
| Airport access | When coverage permits, show scheduled links from the origin city to the departure airport and from the arrival airport to the destination city. Allow time for check-in and transfers when combining legs. Display flight-only duration when a connection cannot be verified, and label the fare “Flight only”. |
| Comparison | Rank numeric flight and coach quotes by price, per person and for the group. Show the cheapest priced option among returned quotes. Compare duration only for options with the same scope, such as city centre to city centre, and keep unpriced options visible. |
| AI recommendation | Stream an explanation of the available options, prices and timings. Python calculates the comparisons and sends the model the relevant options and missing data. The model explains those facts and leaves unknown prices and timings unspecified. |
| History and failures | Save the search, options and completed recommendation. Distinguish no results from provider downtime, missing coverage and quota exhaustion. Keep results from the provider that answered. |

## 2. Data sources and request budget

| Role | Source | First-version use |
| --- | --- | --- |
| Flights | [SerpApi Google Flights API](https://serpapi.com/google-flights-api) · [Free plan](https://serpapi.com/pricing) | Primary source. The free plan lists 250 searches per month and 50 per hour. Ask for one-way results in EUR for the selected date and adult count. Identical provider-cache hits within one hour are free. |
| Flight backup | [Ignav flight API](https://ignav.com/) · [pricing](https://ignav.com/pricing) | Backup selected on the server when SerpApi fails or its quota is exhausted. 1,000 free requests in total (not per month), no card. One-way fares with carrier, segments, duration, baggage information and booking links. Enable it after checking route coverage and the fare basis. |
| Coaches | [BlaBlaCar Bus API](https://bus-api.blablacar.com/) | Official API, free with an API key. Use the search endpoint for priced trips by origin, destination, date and passengers (the fares endpoint is only for caching standard adult fares). Refresh the stops list at most once a day. |
| Train schedules and airport links | [Transitous MOTIS API](https://transitous.org/api/) | Use the public API at `https://api.transitous.org/api/` for schedules, modes and transfers, with no API key. Results depend on available feeds, modes and routing horizons. Start with one city-to-city query and look up airport access only for a selected flight. |
| Car estimate (second sprint, if time allows) | [openrouteservice](https://openrouteservice.org/) · [EU Weekly Oil Bulletin](https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en) | Driving distance × consumption × fuel price, shared by the group. Free key, no card. Shown as computed, without tolls or parking. |
| Flight emissions (optional) | [Google Travel Impact Model API](https://developers.google.com/travel/impact-model) | Free CO₂ estimate per flight, shown next to the fare. |
| AI recommendation | [Groq](https://console.groq.com/) free plan | Streamed explanation of the options. The model never computes or looks up prices. |
| Timetable datasets | [Renfe Data](https://data.renfe.com/dataset/horarios-de-alta-velocidad-larga-distancia-y-media-distancia) · [SNCF Open Data](https://data.sncf.com/explore/dataset/horaires-sncf/information/) · [German DELFI GTFS](https://data.gov.de/suche/daten/delfi-timetable-gtfs) | Open timetable files for checking coverage or building a future offline prototype. A local router would need service calendars, transfers and cross-border feed coverage. GTFS ingestion and route calculation are outside the first version. |

One search makes one SerpApi request and one BlaBlaCar Bus request for the selected date, using the configured airport codes and coach stops. Cache successful lookups by provider, airport set, date, adult count and currency, and share the non-personal lookup cache across accounts. Keep provider metadata and the original quote time visible when serving saved results. Give each provider a timeout and keep repeated clicks from issuing duplicate requests. A three-day search would take up to three uncached flight searches with the same airport set, so the first version searches a single date. Confirm plan access and quota with a test account before deployment. Use recorded fixtures during development so that the 250 monthly SerpApi searches are kept for validation and the demo.

Sources considered and not used: Ryanair, Google Flights and FlixBus internal endpoints (unofficial, can be blocked), FlightPowers (50 requests per month), Amadeus Self-Service (closed in July 2026), Google Maps Routes (requires a billing account with a card) and LLM web search as a price source (prices cannot be traced to a seller).

The repository is public under the MIT licence, as Transitous requires for open-source, non-commercial projects. Follow the provider’s usage policy. Send a `User-Agent` with the app name, version and a contact URL or email. Keep query volume low and preserve the applicable source attributions.

## 3. What to validate before the demo

1. Test one-way SerpApi searches for one and three adults on a specific date. Check that the selected airports and EUR amounts are correct. Verify whether each returned amount is a group total or a per-person price before deriving the other figure. If the basis cannot be verified, label the quote accordingly and exclude it from group-price comparisons. Prices reflect the lookup and may change before booking.
2. Test the full Zaragoza → Munich ground journey on a specific date. If coverage or routing limits prevent a full result, show that status and demonstrate Transitous using a separately verified corridor, such as an airport link or a shorter cross-border journey. Check date changes across midnight and preserve local departure and arrival times.
3. Test BlaBlaCar Bus: register for an API key, check that Zaragoza and Munich (or the nearest covered stops) appear in the stops list and compare the fare for one and three adults with the BlaBlaCar website.
4. Test Ignav for the same route and date as SerpApi: check that it covers the route, the currency and whether fares are per person or per group, before enabling it as the backup.
5. Test the deployed app with an empty result, a provider timeout and a quota error. Use recorded or synthetic fixtures for repeatable tests and label any fixture shown in a demo.
6. Rehearse registration, streaming, persistence, isolation between accounts and an input error on the public URL.

## 4. Architecture

FastAPI serves keyboard-accessible HTML, CSS and JavaScript. The browser calls the app API with a session cookie. FastAPI validates input, checks search ownership, fetches provider data and saves normalized options using SQLAlchemy and Alembic. Use SQLite locally and Neon PostgreSQL on Render. Hash passwords with Argon2 and serve the deployed site over HTTPS.

| Page | API | Behaviour |
| --- | --- | --- |
| Register and sign in | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout` | Create or end a session. |
| Search and results | `POST /api/searches`, `GET /api/searches/{id}` | Validate input, fetch results and return the user’s saved search. |
| My searches | `GET /api/searches` | List searches belonging to the signed-in user. |
| Recommendation | `POST /api/searches/{id}/recommendation` | After the ownership check, send normalized options to Groq, stream the answer to the browser and save it upon completion. |

The relational model has four tables. A `User` owns many `Search` records. A `Search` has many `TravelOption` records and at most one saved `Recommendation`. Travel options retain provider, timestamps, fare basis and schedule data. An attempt to access another user’s search returns 404. FastAPI exposes OpenAPI documentation at `/docs` and uses a consistent error format. Stream failures produce an explicit UI message and allow retry.

Keep settings in environment variables, including `DATABASE_URL`, `SESSION_SECRET`, `SERPAPI_API_KEY`, `IGNAV_API_KEY`, `BLABLACAR_BUS_API_KEY`, `GROQ_API_KEY` and the optional `ORS_API_KEY` and `TIM_API_KEY`. Provider requests and secrets stay on the backend. The LLM only receives the itinerary details needed for the recommendation.

## 5. Delivery and defence

| Date | Deliverable |
| --- | --- |
| Fri 11 Dec 2026 | M2. A public HTTPS URL with login and one working page. Prioritize this deployment before adding transport providers. |
| Tue 15 or Wed 16 Dec 2026 | English defence. Ten minutes with the live demo, then five minutes of individual questions. Open the public site ahead of the slot and start signed out. |
| Tue 22 Dec 2026, 23:59 | Submit the repository URL, public URL and English PDF report of at most eight pages in the PDU. |

For the live demo, register at the deployed URL, run a search and stream a recommendation. Log out and back in to show saved data. Sign in with a second account and show that the first account’s data is private. Finish with a clear error, such as a validation message for invalid input. Prepare the second account in advance.

| Member | Owns | Reviews |
| --- | --- | --- |
| A | Accounts, database, error format and deployment | Front end |
| B | Providers, normalization, cache and coverage checks | AI service |
| C | Pages, accessibility, browser streaming and AI service | Providers |

Each member reviews the others’ code and can explain it during the defence. The report includes an architecture diagram, three design decisions and their alternatives, median and 95th-percentile latency across 20 model calls, estimated paid-plan cost per request, two-week improvements, contributions and the declaration of AI use.

## 6. Future work

A fare-by-day view for dates actually searched, return trips and a wider city list can follow once the first version works. A city-to-city cost comparison would require reliable prices for airport transfers and train journeys.

The existing [design notes](docs/design.md), [search plan](docs/search.md), [validation notes](docs/validation.md), [data-source notes](docs/data-sources.md) and [decision log](docs/decisions.md) predate this provider revision. Use this README for the current scope.
