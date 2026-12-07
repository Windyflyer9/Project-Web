# Search: door-to-door price, price per day and call budget

Back to [README](../README.md) · Tests: [validation.md](validation.md) · Design: [design.md](design.md)

This is the core logic of the app. Everything here runs in Python; the LLM never takes part. It is our current design: points marked **(V1…V6)** depend on a test in [validation.md](validation.md) and may change.

Example used in this file: **Zaragoza → Munich, 15–21 Jan 2027, 2 adults, radius 300 km.**

---

## 1. Nearby airports (hubs)

A search has an origin **city** and a destination **city**. For each end we build a short list of places to leave from / arrive at.

| End | List | Example |
|---|---|---|
| Origin | the user's city + up to `MAX_HUBS_ORIGIN` (default **4**) airports within `radius_km` | Zaragoza, BCN, MAD, Girona, Reus |
| Destination | the user's city + **every** airport within `radius_km` for flights | Munich (MUC), Memmingen (FMM), Nuremberg (NUE) |

- Origin airports are ranked by **"Ryanair flies from here to the destination country"** first, then by distance. Ranking by airport size would push out small low-cost airports (Girona, Reus), which are often the cheapest.
- At the destination there is no limit for flights: the Ryanair call already asks for the whole destination country, so extra arrival airports cost no extra call.
- Airports **of the city itself** (ZAZ for Zaragoza, MUC for Munich) are not hubs: they have no access leg.

---

## 2. An option is a list of legs

```
access leg            main leg                  egress leg
Zaragoza ──────► BCN ════════════════► FMM ──────► Munich
(reference fare)      (Ryanair, real price)      (reference fare)
```

- **Main leg:** what a provider sells (flight, bus) or what we compute (car).
- **Access leg:** user's city → departure hub. Only if the hub is not in the user's city.
- **Egress leg:** arrival hub → destination city. Only if the hub is not in the destination city.

### 2.1 Where the access/egress price comes from

In this order:

1. **Reference fare** (`access_fares` table): a fare we checked by hand on the operator's website, stored with `source_url` and `checked_on`. Filled for the hubs of our demo routes. The UI shows "reference fare, checked on 10 Dec 2026".
2. **Computed by car** if there is no reference fare: same formula as the car option, with the distance from the openrouteservice matrix. The UI shows "estimated by car, fuel only".
3. If neither is possible → the leg has no price, the option shows "price not available" and is **not ranked** as cheapest.

Future: live prices for the access leg (FlixBus already sells Zaragoza → Barcelona).

### 2.2 Time

```
door_to_door_min = access_min + buffer + main_min + egress_min
buffer = AIRPORT_BUFFER_MIN (120) for a flight, STATION_BUFFER_MIN (20) otherwise
```

We do not check that a specific train arrives before the flight (out of scope); the UI says "check your connection".

### 2.3 Price per person and total

Every leg stores what the source gave **and how it is counted**:

| `price_basis` | Example | `price_total_eur` | `price_per_person_eur` |
|---|---|---|---|
| `per_person` | Ryanair fare, reference train fare | `price × adults` | `price` |
| `per_booking` | FlixBus answer for N adults | `price` | `price / adults` |
| `per_vehicle` | car (fuel) | `price × vehicles` | `total / adults` |

`vehicles = ceil(adults / CAR_SEATS)` with `CAR_SEATS = 5`. This is what makes the car interesting for groups.

```
option.price_total_eur      = Σ leg.price_total_eur
option.price_per_person_eur = option.price_total_eur / adults
option.price_complete       = every leg has a price
option.price_is_estimated   = any leg has price_source in {reference, computed}
```

Ranking: by `price_total_eur`, only options with `price_complete = true`. Both prices are always shown.

### 2.4 Example (illustrative numbers, not real prices)

| Option | Access | Main | Egress | Per person | Total (2 adults) |
|---|---|---|---|---|---|
| Fly from BCN | Zaragoza → BCN, train, ref. 20 €/pp | BCN → FMM, Ryanair 30 €/pp | FMM → Munich, bus, ref. 15 €/pp | **65 €** | **130 €** |
| Bus direct | — | Zaragoza → Munich, FlixBus 160 € for 2 | — | 80 € | 160 € |
| Car | — | 1 car, fuel 190 € | — | 95 € | 190 € |

Without access/egress legs, "Ryanair 30 €" would have looked like the cheapest by far.

---

## 3. Price per day

The user usually has a range of dates, not a fixed day, and leaving one day earlier or later can change the price a lot. The results page starts with a strip of days showing the cheapest door-to-door price of each day.

```text
 Thu 15   Fri 16   Sat 17   Sun 18   Mon 19   Tue 20   Wed 21
 from      80 €    ★ 65 €   from     from     from      70 €
 72 €     (bus)    (flight)  95 €     88 €     71 €    (flight)
                   exact                               exact
 Car: 95 €/pp any day
```

### 3.1 Two levels of price

| Level | Where it comes from | Shown as |
|---|---|---|
| **"From"** (indicative) | Cheapest fare known for that day, from cache, for one seat | Price with "from", dashed border |
| **Exact** | Asked for that day with the real number of adults | Price without "from", solid border |

Clicking a day fills the table below with the options of that day (1–2 extra calls if they are not exact yet).

### 3.2 What "from" means and when the order can flip

A "from" flight price is the lowest fare we know for that day: for **one seat**, for the cheapest flight of the day at any hour, without luggage, at the time we asked. The exact price can only be **equal or higher**, never lower. The order of two days can flip when:

- the group is larger than the seats left at the lowest fare (the next passengers pay the next fare);
- the cached price is old and the fare has changed;
- the two prices are very close.

So:

- The **2–3 cheapest days are confirmed automatically** with an exact price (`CONFIRM_TOP_DAYS`, default 3; final value after V5).
- The **★ cheapest mark only goes on a confirmed day.** If confirming a day makes it more expensive, the strip is re-ranked.
- Prices within ~5 % of each other get the same colour, so we do not pretend a precision we do not have.
- The time of the prices is shown ("prices from 18:02"). "From" prices expire after `CACHE_TTL_FARES_MIN`.
- The colour is never the only signal: the price is always written, and each day is a `<button>`.

### 3.3 What each provider gives per day

| Provider | Per day | Guaranteed |
|---|---|---|
| FlixBus | Exact price per day (one call per day, with N adults) | Yes (if V4 passes) |
| Car | Same price every day | Yes |
| Access/egress reference fares | Same price every day (does not capture daily changes) | Yes |
| Ryanair | **Minimum:** best fare in the window, shown on its day. **Full:** a "from" price for every day (V2), or daily calls for the 2 best routes (V3) | Minimum yes, full depends on V2/V3 |

The **guaranteed minimum** of the strip is: bus and car for every day, plus the best flight fare of the window on its day.

---

## 4. Call budget

### 4.1 The naive version

Every hub pair × every day × every provider: `{ZAZ, BCN, MAD} × {MUC, FMM} × 7 days × 3 providers = 126 calls`. With unofficial APIs, that gets us rate-limited (and then we lose the whole provider), and makes every search slow.

### 4.2 What each provider needs

| Provider | Calls for one search | Why |
|---|---|---|
| **Ryanair, discovery** | 1 per origin airport (whole window, destination country) | Tells which routes exist and the cheapest fare of each in the window **(V1, V6)** |
| **Ryanair, per day** | 1 per route for the best 3–4 routes (V2), or 7 per route for the best 2 routes (if V2 fails) | Fills the price-per-day strip |
| **Ryanair, confirmation** | 1 per confirmed day (2–3) | Exact price for the real number of adults |
| **FlixBus** | 1 per day, user's city → destination city | Bus is the "no detour" baseline |
| **openrouteservice** | 1 matrix call for every car distance | Road distances do not change; cached 30 days |

For the example: about **15–20 calls** on a cold cache, close to **0** when repeating the route within the cache time, plus 1–2 for each day the user opens.

### 4.3 What we lose, and why we accept it

| We lose | Why we accept it | How we get it back |
|---|---|---|
| Every Ryanair flight of every day (only the cheapest per day or per window) | The goal is the cheapest; the price-per-day strip shows the differences between days | Clicking a day asks for that day's flights |
| Airports beyond `MAX_HUBS_ORIGIN` | Ranked by Ryanair service, so the useful ones come first; each extra one costs 1 call | Raise the limit after V3 |
| Buses from nearby airports | Rarely cheaper once the access leg is added | Future |
| Last days of the window if a search exceeds `MAX_CALLS_PER_SEARCH` | Only for very large radii; the provider is marked "partial" | — |

Measuring this is part of V6: on a few routes, compare the cheapest found with our budget against the cheapest found with every call.

### 4.4 Rules of the planner

1. Build the list of calls from §4.2.
2. Remove those already in `provider_cache` and still fresh.
3. If more than `MAX_CALLS_PER_SEARCH` (default **25**) remain, drop the lowest priority ones first (farthest hub, then days farthest from the cheapest one) and mark the provider as `partial`.
4. Run the rest in parallel, at most `PROVIDER_CONCURRENCY` (default **2**) at a time per provider, each with `PROVIDER_TIMEOUT_S` (12 s). Timeouts are also set **inside** the HTTP client, because `asyncio.wait_for` on `to_thread` stops waiting but does not stop the thread.
5. Save how many calls were made and how long each provider took (`search_providers`), for the report.

### 4.5 Cache

| Data | Cache key (example) | TTL |
|---|---|---|
| Ryanair fares | `ryanair:BCN:DE:2027-01-15:2027-01-21` | 3 h (`CACHE_TTL_FARES_MIN`) |
| FlixBus | `flixbus:zaragoza:munich:2027-01-15:2` | 3 h |
| ORS matrix | `ors:matrix:<sorted location ids>` | 30 days (`CACHE_TTL_ROUTES_DAYS`) |

The cache is shared between users: it holds public prices, not user data. If a provider fails and there is an expired entry, we show it with its date instead of nothing.
