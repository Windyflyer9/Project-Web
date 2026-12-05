# Project-Web — cheapest way to travel between European cities

## 1. What the application does

**User:** a student or budget traveller who wants to go from one European city to another (first target: **Spain ↔ Germany**, e.g. Zaragoza → Munich) inside a **date window** they choose, and wants to know **the cheapest way to get there**.

**What they can do:**

1. Create an account, log in, log out.
2. Search: origin city, destination city, date window (max 7 days), number of adults, optional max budget, and a radius in km to also consider **nearby departure airports/stations** (e.g. Zaragoza → also Barcelona and Madrid).
3. See every option we found (flight, train, bus, car), sorted by price, with the cheapest one highlighted.
4. Read an **AI recommendation**, streamed on screen while it is generated, that explains the cheapest, the fastest and the best trade-off, using only the options we found.
5. Reopen their past searches later. Nobody else can see them.

**The test from the brief, mapped to our app**

| Brief test step | In our app |
|---|---|
| Open the public URL, create an account | `/register` page on Render (HTTPS) |
| Use the AI feature (streaming) | Search → "Get recommendation" → text appears token by token |
| Log out, log in again, data is still there | "My searches" lists the saved search, options and recommendation |
| Second account cannot see the data | Second account sees an empty list; `GET /api/searches/{id}` of the first user returns **404** |
| What the user sees when something fails | Too-long input → 422 shown in the form; model down / Groq limit → clear message; a provider down → "FlixBus not available right now" while the others still show |

---

## 2. Scope

### MVP

- Accounts (C3), own pages (C1), FastAPI with `/docs` (C2), PostgreSQL on Neon (C4, C7), secrets in env vars (C6).
- Search **Spain ↔ Germany** with these providers (see §5):
  - Flights: `ryanair-py` + `fast-flights`
  - Trains: Deutsche Bahn (`v6.db.transport.rest`, with price) + Renfe GTFS (schedule only, no price)
  - Bus: FlixBus (internal JSON API)
  - Car: distance from openrouteservice × consumption × fuel price from the EU Weekly Oil Bulletin
- Cheapest option computed **in Python** from real prices.
- AI recommendation with **Groq**, streamed (C5).
- Cache of every provider answer in the database, with the time it was fetched.

### Phase 2 (only if the MVP is finished)

- More of Europe: Wizz Air (`Flywizz`), NS (Netherlands, official API with price), SBB (Switzerland, OJP Fare beta), schedules for the rest of Europe from Transitous (no price).
- Map of the route (Leaflet + OSM tiles).
- Optional extension **E4 — usage limits**: per-user rate limit on searches and recommendations + measured cost per request (it also gives us the cost figures for the report).

### Out of scope (and we say so in the UI)

- Booking or payment. We link to the operator's website.
- **Combining legs from different operators** (e.g. Renfe to Barcelona + FlixBus to Munich). We only show options that one provider sells as one trip.
- Hotel prices, tolls, luggage fees.
- Inventing prices. If a provider gives no price, the UI says **"price not available"**.

---

## 3. Pages (front-end, C1)

Plain HTML + CSS + JavaScript served by FastAPI (`/static`). No framework. All controls are real `<button>`, `<a>`, `<input>`, `<label>` elements, so everything works **with the keyboard**; visible focus styles; errors announced with `aria-live="polite"`.

| Page | URL | Content |
|---|---|---|
| Register | `/register` | email, password (min 8), confirm → `POST /api/auth/register` |
| Log in | `/login` | email, password → `POST /api/auth/login` |
| New search | `/` | origin & destination (autocomplete from `GET /api/locations`), date from/to, adults, max budget, radius km, modes (checkboxes) |
| Results | `/searches/{id}` | table of options sorted by price, cheapest highlighted, provider status row, "Get recommendation" button, streamed text area |
| My searches | `/searches` | list of the user's past searches (date, route, cheapest price), delete button |

Wireframe of the results page:

```text
+------------------------------------------------------------------+
| Project-Web                         My searches       Log out    |
+------------------------------------------------------------------+
| Zaragoza (+ BCN, MAD within 300 km) -> Munich                    |
| 15-20 Jan 2027 - 1 adult                                         |
+------------------------------------------------------------------+
| Providers                                                        |
| [flight]  Ryanair         available                              |
| [flight]  Google Flights  available                              |
| [train]   Deutsche Bahn   available                              |
| [train]   Renfe           schedules only (no price)              |
| [bus]     FlixBus         unavailable right now                  |
+--------+--------------+----------------+----------+------+-------+
| Mode   | Provider     | Depart->Arrive | Duration | Stops| Price |
+--------+--------------+----------------+----------+------+-------+
| Flight | Ryanair      | BCN 06:30->MUC | 2h 05m   | 0    | EUR38*|
+--------+--------------+----------------+----------+------+-------+
| Bus    | FlixBus      | ...            | 22h 10m  | 2    | EUR 79|
+--------+--------------+----------------+----------+------+-------+
| Car    | Car          | ZAZ -> MUC     | 15h est. | -    | EUR190|
+--------+--------------+----------------+----------+------+-------+
| Train  | Renfe        | ZAZ -> BCN     | 1h 30m   | 0    | n/a   |
+--------+--------------+----------------+----------+------+-------+
| [ Get recommendation ]                                           |
+------------------------------------------------------------------+
| The cheapest option is the Ryanair flight from Barcelona...      |
+------------------------------------------------------------------+
| Prices checked on 14 Dec 2026 at 18:02                           |
| * Car cost estimated from distance x consumption x fuel price    |
| * Cheapest real-price option                                     |
+------------------------------------------------------------------+
```

---

## 4. Architecture

```mermaid
flowchart LR
    B["Browser<br/>HTML · CSS · JS"] -- "fetch (JSON)<br/>stream (text)" --> API

    subgraph Render["Render free web service"]
        API["FastAPI app<br/>routers · services · providers"]
    end

    API -- "SQLAlchemy<br/>(parametrised)" --> DB[("Neon PostgreSQL<br/>users · searches · options<br/>locations · fuel_prices · cache")]
    API -- "stream=True" --> GROQ["Groq API<br/>(LLM)"]

    API --> RY["Ryanair internal API<br/>(ryanair-py)"]
    API --> GF["Google Flights<br/>(fast-flights)"]
    API --> DBR["v6.db.transport.rest<br/>(Deutsche Bahn)"]
    API --> FX["FlixBus internal API"]
    API --> ORS["openrouteservice<br/>(car distance)"]

    SEED["Seed scripts (run once / weekly)"] --> DB
    SEED -. "downloads" .-> OD["Open data files<br/>OurAirports · trainline-eu/stations<br/>Renfe GTFS · EU Weekly Oil Bulletin"]
```

**How data moves in one search**

1. The browser sends `POST /api/searches` with the form (JSON).
2. FastAPI validates it (Pydantic), saves a `searches` row for the current user.
3. The **search service** expands the origin to nearby airports/stations (radius km, from the `locations` table), then calls every enabled provider **in parallel** (`asyncio.gather`, one timeout per provider, sync libraries run with `asyncio.to_thread`).
4. Each provider first looks in `provider_cache`; on a miss it calls the external source and stores the raw answer.
5. Results are normalised to `TravelOption`, saved in `travel_options`, and the cheapest is picked **in Python** (`min` over options with a real price).
6. The browser shows the table. When the user clicks "Get recommendation", `POST /api/searches/{id}/recommendation` sends the saved options (JSON) to Groq and **streams** the answer back; the full text is saved at the end.

---

## 5. Data sources (all free, no card)

Legend: 🟢 official / open · 🟡 unofficial (reads the operator's internal API; may break) · 💶 returns a price.

| Mode | Source | Type | Price | Used for | To check in the spike (5–7 Dec) |
|---|---|---|---|---|---|
| ✈️ | `ryanair-py` (PyPI) | 🟡 | 💶 | Cheapest Ryanair fares in a date range | Works for `BCN/MAD → MUC/FMM` |
| ✈️ | `fast-flights` (PyPI) | 🟡 | 💶 | Google Flights results, all airlines | Works from Render; EU consent cookies; real result fields |
| 🚆 | `v6.db.transport.rest` | 🟡 | 💶 | DB journeys (`tickets`, `bestprice`) | Price format; does it accept Spanish stations? |
| 🚆 | Renfe GTFS (official) | 🟢 | — | Spanish train schedules | Size fits Neon free plan |
| 🚌 | FlixBus internal JSON API | 🟡 | 💶 | Bus trips Spain ↔ Germany | Copy the request from the browser's Network tab |
| 🚗 | openrouteservice | 🟢 | — | Driving distance & time | Free key, 2 000 routes/day |
| 🚗 | EU Weekly Oil Bulletin (xlsx) | 🟢 | 💶 | Fuel price per EU country | Import script |
| 📍 | OurAirports `airports.csv` | 🟢 public domain | — | Airports with IATA + coordinates | — |
| 📍 | `trainline-eu/stations` | 🟢 ODbL | — | European stations + operator IDs (DB, Renfe, …) | Attribution in the footer |
| 💱 | Frankfurter (ECB rates) | 🟢 | — | Convert GBP/PLN/CHF to EUR (phase 2) | — |
| 🤖 | Groq free plan | 🟢 | — | LLM with streaming | Model name in `GROQ_MODEL` |

**Rules for unofficial sources** 🟡

- Each source lives in its own module and can be switched off with an env var (`PROVIDERS_ENABLED=ryanair,google,db,flixbus,car`).
- If one fails, the search still returns the others and marks that provider as `unavailable` (the user sees it).
- Every answer is cached with `fetched_at`. If a source is down during the defence, we show the last cached price **with its date**.
- We will tell the lecturer in the PDU forum that these sources are unofficial, before the defence.

---

## 6. Data model (C4)

```mermaid
erDiagram
    users ||--o{ searches : "owns"
    searches ||--o{ travel_options : "has"
    locations ||--o{ travel_options : "origin"
    locations ||--o{ travel_options : "destination"
    locations ||--o{ searches : "origin / destination"

    users {
        int id PK
        string email UK
        string password_hash
        datetime created_at
    }
    searches {
        int id PK
        int user_id FK
        int origin_id FK
        int destination_id FK
        date date_from
        date date_to
        int adults
        numeric max_budget_eur "nullable"
        int radius_km
        text recommendation "nullable, saved after streaming"
        datetime created_at
    }
    travel_options {
        int id PK
        int search_id FK
        string mode "flight|train|bus|car"
        string provider
        int origin_id FK
        int destination_id FK
        datetime depart_at
        datetime arrive_at
        int duration_min
        int transfers
        numeric price_eur "nullable = no price"
        bool price_is_computed "true for car"
        string booking_url
        datetime fetched_at
    }
    locations {
        int id PK
        string kind "airport|station|city"
        string name
        string country_code
        float lat
        float lon
        string iata "nullable"
        string uic "nullable"
        string db_id "nullable"
        string renfe_id "nullable"
    }
    fuel_prices {
        int id PK
        string country_code
        string fuel "e95|diesel"
        numeric price_eur_l
        date week
    }
    provider_cache {
        int id PK
        string provider
        string query_key UK
        json response
        datetime fetched_at
    }
```

**Ownership rule:** every query on `searches` and `travel_options` filters by `searches.user_id = current_user.id`. Asking for another user's search returns **404** (not 403, so we do not reveal that it exists).

`locations`, `fuel_prices` and `provider_cache` are shared reference data, not user data.

---

## 7. API (C2)

Base path `/api`. JSON in and out (except the streaming endpoint). Documentation at **`/docs`**.

| Method | Route | Auth | What it does | Success | Errors |
|---|---|---|---|---|---|
| POST | `/api/auth/register` | — | Create account | 201 | 409 email exists · 422 |
| POST | `/api/auth/login` | — | Log in, set session | 200 | 401 |
| POST | `/api/auth/logout` | ✓ | End session | 204 | 401 |
| GET | `/api/auth/me` | ✓ | Current user | 200 | 401 |
| GET | `/api/locations?q=mun&limit=10` | ✓ | Autocomplete airports/stations/cities | 200 | 422 |
| POST | `/api/searches` | ✓ | Create a search and run the providers | 201 | 422 · 502 if **all** providers failed |
| GET | `/api/searches` | ✓ | The user's searches | 200 | 401 |
| GET | `/api/searches/{id}` | ✓ | One search with its options and provider status | 200 | 404 |
| DELETE | `/api/searches/{id}` | ✓ | Delete a search (and its options) | 204 | 404 |
| POST | `/api/searches/{id}/recommendation` | ✓ | **Streams** the AI recommendation (`text/plain`) | 200 (stream) | 404 · 409 no options · 429 · 503 |
| GET | `/api/health` | — | For Render and for waking the service | 200 | — |

**One error format** for every error:

```json
{ "error": { "code": "search_not_found", "message": "Search not found." } }
```

Implemented with exception handlers for `HTTPException`, `RequestValidationError` (422) and our own `ProviderError` / `ModelError`.

**Validation (Pydantic)**

- `email`: valid email, ≤ 254 chars · `password`: 8–128 chars.
- `date_from` ≥ today, `date_to` ≥ `date_from`, window ≤ 7 days (keeps the number of provider calls low).
- `adults` 1–6 · `radius_km` 0–400 · `max_budget_eur` 1–5 000 · location ids must exist.

**Authentication:** we reuse the P2 mechanism (to confirm in the group: HttpOnly session cookie vs. bearer token). Passwords are hashed with **Argon2** (`argon2-cffi`), never stored or logged in clear.

---

## 8. AI feature (C5)

**Where the model is called:** only in `POST /api/searches/{id}/recommendation`.

**Input to the model:** the saved options of that search, as compact JSON (mode, provider, times, duration, transfers, price or `null`, `price_is_computed`), plus the user's budget.

**System prompt rules** (summary):

- Use **only** the options given. Never invent prices, trains or flights.
- If an option has `price: null`, say the price is not available.
- Say which is the cheapest (already computed by Python and passed in), which is the fastest, and the best trade-off.
- Answer in the user's language, at most ~150 words.

**Streaming:** FastAPI `StreamingResponse` with a generator over the Groq stream; the browser reads it with `fetch()` + `response.body.getReader()` and appends each chunk to the text area. When the stream ends, the full text is saved in `searches.recommendation`.

**When it fails (shown to the user, never a crash):**

| Situation | API | What the user sees |
|---|---|---|
| Groq limit reached (429 from Groq) | 429 | "The AI service has reached its free limit. Try again in a minute. Your results are still here." |
| Groq down / timeout | 503 | "The AI recommendation is not available right now." |
| Error in the middle of the stream | stream ends with a marker line | The text so far + "(recommendation interrupted)" |
| Search has no options | 409 | "No options to compare for this search." |

---

## 9. Car cost (computed, not invented)

```
cost_eur = distance_km / 100 × consumption_l_per_100km × fuel_price_eur_per_l
```

- `distance_km`: openrouteservice driving route between the two locations.
- `consumption_l_per_100km`: default 6.5, editable in the form (phase 2).
- `fuel_price_eur_per_l`: average of origin and destination country from the latest EU Weekly Oil Bulletin week in `fuel_prices`.
- Marked in the UI as **computed**. Tolls are not included (said in the UI).

---

## 10. Security (C3, C4, C6)

- Argon2 password hashes · generic "wrong email or password" message on login.
- Ownership check in every route that reads or changes a search (404 for others).
- **No SQL built from strings**: only SQLAlchemy queries with bound parameters.
- **No secret in the repo or in the JS.** All settings from env vars; `.env` is in `.gitignore`; `.env.example` lists the names with empty values.
- The browser never calls Groq, ORS or any provider directly; everything goes through our API.

**Environment variables**

| Name | Example / note |
|---|---|
| `DATABASE_URL` | `sqlite:///./dev.db` locally · Neon URL on Render |
| `SECRET_KEY` | signs the session / token |
| `GROQ_API_KEY` | Groq free plan |
| `GROQ_MODEL` | model id, chosen from Groq's current list |
| `ORS_API_KEY` | openrouteservice |
| `PROVIDERS_ENABLED` | `ryanair,google,db,flixbus,car` |
| `PROVIDER_TIMEOUT_S` | `12` |
| `CACHE_TTL_MIN` | `180` |
| `HTTP_USER_AGENT` | identifies our app to external services |

---

## 11. Code structure (planned)

```
Project-Web/
├── app/
│   ├── main.py              # FastAPI app, routers, error handlers, static files
│   ├── config.py            # settings from env vars
│   ├── db.py                # engine, session
│   ├── models.py            # SQLAlchemy tables (§6)
│   ├── schemas.py           # Pydantic request/response models
│   ├── auth.py              # hashing, login, current_user dependency
│   ├── routers/
│   │   ├── auth.py
│   │   ├── locations.py
│   │   └── searches.py      # includes the streaming recommendation
│   ├── services/
│   │   ├── search.py        # expands nearby locations, runs providers, picks cheapest
│   │   ├── cache.py
│   │   └── llm.py           # Groq call + prompt + error mapping
│   └── providers/
│       ├── base.py          # TravelOption, ProviderError, Provider interface
│       ├── ryanair.py
│       ├── google_flights.py
│       ├── db_rail.py
│       ├── renfe_gtfs.py
│       ├── flixbus.py
│       └── car.py
├── static/                  # index.html, login.html, ..., css/, js/
├── scripts/                 # seed_locations.py, import_fuel_prices.py, import_renfe_gtfs.py
├── tests/                   # (E3 not planned, but basic tests for auth & ownership)
├── .env.example
├── requirements.txt         # pinned versions (unofficial libs change often)
└── README.md
```

**Provider interface** — every source returns the same shape:

```python
@dataclass
class TravelOption:
    mode: str              # "flight" | "train" | "bus" | "car"
    provider: str
    origin_id: int
    destination_id: int
    depart_at: datetime | None
    arrive_at: datetime | None
    duration_min: int | None
    transfers: int | None
    price_eur: float | None    # None = provider gave no price
    price_is_computed: bool
    booking_url: str | None
    fetched_at: datetime

class ProviderError(Exception): ...
```

---

## 12. Deployment (C7)

- **Render** free web service, start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`; env vars set in the Render dashboard.
- **Neon** free PostgreSQL; tables created at start-up (or with Alembic if we have time); seed scripts run once from a laptop against the Neon URL.
- Render sleeps after 15 min: before the defence we open `/api/health` and run one search to warm the cache.

---

## 13. Design decisions (for the report and the defence)

| # | Decision | Alternative rejected | Why |
|---|---|---|---|
| 1 | The **cheapest option is computed in Python**; the LLM only explains it | Ask the LLM to find or compare prices | LLMs invent numbers; a price must be traceable to a source |
| 2 | **Free unofficial provider APIs + cache in the DB** | Official commercial APIs (Booking, Amadeus, Skyscanner, Google QPX) | All need a contract or a card, or were shut down; the brief forbids paid plans |
| 3 | **Local `locations` table** (OurAirports + trainline stations) for autocomplete and nearby search | Geocoding every query with Nominatim | No rate limit (Nominatim: 1 req/s), works offline, gives operator IDs we need for DB/Renfe |
| 4 | Providers called **in parallel with a timeout each**, partial results allowed | Call them one after another and fail if one fails | One slow/broken source must not break the whole search |
| 5 | Streaming with **`StreamingResponse` + `fetch` reader** | WebSockets / SSE library | Simplest thing that works over plain HTTP on Render; seen in class |

---

## 14. Latency and cost (report §6)

- Script `scripts/measure_llm.py`: 20 requests to the recommendation endpoint with a fixed search → **median and 95th percentile** of time to first token and total time.
- Same for a full search (providers), with and without cache.
- Cost if we moved to a paid plan: tokens in/out per request (from Groq's response usage) × the public price per token at the time of the report.

---

## 15. Team and plan

| Member | Owns | Also reviews |
|---|---|---|
| **A** | Auth, models, DB, Neon + Render deployment, error format | Front-end JS |
| **B** | Providers (flights, DB, FlixBus, car), cache, search service | LLM service |
| **C** | Front-end pages, streaming in the browser, accessibility, LLM service | Providers |

Everybody must be able to explain every file (defence rule): we review each other's pull requests.

| Date | Milestone |
|---|---|
| Sat 5 – Mon 7 Dec | **Spike**: each member tests their sources with a real request (§5 last column). Choose the demo routes that really return data. |
| Mon 7 – Wed 9 Dec | Auth + DB + search page + 2 providers + streaming recommendation |
| Wed 9 Dec (lab) | First deploy on Render + Neon |
| **Fri 11 Dec** | **M2**: login + one page working at the public URL |
| Sat 12 – Mon 14 Dec | Remaining providers, failure messages, second test account, slides, rehearsal with a clock |
| **Tue 15 / Wed 16 Dec** | **Defence** |
| By Tue 22 Dec | Latency/cost measurements, report (≤ 8 pages), final code |

---

## 16. Risks and open questions

- 🟡 Unofficial sources can stop working at any time → cache + provider status + choose demo routes after the spike.
- Scraping may go against some operators' terms of use → ask the lecturer in the PDU forum.
- `fast-flights` may be blocked from Render's IP → keep `ryanair-py` as the main flight source.
- DB and Renfe do not sell one ticket Zaragoza → Munich → we show what each provider sells; combined itineraries are out of scope.
- Free limits (Groq, ORS) → clear message in the UI, cache, 7-day window.

## Data attribution

Station data © trainline-eu/stations contributors (ODbL) · Airport data: OurAirports (public domain) · Fuel prices: European Commission, Weekly Oil Bulletin · Routing: openrouteservice / © OpenStreetMap contributors.
