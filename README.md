# Project-Web — Compare travel options between Spain and Germany

Project-Web helps small groups plan a one-way trip between selected Spanish and German cities. Enter an origin, a destination, a departure date and the number of adults. Compare flight quotes in euros with scheduled train and bus journeys, then ask for a recommendation that explains the trade-offs. Zaragoza → Munich is the first demo scenario to validate.

> **Project design.** Features below describe the intended first version. Provider coverage, sample routes and deployment are verified during implementation.

## 1. What we will build

| Feature | What the user gets |
| --- | --- |
| Accounts | Register, log in and log out. Each account has its own search history. |
| Search | Select two supported cities, one departure date and the number of adults. Use a small city list with coordinates and a predefined set of reachable departure and arrival airports. |
| Flights | See the available departure and arrival airports, local times, airlines, duration, stops and quoted EUR prices when returned. Show the source and quote timestamp. |
| Trains and buses | See scheduled departure and arrival times, routes, modes and transfers when the timetable provider returns them. Show “Fare unavailable” for these journeys. |
| Airport access | When coverage permits, show scheduled links from the origin city to the departure airport and from the arrival airport to the destination city. Allow time for check-in and transfers when combining legs. Display flight-only duration when a connection cannot be verified, and label the fare “Flight only”. |
| Comparison | Rank numeric flight quotes by price. Show the cheapest flight among returned quotes. Compare duration only for options with the same scope, such as city centre to city centre, and keep unpriced options visible. |
| AI recommendation | Stream an explanation of the available options, prices and timings. Python calculates the comparisons and sends the model the relevant options and missing data. The model explains those facts and leaves unknown prices and timings unspecified. |
| History and failures | Save the search, options and completed recommendation. Distinguish no results from provider downtime, missing coverage and quota exhaustion. Keep results from the provider that answered. |

## 2. Data sources and request budget

| Role | Source | First-version use |
| --- | --- | --- |
| Flights | [SerpApi Google Flights API](https://serpapi.com/google-flights-api) · [Free plan](https://serpapi.com/pricing) | Primary source. The free plan lists 250 searches per month and 50 per hour. Ask for one-way results in EUR for the selected date and adult count. Identical provider-cache hits within one hour are free. |
| Flight backup | [FlightPowers Google Flights Live API](https://flightpowers.com/) · [BASIC plan](https://flightpowers.com/pricing) | Optional backup selected explicitly on the server. BASIC lists 50 flight requests per month through RapidAPI, with a hard cap and no card. Enable it after checking that the route, seat count, currency and fare fields match what the interface displays. |
| Train, bus and airport links | [Transitous MOTIS API](https://transitous.org/api/) | Use the public API at `https://api.transitous.org/api/` for schedules, modes and transfers, with no API key. Results depend on available feeds, modes and routing horizons. Start with one city-to-city query and look up airport access only for a selected flight. |
| Timetable datasets | [Renfe Data](https://data.renfe.com/dataset/horarios-de-alta-velocidad-larga-distancia-y-media-distancia) · [SNCF Open Data](https://data.sncf.com/explore/dataset/horaires-sncf/information/) · [German DELFI GTFS](https://data.gov.de/suche/daten/delfi-timetable-gtfs) | Open timetable files for checking coverage or building a future offline prototype. A local router would need service calendars, transfers and cross-border feed coverage. GTFS ingestion and route calculation are outside the first version. |

The server makes one SerpApi request per selected date using the configured airport codes. Cache successful lookups by provider, airport set, date, adult count and currency, and share the non-personal lookup cache across accounts. Keep provider metadata and the original quote time visible when serving saved results. Give each provider a timeout and keep repeated clicks from issuing duplicate requests. A three-day search would take up to three uncached flight searches with the same airport set, so the first version searches a single date. Confirm plan access and quota with a test account before deployment.

Use Transitous for light prototype testing. Before enabling it in the public deployment, publish the code under an appropriate open-source licence agreed by the team and follow the provider’s usage policy. Send a `User-Agent` with the app name, version and a contact URL or email. Keep query volume low and preserve the applicable source attributions.

## 3. What to validate before the demo

1. Test one-way SerpApi searches for one and three adults on a specific date. Check that the selected airports and EUR amounts are correct. Verify whether each returned amount is a group total or a per-person price before deriving the other figure. If the basis cannot be verified, label the quote accordingly and exclude it from group-price comparisons. Prices reflect the lookup and may change before booking.
2. Test the full Zaragoza → Munich ground journey on a specific date. If coverage or routing limits prevent a full result, show that status and demonstrate Transitous using a separately verified corridor, such as an airport link or a shorter cross-border journey. Check date changes across midnight and preserve local departure and arrival times.
3. Test the deployed app with an empty result, a provider timeout and a quota error. Use recorded or synthetic fixtures for repeatable tests and label any fixture shown in a demo. If enabling FlightPowers, verify its response and quota separately before switching providers.
4. Rehearse registration, streaming, persistence, isolation between accounts and an input error on the public URL.

## 4. Architecture

FastAPI serves keyboard-accessible HTML, CSS and JavaScript. The browser calls the app API with a session cookie. FastAPI validates input, checks search ownership, fetches provider data and saves normalized options using SQLAlchemy and Alembic. Use SQLite locally and Neon PostgreSQL on Render. Hash passwords with Argon2 and serve the deployed site over HTTPS.

| Page | API | Behaviour |
| --- | --- | --- |
| Register and sign in | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout` | Create or end a session. |
| Search and results | `POST /api/searches`, `GET /api/searches/{id}` | Validate input, fetch results and return the user’s saved search. |
| My searches | `GET /api/searches` | List searches belonging to the signed-in user. |
| Recommendation | `POST /api/searches/{id}/recommendation` | After the ownership check, send normalized options to Groq, stream the answer to the browser and save it upon completion. |

The relational model has four tables. A `User` owns many `Search` records. A `Search` has many `TravelOption` records and at most one saved `Recommendation`. Travel options retain provider, timestamps, fare basis and schedule data. An attempt to access another user’s search returns 404. FastAPI exposes OpenAPI documentation at `/docs` and uses a consistent error format. Stream failures produce an explicit UI message and allow retry.

Keep settings in environment variables, including `DATABASE_URL`, `SESSION_SECRET`, `SERPAPI_API_KEY`, `GROQ_API_KEY` and the optional `RAPIDAPI_KEY`. Provider requests and secrets stay on the backend. The LLM only receives the itinerary details needed for the recommendation.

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

A fare-by-day view for dates actually searched, return trips and a wider city list can follow once the first version works. A city-to-city cost comparison would require reliable prices for airport transfers and ground transport. A car estimate can be added later with its assumptions and cost components shown separately.

The existing [design notes](docs/design.md), [search plan](docs/search.md), [validation notes](docs/validation.md), [data-source notes](docs/data-sources.md) and [decision log](docs/decisions.md) predate this provider revision. Use this README for the current scope.
