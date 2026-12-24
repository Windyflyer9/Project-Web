# Design

Back to [README](../README.md) · Search logic: [search.md](search.md) · Tests: [validation.md](validation.md) · Sources: [data-sources.md](data-sources.md) · Decisions: [decisions.md](decisions.md)

This describes the **committed scope** as we see it now. Parts that depend on a test are marked **(V1…V6)** and are explained in [validation.md](validation.md). Expect changes once we start building.

---

## 1. Pages (front end)

Plain HTML + CSS + JavaScript served by FastAPI (`/static`). No framework. All controls are real `<button>`, `<a>`, `<input>`, `<label>` elements, so everything works **with the keyboard**; visible focus styles; errors announced with `aria-live="polite"`.

| Page | URL | Content |
|---|---|---|
| Register | `/register` | email, password (min 8), confirm → `POST /api/auth/register` |
| Log in | `/login` | email, password → `POST /api/auth/login` |
| New search | `/` | origin & destination city (autocomplete from `GET /api/locations`), date from/to, adults, max budget, radius km, modes (checkboxes) |
| Results | `/searches/{id}` | price-per-day strip (click a day to see its options), options sorted by total door-to-door price, cheapest highlighted, price per person and total, provider status row, "Get recommendation" button, streamed text area |
| My searches | `/searches` | the user's past searches (date, route, cheapest total), delete button |

Wireframe of the results page (illustrative numbers):

```text
+-------------------------------------------------------------------------------+
| Project-Web                                     My searches       Log out     |
+-------------------------------------------------------------------------------+
| Zaragoza -> Munich   15-21 Jan 2027   2 adults                                |
| Also considered within 300 km: BCN, MAD (departure) · FMM (arrival)           |
+-------------------------------------------------------------------------------+
| Providers: Ryanair available · FlixBus available (cached 18:02) · Car computed|
+-------------------------------------------------------------------------------+
| Thu 15  Fri 16  [Sat 17]  Sun 18  Mon 19  Tue 20  Wed 21    [per person|total]|
| from     80 €   * 65 €    from    from    from     70 €                       |
|  72 €   (bus)  (flight)   95 €    88 €    71 €   (flight)                     |
| Car: 95 €/pp any day     * cheapest, confirmed     prices from 18:02          |
+------+--------------------------------------+--------+-------+--------+-------+
| Mode | Door to door                         | Date   | Time  | Per pp | Total |
+------+--------------------------------------+--------+-------+--------+-------+
| Fly  | Zaragoza -> BCN  train  ref.  20 €   | 17 Jan | 7h40  |  65 €* | 130 €*|
|      | BCN -> FMM       Ryanair      30 €   |        |       |        |       |
|      | FMM -> Munich    bus    ref.  15 €   |        |       |        |       |
+------+--------------------------------------+--------+-------+--------+-------+
| Bus  | Zaragoza -> Munich  FlixBus          | 16 Jan | 22h10 |  80 €  | 160 € |
+------+--------------------------------------+--------+-------+--------+-------+
| Car  | Zaragoza -> Munich  1 car, fuel      | any    | 15h   |  95 €~ | 190 €~|
+------+--------------------------------------+--------+-------+--------+-------+
| [ Get recommendation ]                                                        |
+-------------------------------------------------------------------------------+
| The cheapest door-to-door option is flying from Barcelona...                  |
+-------------------------------------------------------------------------------+
| Prices checked on 14 Dec 2026 at 18:02                                        |
| * includes reference fares for getting to/from the airport (checked 10 Dec)   |
| ~ computed: distance x consumption x fuel price; tolls and parking not incl.  |
| Flight fare is per person; seats for the whole group are not guaranteed.      |
+-------------------------------------------------------------------------------+
```

---

## 2. Architecture

```mermaid
flowchart LR
    B["Browser<br/>HTML · CSS · JS"] -- "fetch (JSON)<br/>stream (text)" --> API

    subgraph Render["Render free web service"]
        API["FastAPI app<br/>routers · services · providers"]
    end

    API -- "SQLAlchemy<br/>(parametrised)" --> DB[("Neon PostgreSQL<br/>users · searches · options · legs<br/>locations · access_fares · fuel_prices · cache")]
    API -- "stream=True" --> GROQ["Groq API<br/>(LLM)"]

    API --> RY["Ryanair internal API<br/>(ryanair-py)"]
    API --> FX["FlixBus internal API"]
    API --> ORS["openrouteservice<br/>(distance matrix)"]
    API -. "future" .-> P2["Google Flights · DB (db-vendo-client)<br/>Renfe GTFS"]

    SEED["Seed scripts (run once / weekly)"] --> DB
    SEED -. "downloads" .-> OD["Open data files<br/>OurAirports · trainline-eu/stations<br/>EU Weekly Oil Bulletin"]
```

**How data moves in one search**

1. The browser sends `POST /api/searches` with the form (JSON).
2. FastAPI validates it (Pydantic) and saves a `searches` row for the current user.
3. The search service picks the hubs and the **call planner** builds the list of external calls ([search.md §4](search.md#4-call-budget)).
4. Calls not in `provider_cache` run **in parallel** (`asyncio.gather`, a timeout per provider, sync libraries in `asyncio.to_thread`). Each answer is stored in the cache.
5. Results become options with **legs** (access, main, egress), saved in `travel_options` + `option_legs`. Status per provider is saved in `search_providers`.
6. Python sorts by total price, builds the price-per-day strip, confirms the best days with an exact price and marks the cheapest complete option ([search.md §3](search.md#3-price-per-day)). The response (201) has the whole result.
7. "Get recommendation" → `POST /api/searches/{id}/recommendation` sends the saved options to Groq and **streams** the answer; the full text is saved at the end.

---

## 3. Data model

```mermaid
erDiagram
    users ||--o{ searches : "owns"
    searches ||--o{ travel_options : "has"
    searches ||--o{ search_providers : "status per provider"
    travel_options ||--|{ option_legs : "made of"
    locations ||--o{ option_legs : "from / to"
    locations ||--o{ searches : "origin / destination"
    locations ||--o{ access_fares : "from / to"

    users {
        int id PK
        string email UK
        string password_hash
        datetime created_at
    }
    searches {
        int id PK
        int user_id FK
        int origin_id FK "city"
        int destination_id FK "city"
        date date_from
        date date_to
        int adults
        numeric max_budget_eur "nullable"
        int radius_km
        int external_calls "for the report"
        text recommendation "nullable, saved after streaming"
        datetime created_at
    }
    search_providers {
        int id PK
        int search_id FK
        string provider
        string status "available|unavailable|no_results|partial|cached"
        string message "nullable"
        int calls
        int duration_ms
    }
    travel_options {
        int id PK
        int search_id FK
        string mode "flight|bus|car (main leg)"
        string provider "main leg"
        date travel_date "nullable for car"
        int door_to_door_min
        numeric price_total_eur "nullable"
        numeric price_per_person_eur "nullable"
        string price_level "from|exact"
        bool price_complete
        bool price_is_estimated
        string booking_url
    }
    option_legs {
        int id PK
        int option_id FK
        int seq "1, 2, 3"
        string kind "access|main|egress"
        string mode "flight|bus|train|car"
        string provider
        int from_id FK
        int to_id FK
        datetime depart_at "nullable"
        datetime arrive_at "nullable"
        int duration_min
        int transfers "nullable"
        numeric price_eur "as the source gives it"
        string price_basis "per_person|per_booking|per_vehicle"
        string price_source "provider|reference|computed|none"
        string price_level "from|exact"
        numeric price_total_eur "nullable"
        numeric price_per_person_eur "nullable"
        datetime fetched_at
    }
    locations {
        int id PK
        string kind "airport|station|city"
        string name
        string city
        string country_code
        float lat
        float lon
        string airport_size "large|medium|small, nullable"
        string iata "nullable"
        string flixbus_city_id "nullable"
    }
    access_fares {
        int id PK
        int from_id FK
        int to_id FK
        string mode "train|bus"
        numeric price_eur_pp
        string source_url
        date checked_on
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

**Ownership rule:** every query on `searches`, `search_providers`, `travel_options` and `option_legs` goes through `searches.user_id = current_user.id`. Asking for another user's search returns **404** (not 403, so we do not reveal that it exists).

`locations`, `access_fares`, `fuel_prices` and `provider_cache` are shared reference data, not user data.

---

## 4. API

Base path `/api`. JSON in and out (except the streaming endpoint). Documentation at **`/docs`**.

| Method | Route | Auth | What it does | Success | Errors |
|---|---|---|---|---|---|
| POST | `/api/auth/register` | — | Create account | 201 | 409 email exists · 422 |
| POST | `/api/auth/login` | — | Log in, set session | 200 | 401 |
| POST | `/api/auth/logout` | — | End session (idempotent: also 204 without a session) | 204 | — |
| GET | `/api/auth/me` | ✓ | Current user | 200 | 401 |
| GET | `/api/locations?q=mun&limit=10` | ✓ | Autocomplete cities | 200 | 422 |
| POST | `/api/searches` | ✓ | Create a search, run the planner and the providers | 201 | 422 · 502 if **all** providers failed |
| GET | `/api/searches` | ✓ | The user's searches | 200 | 401 |
| GET | `/api/searches/{id}` | ✓ | One search with its price-per-day strip, options, legs and provider status | 200 | 404 |
| GET | `/api/searches/{id}/days/{date}` | ✓ | Options of one day with exact prices (asks the providers if needed) | 200 | 404 · 422 date outside the window |
| DELETE | `/api/searches/{id}` | ✓ | Delete a search (and its options) | 204 | 404 |
| POST | `/api/searches/{id}/recommendation` | ✓ | **Streams** the AI recommendation (`text/plain`) | 200 (stream) | 404 · 409 no options · 429 · 503 |
| GET | `/api/health` | — | For Render and for waking the service | 200 | — |

**One error format** for every error:

```json
{ "error": { "code": "search_not_found", "message": "Search not found." } }
```

Implemented in `app/errors.py` with exception handlers for `HTTPException` (including 404/405 for unknown routes), `RequestValidationError` (422, code `validation_error`, the message names each field), our own `AppError` base class and any unhandled exception (500, code `internal_error`, details only in the server log). Expected errors subclass `AppError` with a fixed status, code and message; `ProviderError` / `ModelError` will too. Codes so far: `email_taken` (409), `wrong_credentials` (401), `not_logged_in` (401), `validation_error` (422), `not_found` (404), `method_not_allowed` (405), `internal_error` (500).

**Shape of the price-per-day strip in the response** (illustrative numbers):

```json
"days": [
  { "date": "2027-01-15", "price_per_person_eur": 72.0, "price_total_eur": 144.0, "price_level": "from",  "mode": "flight" },
  { "date": "2027-01-17", "price_per_person_eur": 65.0, "price_total_eur": 130.0, "price_level": "exact", "mode": "flight", "cheapest": true }
]
```

**Shape of one option in the response** (illustrative numbers):

```json
{
  "mode": "flight",
  "provider": "ryanair",
  "travel_date": "2027-01-17",
  "door_to_door_min": 460,
  "price_total_eur": 130.0,
  "price_per_person_eur": 65.0,
  "price_level": "exact",
  "price_complete": true,
  "price_is_estimated": true,
  "legs": [
    { "kind": "access", "from": "Zaragoza", "to": "BCN", "mode": "train",
      "price_per_person_eur": 20.0, "price_total_eur": 40.0, "price_source": "reference" },
    { "kind": "main", "from": "BCN", "to": "FMM", "mode": "flight", "provider": "ryanair",
      "price_per_person_eur": 30.0, "price_total_eur": 60.0, "price_source": "provider" },
    { "kind": "egress", "from": "FMM", "to": "Munich", "mode": "bus",
      "price_per_person_eur": 15.0, "price_total_eur": 30.0, "price_source": "reference" }
  ]
}
```

**Validation (Pydantic)**

- `email`: valid email, ≤ 254 chars · `password`: 8–128 chars.
- `date_from` ≥ today, `date_to` ≥ `date_from`, window ≤ 7 days.
- `adults` 1–6 · `radius_km` 0–400 (applies to both ends) · `max_budget_eur` 1–5 000 (compared with the **total**) · location ids must exist and be cities.

**Authentication:** a signed session cookie holding the user id (HttpOnly, SameSite=Lax, Secure in production); see decision 16 in [decisions.md](decisions.md). Passwords are hashed with **Argon2** (`argon2-cffi`), never stored or logged in clear.

---

## 5. AI feature

**Where the model is called:** only in `POST /api/searches/{id}/recommendation`.

**Input to the model:** the saved options of that search as compact JSON: legs, door-to-door time, `price_per_person_eur`, `price_total_eur`, `price_source` and `price_level` of each leg, the price-per-day strip, which option and which day are the cheapest (computed by Python), number of adults and budget.

**System prompt rules** (summary):

- Use **only** the options given. Never invent prices, trains or flights, and never do arithmetic on prices: every number is already in the input.
- Give both the price per person and the total.
- If a leg is a reference fare or computed, say it is an estimate. A "from" price is not a final price.
- Say which day is cheapest (as given) and how much the user saves compared with the other days.
- If an option has no price, say the price is not available.
- Say which is the cheapest (as given), which is the fastest, and the best trade-off.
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

## 6. Car cost (computed, not invented)

```
fuel_eur_per_car = distance_km / 100 × consumption_l_per_100km × fuel_price_eur_per_l
vehicles         = ceil(adults / CAR_SEATS)
price_total_eur  = fuel_eur_per_car × vehicles
price_per_person = price_total_eur / adults
```

- `distance_km`: from the openrouteservice matrix (one call for the main car option and every access/egress leg computed by car).
- `consumption_l_per_100km`: default 6.5 (editable in the form in the future).
- `fuel_price_eur_per_l`: average of origin and destination country from the latest week in `fuel_prices`.
- Marked in the UI as **computed**. Tolls and parking are not included (said in the UI).

---

## 7. Security

- Argon2 password hashes · generic "wrong email or password" message on login.
- Ownership check in every route that reads or changes a search (404 for others).
- **No SQL built from strings**: only SQLAlchemy queries with bound parameters.
- **No secret in the repo or in the JS.** All settings from env vars; `.env` is in `.gitignore`; `.env.example` lists the names with empty values.
- The browser never calls Groq, ORS or any provider directly; everything goes through our API.

**Environment variables**

| Name | Example / note |
|---|---|
| `DATABASE_URL` | `sqlite:///./dev.db` locally · Neon URL on Render |
| `SESSION_SECRET` | signs the session cookie |
| `ENV` | `development` locally · `production` on Render |
| `GROQ_API_KEY` | Groq free plan |
| `GROQ_MODEL` | model id, chosen from Groq's current list |
| `ORS_API_KEY` | openrouteservice |
| `PROVIDERS_ENABLED` | `ryanair,flixbus,car` |
| `PROVIDER_TIMEOUT_S` | `12` |
| `PROVIDER_CONCURRENCY` | `2` (parallel calls per provider) |
| `MAX_CALLS_PER_SEARCH` | `25` |
| `MAX_HUBS_ORIGIN` | `4` (final value after V3) |
| `CONFIRM_TOP_DAYS` | `3` (final value after V5) |
| `CAR_SEATS` | `5` |
| `AIRPORT_BUFFER_MIN` / `STATION_BUFFER_MIN` | `120` / `20` |
| `CACHE_TTL_FARES_MIN` | `180` |
| `CACHE_TTL_ROUTES_DAYS` | `30` |
| `HTTP_USER_AGENT` | identifies our app to external services |

---

## 8. Code structure (planned)

```
Project-Web/
├── app/
│   ├── main.py              # FastAPI app, routers, error handlers, static files
│   ├── config.py            # settings from env vars
│   ├── db.py                # engine, session
│   ├── models.py            # SQLAlchemy tables (§3)
│   ├── schemas.py           # Pydantic request/response models
│   ├── auth.py              # hashing, login, current_user dependency
│   ├── routers/
│   │   ├── auth.py
│   │   ├── locations.py
│   │   └── searches.py      # includes the streaming recommendation
│   ├── services/
│   │   ├── hubs.py          # candidate airports at both ends
│   │   ├── planner.py       # builds the list of calls, applies cache and call budget
│   │   ├── legs.py          # access/egress legs, price per person and total
│   │   ├── days.py          # price-per-day strip, confirmation of the best days
│   │   ├── search.py        # runs the plan, builds options, picks cheapest
│   │   ├── cache.py
│   │   └── llm.py           # Groq call + prompt + error mapping
│   └── providers/
│       ├── base.py          # Leg, TravelOption, ProviderError, Provider interface
│       ├── ryanair.py
│       ├── flixbus.py
│       └── car.py           # ORS matrix + fuel formula
├── static/                  # index.html, login.html, ..., css/, js/
├── scripts/                 # seed_locations.py, import_fuel_prices.py, load_access_fares.py, measure_llm.py
├── data/access_fares.csv    # reference fares with source_url and checked_on
├── tests/
│   └── fixtures/            # recorded provider answers (tests and last-resort demo)
├── alembic/
├── docs/
├── .env.example
├── requirements.txt         # pinned versions (unofficial libs change often)
└── README.md
```

**Provider interface:** every source returns the same shape.

```python
@dataclass
class Leg:
    kind: str                  # "access" | "main" | "egress"
    mode: str                  # "flight" | "bus" | "train" | "car"
    provider: str
    from_id: int
    to_id: int
    depart_at: datetime | None
    arrive_at: datetime | None
    duration_min: int | None
    transfers: int | None
    price_eur: float | None    # as the source gives it; None = no price
    price_basis: str           # "per_person" | "per_booking" | "per_vehicle"
    price_source: str          # "provider" | "reference" | "computed" | "none"
    price_level: str           # "from" | "exact"
    fetched_at: datetime

    def total(self, adults: int, vehicles: int) -> float | None: ...
    def per_person(self, adults: int, vehicles: int) -> float | None: ...

@dataclass
class TravelOption:
    legs: list[Leg]
    booking_url: str | None
    # price_total_eur, price_per_person_eur, price_complete, price_is_estimated
    # and door_to_door_min are computed from the legs (search.md §2)

class ProviderError(Exception): ...
```

---

## 9. Deployment

- **Render** free web service configured in the dashboard, start command `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips "*"`; `DATABASE_URL` set in the Render dashboard only. Steps in [deploy.md](deploy.md).
- **Neon** free PostgreSQL; schema with Alembic; seed scripts run once from a laptop against the Neon URL.
- Render sleeps after 15 min: before the defence we open `/api/health` and run the demo searches to warm the cache.

---

## 10. Latency and cost (for the report)

- `scripts/measure_llm.py`: 20 requests to the recommendation endpoint with a fixed search → **median and 95th percentile** of time to first token and total time.
- Same for a full search, with and without cache, plus the number of external calls (`searches.external_calls`, `search_providers.duration_ms`).
- Cost if we moved to a paid plan: tokens in/out per request (from Groq's response usage) × the public price per token at the time of the report.
