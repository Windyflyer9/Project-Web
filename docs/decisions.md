# Design decisions

For the report and the defence. Back to [README](../README.md) · Tests: [validation.md](validation.md)

## Decisions taken

| # | Decision | Alternative rejected | Why |
|---|---|---|---|
| 1 | The **cheapest option is computed in Python**; the LLM only explains it | Ask the LLM to find or compare prices | LLMs invent numbers; a price must be traceable to a source |
| 2 | **Free unofficial provider APIs + cache in the DB** | Official commercial APIs (Booking, Amadeus, Skyscanner, Google QPX) | All need a contract or a card, or were shut down; the brief forbids paid plans |
| 3 | **Local `locations` table** (OurAirports + trainline stations) for autocomplete and nearby airports | Geocoding every query with Nominatim | No rate limit (Nominatim: 1 req/s), works offline, gives operator IDs |
| 4 | Providers called **in parallel with a timeout each**, partial results allowed | Call them one after another and fail if one fails | One slow or broken source must not break the whole search |
| 5 | Streaming with **`StreamingResponse` + `fetch` reader** | WebSockets / SSE library | Simplest thing that works over plain HTTP on Render; seen in class |
| 6 | **Door-to-door price**: access and egress legs added to options that use a nearby airport | Show the flight price alone | A 30 € flight from Barcelona is not cheaper for someone in Zaragoza if getting to Barcelona costs 20 €; the comparison must be fair |
| 7 | Access/egress priced with **reference fares** (checked by hand, with source and date), car estimate as fallback | Live price for every access leg | Live prices would add calls and another unofficial source; reference fares are traceable. Live prices are future work |
| 8 | An option is a **list of legs**, each with `price_basis` and `price_source`; totals are computed from the legs | One price per option | Shows price per person and total correctly for every mode (per person, per booking, per vehicle) and says which parts are estimates |
| 9 | **Call planner with a hard budget** (range calls, one ORS matrix, limited origin airports, cache first) | Every airport × every day × every provider | ~15–20 calls instead of ~126 for the example route; less rate limiting (which would lose the whole provider), faster searches |
| 10 | **Synchronous search** (worst case ≈ one provider timeout) | Background job + polling, or streaming results | Simpler to build and test in the time we have; the call budget keeps it fast. Progressive results are future work |
| 11 | Deutsche Bahn and Renfe moved to **future** | Keep them in the first version | The public DB API we planned is down; the replacement needs its own service and permission; Renfe has no prices |
| 12 | **Price per day is committed**, with a guaranteed minimum (bus and car per day + best flight fare of the window) | Leave it as optional | Users plan with a range of dates; seeing which day is cheaper is the fastest way to decide. The full flight calendar depends on V2/V3 |
| 13 | **Two price levels: "from" and exact**; the cheapest mark only on a confirmed day | Show "from" prices as if they were final | A "from" fare is for one seat and can be old; for groups the order of two days can flip |
| 14 | **Build order:** cheapest door-to-door option first, then the price-per-day strip, then what the tests allow | Build the full calendar from the start | Every later step reuses the first; we always have something working |
| 15 | Origin airports **ranked by Ryanair service**, no limit on arrival airports for flights | Rank by airport size; fixed limit at both ends | Size pushes out small low-cost airports (Girona, Reus); arrival airports cost no extra call |
| 16 | **Signed session cookie** (Starlette `SessionMiddleware`, `itsdangerous`, signed with `SESSION_SECRET`; HttpOnly, SameSite=Lax, Secure in production, 14 days) holding only the user id | Sessions table in the database (cookie holds a random session id) · bearer token in JS | No extra table, migration or DB query per request; works with `fetch` streaming and keeps the token out of JavaScript. Trade-off: a stolen cookie stays valid until it expires and logout cannot revoke it server-side; changing `SESSION_SECRET` logs everyone out. Move to a sessions table if we need "log out everywhere" |

## Open decisions

| Decision | Options | What decides it | Status |
|---|---|---|---|
| Flight data per day | A: best fare in the window only · B: daily calls for every route · C: daily detail when the user clicks a day · D: daily calls for the 2 best routes · E: Ryanair fare calendar (one call per route) | V2 and V3 in [validation.md](validation.md). Current lean: E if it works, otherwise C/D. A is the guaranteed minimum | Open |
| How many days we confirm automatically | 2, 3 or more | V5 | Open (default 3) |
| One-way only or also return trips | One-way (simpler) · return (a grid of outbound × return days) | Team | Open (lean: one-way first, return in the future) |
| Price per person or total by default | Per person · total · remember the user's choice | Team | Open (both are always available with a switch) |
