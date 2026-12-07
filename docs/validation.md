# Validation: tests before deciding

Back to [README](../README.md) · Search logic: [search.md](search.md) · Sources: [data-sources.md](data-sources.md)

Some parts of the design depend on unofficial sources that we cannot know until we try them. Each test below has a question, how to run it, who owns it, and what we do with each result. Fill in **Result** and **Date** when the test is done, and update [decisions.md](decisions.md) if it closes an open decision.

Rules for every test:

- Run it from a laptop **and** from Render (some sources block cloud IPs).
- Save the real answers in `tests/fixtures/` (they become our offline test data).
- Write down the numbers (calls, time, prices), not just "works".

---

## Summary

| # | Question | Owner | Result | Date |
|---|---|---|---|---|
| V1 | Ryanair date-range call from Render | B | | |
| V2 | Ryanair price-per-day call | B | | |
| V3 | Ryanair rate limit | B | | |
| V4 | FlixBus request | B | | |
| V5 | "From" vs exact price | B + C | | |
| V6 | Range cheapest vs daily cheapest | B | | |
| — | openrouteservice matrix, free limits | A | | |
| — | EU Weekly Oil Bulletin import | A | | |
| — | OurAirports + trainline stations seed | A | | |
| — | Groq streaming, model id, time to first token | C | | |
| — | `v6.db.transport.rest` (Deutsche Bahn) | B | **Down**: the public instance says the DB API behind it has been shut off | 7 Dec |

---

## V1 — Ryanair date-range call

- **Question:** does `ryanair-py` return the cheapest fare per route for a date range, from `BCN/MAD/ZAZ` to Germany, when called from Render?
- **How:** one call per origin airport for 15–21 Jan; write down the fields returned (price, currency, flight time, per person or not) and the response time.
- **If yes →** Ryanair is our flight source; discovery works as in [search.md §4.2](search.md#42-what-each-provider-needs).
- **If it fails only from Render →** fetch from a laptop for the demo routes and rely on cache + fixtures; look at `fast-flights` as a second source.
- **If it fails everywhere →** flights move to the future list; the strip keeps bus and car.

## V2 — Ryanair price-per-day call

- **Question:** can we get the cheapest fare **for each day** of a route with one call (the fare calendar the Ryanair website shows)? Does it accept the number of adults?
- **How:** check whether `ryanair-py` exposes it; if not, look at the request the Ryanair website makes in the browser's Network tab and try to reproduce it.
- **If yes →** full flight calendar for the 3–4 best routes (one call each). If it covers a whole month, days outside the window come almost for free (future).
- **If it accepts adults →** the "from" problem for groups mostly disappears (fewer days to confirm in V5).
- **If no →** daily calls only for the 2 best routes (V3 decides if that is affordable); otherwise the strip shows the guaranteed minimum.

## V3 — Ryanair rate limit

- **Question:** how many calls in a row can we make (from Render) before Ryanair answers 429 or blocks us, and for how long?
- **How:** a small script that makes calls with 0.5 s, 1 s and 2 s between them and stops at the first error. Do not repeat it many times.
- **Decides:** `MAX_HUBS_ORIGIN`, whether daily calls are affordable if V2 fails, `PROVIDER_CONCURRENCY` for Ryanair.

## V4 — FlixBus request

- **Question:** can we reproduce the search the FlixBus website makes (city IDs for Zaragoza and Munich, a date, N adults) and get prices?
- **How:** copy the request from the browser's Network tab, reproduce it with `httpx`, then from Render.
- **If yes →** bus per day is part of the guaranteed strip.
- **If no →** bus moves to the future list; the guaranteed strip is car per day + the best flight fare.

## V5 — "From" vs exact price

- **Question:** how far is the "from" price of a day from the exact price for 1, 2 and 4 adults?
- **How:** for 3 routes and 7 days, compare the per-day fare with the exact fare for each group size.
- **Decides:** `CONFIRM_TOP_DAYS` (how many days we confirm automatically) and the threshold for "same colour" prices.

## V6 — Range cheapest vs daily cheapest

- **Question:** is the cheapest fare from the range call the same as the minimum of the 7 daily calls?
- **How:** for 3–5 routes, run both and compare.
- **If they match →** the range call is enough to find the cheapest; this also measures what the call budget loses (good figure for the report).
- **If they do not →** we need the per-day data (V2/V3) to find the cheapest, not just to show the strip.

---

## Reference fares to collect

For `data/access_fares.csv`, with the operator page and the date checked: Zaragoza ↔ Barcelona, Zaragoza ↔ Madrid, Memmingen ↔ Munich, plus any other hub our demo routes use after V1.
