# Project-Web — cheapest door-to-door way to travel between European cities

You tell it where you are, where you want to go and roughly when. It shows the cheapest real ways to get there (flight, bus, car), from your city to your destination city, and how the price changes from one day to another, so you can pick the best day. Prices are shown per person and in total. An AI explains the options; it never computes or invents a price.

First target: **Spain ↔ Germany** (e.g. Zaragoza → Munich).

> **Status: design phase.** This README is the general idea: what the platform will cover and which technologies we will use. What we commit to is in §1. Several technical points can only be decided once we test them (§2), and details will change as we build.

---

## 1. What we will build (committed)

| # | Feature | What the user gets |
|---|---|---|
| 1 | Accounts | Register, log in, log out. Searches are private: another user gets 404 |
| 2 | Search | Origin city, destination city, date window (max 7 days), adults, max budget, radius for nearby airports |
| 3 | Door-to-door price | If a flight leaves from a nearby airport, getting there (and from the arrival airport to the city) is added to the price and the time |
| 4 | Price per person and total | For every option and every part of the trip, with the source of each price (provider, reference fare, computed) |
| 5 | Price per day | A strip of days with the cheapest price of each day, so the user sees at a glance which day is best. **Guaranteed minimum:** bus and car per day, and the best flight fare in the window. The best days are confirmed with an exact price; the others say "from" |
| 6 | Cheapest option | Computed in Python from real prices. Options without a price are listed but never ranked as cheapest |
| 7 | AI recommendation | Streamed on screen. Explains cheapest, fastest and best trade-off using only our data |
| 8 | Honest failures | A provider down is shown as unavailable while the others still answer; clear messages when the AI or a limit fails |
| 9 | Few external calls | Cache and a call budget: about 15–20 calls for a new search, close to 0 for a repeated one |

Providers we start with: **Ryanair** (flights), **FlixBus** (bus), **car** (openrouteservice distance × EU fuel price). How much of features 3, 5 and 9 each provider can cover depends on the tests in §2.

**The test from the brief, mapped to our app**

| Brief test step | In our app |
|---|---|
| Open the public URL, create an account | `/register` page on Render (HTTPS) |
| Use the AI feature (streaming) | Search → "Get recommendation" → text appears token by token |
| Log out, log in again, data is still there | "My searches" lists the saved search, options and recommendation |
| Second account cannot see the data | Second account sees an empty list; `GET /api/searches/{id}` of the first user returns **404** |
| What the user sees when something fails | Too-long input → 422 shown in the form; model down / Groq limit → clear message; a provider down → "FlixBus not available right now" while the others still show |

---

## 2. To validate (tests before deciding)

| # | Question | Decides |
|---|---|---|
| V1 | Does the Ryanair date-range call work from Render, and what does it return? | Whether Ryanair stays as the flight source |
| V2 | Is there a Ryanair price-per-day call (one call per route), and does it accept the number of adults? | How complete the flight part of the price-per-day strip is |
| V3 | How many Ryanair calls in a row before it limits us? | How many days and airports we can ask for |
| V4 | Can we reproduce the FlixBus request (city IDs, price for N adults)? | Whether the bus stays in the first version |
| V5 | How far is a "from" price from the exact price, especially for groups? | How many days we confirm automatically |
| V6 | Does the cheapest from the range call match the cheapest of the daily calls? | Whether the range call alone is enough to find the cheapest |

How to run each test and what each result changes: [docs/validation.md](docs/validation.md).

Open team decisions: one-way only or also return trips · price per person or total by default · session cookie or bearer token. See [docs/decisions.md](docs/decisions.md#open-decisions).

---

## 3. Future (only after the committed scope works)

- Full flight calendar (a price for every day of the window), if V2/V3 allow it.
- Trains: Deutsche Bahn, Renfe (researched; the public DB API we planned is down).
- More flights: Google Flights, Wizz Air. More of Europe.
- Return trips (a grid of outbound × return days).
- Days outside the chosen window ("leave one day earlier").
- Live prices for getting to the nearby airport instead of reference fares.
- Results that appear while providers answer. Map of the route. Usage limits per user.

---

## 4. Technologies

| Layer | Choice | Why |
|---|---|---|
| Back end | Python 3.12 + FastAPI, Pydantic, SQLAlchemy 2, Alembic | Parallel calls to providers, automatic `/docs` |
| Database | PostgreSQL on Neon (SQLite locally) | Free, managed |
| Front end | HTML + CSS + vanilla JS served by FastAPI | No build step; we learn `fetch`, streaming and accessibility ourselves |
| AI | Groq (free plan), streamed | Fast first token, free |
| Auth | Argon2 password hashes + session | Never store passwords in clear |
| Hosting | Render free web service | Free HTTPS URL, deploy from GitHub |
| Data | Ryanair, FlixBus, openrouteservice, EU Weekly Oil Bulletin, OurAirports, trainline-eu/stations | Free, no card ([details](docs/data-sources.md)) |

---

## 5. Documentation

| File | Content |
|---|---|
| [docs/search.md](docs/search.md) | How a search works: nearby airports, door-to-door price, price per person and total, price per day, call budget |
| [docs/validation.md](docs/validation.md) | Pending tests, how to run them and what each result changes |
| [docs/design.md](docs/design.md) | Pages, architecture, data model, API, AI, security, deployment |
| [docs/data-sources.md](docs/data-sources.md) | Every source we researched, for now and for the future |
| [docs/decisions.md](docs/decisions.md) | Decisions taken and decisions still open |

---

## 6. Team and plan

| Member | Owns | Also reviews |
|---|---|---|
| **A** | Auth, database, Neon + Render deployment, error format, car provider, seed data, reference fares | Front end |
| **B** | Ryanair and FlixBus providers, call planner, cache, search service, tests V1–V6 | AI service |
| **C** | Pages, price-per-day strip, streaming in the browser, accessibility, AI service | Providers |

Everybody must be able to explain every file (defence rule): we review each other's pull requests.

| Date | Milestone |
|---|---|
| Sat 5 – Mon 7 Dec | **Spike**: each member tests their sources with a real request ([validation](docs/validation.md)). Choose the demo routes that really return data. |
| Mon 7 – Wed 9 Dec | Auth + DB + search page + 2 providers + streaming recommendation |
| Wed 9 Dec (lab) | First deploy on Render + Neon |
| **Fri 11 Dec** | **M2**: login + one page working at the public URL |
| Sat 12 – Mon 14 Dec | Remaining providers, failure messages, second test account, slides, rehearsal with a clock |
| **Tue 15 / Wed 16 Dec** | **Defence** |
| By Tue 22 Dec | Latency/cost measurements, report (≤ 8 pages), final code |

Order of work inside that plan: cheapest door-to-door option first, then the price-per-day strip, then whatever the tests allow.

---

## 7. Risks

- Ryanair and FlixBus are unofficial sources and can stop working → cache, provider status in the UI, recorded answers for tests.
- Their terms of use may not allow this → asked in the course forum before the defence.
- "From" prices can change or not apply to groups → the cheapest day is always confirmed with an exact price.
- Free limits (Groq, openrouteservice) → clear message in the UI, cache, call budget.

## Data attribution

Station data © trainline-eu/stations contributors (ODbL) · Airport data: OurAirports (public domain) · Fuel prices: European Commission, Weekly Oil Bulletin · Routing: openrouteservice / © OpenStreetMap contributors.
