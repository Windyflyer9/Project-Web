# Data sources

Back to [README](../README.md) · Search logic: [search.md](search.md) · Tests: [validation.md](validation.md) · Design: [design.md](design.md)

All sources are free and need no card. **Type:** *official/open* = documented API or open data; *unofficial* = reads the operator's internal API, may break without notice.

---

## 1. Sources

### Committed (first version)

| Mode | Source | Type | Price | Used for |
|---|---|---|---|---|
| Flight | `ryanair-py` (PyPI) and Ryanair fare calendar | unofficial | yes, per person | Cheapest fare per route for a date range (V1) and per day (V2) |
| Bus | FlixBus internal JSON API | unofficial | yes, per booking | Bus trips Spain ↔ Germany, one call per day (V4) |
| Car | openrouteservice (matrix endpoint) | official, free key | — | Driving distance and time for the car option and access/egress legs by car |
| Car | EU Weekly Oil Bulletin (xlsx) | official, open | yes | Fuel price per EU country, imported weekly |
| Access/egress | Our `access_fares` table | reference, checked by hand | yes, per person | Getting to/from a nearby airport; each row has `source_url` and `checked_on` |
| Places | OurAirports `airports.csv` | open, public domain | — | Airports with IATA, size and coordinates |
| Places | `trainline-eu/stations` | open, ODbL | — | Cities and stations, operator IDs |
| AI | Groq free plan | official | — | LLM with streaming (`GROQ_MODEL`) |

### Future (researched, not in the first version)

| Mode | Source | Type | Price | Note |
|---|---|---|---|---|
| Flight | `fast-flights` (Google Flights) | unofficial | yes | May be blocked from Render's IP; EU consent cookies |
| Flight | Wizz Air (`Flywizz`) | unofficial | yes | More of Europe |
| Train | Deutsche Bahn via `db-vendo-client` | unofficial | yes | See §3: the public `v6.db.transport.rest` is down |
| Train | Renfe GTFS | official, open | no | Schedules only; check that it fits the Neon free plan |
| Train | NS (Netherlands) | official API | yes | More of Europe |
| Train | SBB (Switzerland), OJP Fare beta | official API | yes | More of Europe |
| Train/bus | Transitous | open | no | Schedules for the rest of Europe |
| Money | Frankfurter (ECB rates) | open | — | Convert GBP/PLN/CHF to EUR |

---

## 2. Tests

The tests that decide how we use each source (and their results) are in [validation.md](validation.md).

---

## 3. Deutsche Bahn: why it moved to the future list

The public instance `v6.db.transport.rest` (the source we had planned) states that it is unavailable because DB shut off the old HAFAS API. The replacement, `db-vendo-client`:

- is a Node.js library, so we would have to run it as a separate service (Docker);
- has a much lower rate limit, according to its maintainers;
- says that, strictly speaking, permission is needed to use it with DB's APIs.

That is too much risk and work for the first version. Trains come back if there is time.

---

## 4. Rules for unofficial sources

- Each source lives in its own module and can be switched off with an env var (`PROVIDERS_ENABLED=ryanair,flixbus,car`).
- If one fails, the search still returns the others and marks that provider as `unavailable` (the user sees it).
- Every answer is cached with `fetched_at`. If a source is down during the defence, we show the last cached price **with its date**.
- Real answers recorded during the spike are kept in `tests/fixtures/` for tests that do not depend on the network.
- We identify ourselves with `HTTP_USER_AGENT` and stay within the call budget ([search.md §4](search.md#4-call-budget)).
- We tell the lecturer in the PDU forum that these sources are unofficial, before the defence.

---

## Data attribution

Station data © trainline-eu/stations contributors (ODbL) · Airport data: OurAirports (public domain) · Fuel prices: European Commission, Weekly Oil Bulletin · Routing: openrouteservice / © OpenStreetMap contributors.
