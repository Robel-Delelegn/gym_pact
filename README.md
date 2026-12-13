# GymPact

A responsive, server-backed website for two friends to commit to showing up at the gym. Built with Python 3.12, SQLite, and plain browser JavaScript. No server runtime packages, API keys, or paid services are required for local use. Leaflet 1.9.4 is bundled locally for the gym map; map tiles require an internet connection.

## Run locally

```sh
python3 server.py
```

Open http://localhost:8765. Alternatively, run `npm run dev` (Node is only needed for the convenience scripts and JavaScript syntax check).

The database is created at `data/gympact.sqlite3` and excluded from Git. No demo users, seeded attendance, or fake verification are included. Create two accounts in separate browser profiles to exercise the complete flow.

## How to use it

1. Create an account and a pact. Default terms: four weeks, five days per week, 60 minutes per visit, optional AED 100 commitment.
2. Share the invitation code/link. Your friend signs in and joins. Each person explicitly accepts the same agreement and evidence-sharing consent.
3. Enter your gym name, zoom and pan the map, then tap the gym entrance to place a pin. Drag the pin to adjust it. You can also use a one-time current-location reading. The check-in area is shown on the map, and your partner approves the saved location.
4. When the pact becomes active on Sunday, start a session with accurate GPS and a live arrival photo. Keep the website open; the server records location samples, time, and presence requests.
5. Finish with a fresh GPS reading and departure photo. Your partner reviews the evidence before attendance counts. Incomplete or interrupted evidence never silently becomes verified attendance.
6. Weekly evaluation runs every 30 seconds and on API activity. Pending reviews/disputes block final results. A failure ends the pact; there is at most one manual settlement. Both completing all weeks closes it successfully.

The dashboard includes both participants’ calendars, mathematical elimination, remaining flexible rest days, approved gyms, attendance evidence, in-app notifications, disputes, emergency pauses, and history. Transfers happen outside GymPact; the payer records sending and the recipient confirms receipt.

## Tests

```sh
npm run check
npm test
GYMPACT_HTTP_TESTS=1 python3 -m unittest discover -s tests -v
```

An optional GitHub Actions workflow is included at `docs/github-actions.yml.example`. To enable CI, add it as `.github/workflows/test.yml` using GitHub or credentials with workflow permission.

The HTTP test uses an ephemeral loopback port and temporary database. Tests cover server-controlled rules, authentication and CSRF checks, member authorization, peer gym approval, immutable terms, attendance lifecycle, replay and duplicate prevention, location gaps, Dubai dates, all weekly outcomes, complete four-week success, delayed evaluation, manual-payment roles, disputes, and safety cancellation. Test clock and photograph fixtures exist only in the tests.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `PORT` | `8765` | Loopback listening port |
| `GYMPACT_DB` | `data/gympact.sqlite3` | SQLite storage path |
| `GYMPACT_ORIGIN` | `http://localhost:<PORT>` | Exact trusted browser origin |
| `GYMPACT_SECURE_COOKIE` | unset | Set to `1` when serving over HTTPS |

## Current scope and limitations

This is a functional local web MVP, not a hardened hosted service. The backend must be running to evaluate challenges; missed evaluations catch up when it restarts. SQLite and its backups contain private evidence and need restricted filesystem access. The built-in Python HTTP server is for local development: use a production HTTP stack/reverse proxy and HTTPS before exposing accounts remotely. GitHub Pages cannot run this backend.

- A browser cannot guarantee background or locked-screen location collection. Keep the page visible; sampling gaps and visibility changes are flagged for review. A wake lock is requested when supported, but is not guaranteed.
- Camera and geolocation require HTTPS or localhost. The UI uses live camera capture only; browser APIs and virtual cameras cannot establish tamper-proof physical presence. Photo content is checked by the partner, not by facial recognition. No claim of automated identity verification is made.
- Partner review is required for all completed sessions. Review flags require a written explanation; a peer may approve an otherwise complete session when technical evidence is inconclusive. Duration and arrival/departure requirements cannot be waived.
- New challenges begin on a Sunday. Midweek starts, timezone selection, and automatic renewal are not supported.
- Notifications refresh in the open website. Background push/email, password recovery, email verification, profile photo uploads, and gym-name search are not yet implemented. Map pin selection is available.
- Emergency pauses freeze attendance and evaluation. The other participant can agree to cancel without a financial consequence. Resuming or extending a paused pact requires a new pact.
- Disputes can be raised before the affected week is finalized; both participants must agree on a resolution. Finalized weeks are immutable. A refused settlement confirmation stays outstanding.
- Private evidence URLs expire after five minutes and also require the requesting participant’s authenticated session. Evidence is removed after the retention period when no challenge disputes remain.
- Physical-device GPS/camera and a real 60-minute session have not been validated in this development environment.

See [architecture and validation design](docs/architecture.md) for the schema, state machines, module plan, and security boundaries.

## Browser platform references

- [MDN: getUserMedia and secure contexts](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia)
- [Chrome: background location and permission lifetime](https://developer.chrome.com/blog/one-time-permissions)
- [MDN: Page Visibility API](https://developer.mozilla.org/en-US/docs/Web/API/Page_Visibility_API)

## Map attribution

The map picker uses bundled [Leaflet 1.9.4](https://leafletjs.com/reference-1.9.4.html), under the license included in `public/vendor/leaflet/LICENSE`. Map tiles are © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Tiles load directly in the browser, use standard HTTP caching, and follow the [OSM tile usage policy](https://operations.osmfoundation.org/policies/tiles/). Map browsing shares the viewed map area and the site origin with the tile provider. There is no background geolocation or automatic geocoding.
