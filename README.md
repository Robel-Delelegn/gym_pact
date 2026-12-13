# GymPact

A responsive, server-backed website for two friends to commit to showing up at the gym. Built with Python 3.12, SQLite, and plain browser JavaScript. No server runtime packages, API keys, or paid services are required for local use. MapLibre and a Leaflet compatibility fallback are bundled locally; map tiles require an internet connection.

## Run locally

```sh
python3 server.py
```

Open http://localhost:8765. Alternatively, run `npm run dev` (Node is only needed for the convenience scripts and JavaScript syntax check).

The database is created at `data/gympact.sqlite3` and excluded from Git. No demo users, seeded attendance, or fake verification are included. Create two accounts in separate browser profiles to exercise the complete flow.

## How to use it

1. Create an account and a pact. Default terms: four weeks, five days per week, 60 minutes per visit, optional AED 100 commitment.
2. Share the invitation code/link. Your friend signs in and joins. Each person explicitly accepts the same agreement and evidence-sharing consent.
3. Either partner enters the shared gym name, zooms and pans the map, then taps the gym entrance to place a pin. Drag the pin to adjust it. Tap Use my location in the picker to request a one-time location reading and start nearby. If permission is denied or location cannot be found, choose Browse map instead; no random city is assumed. The check-in area is shown on the map, and the other partner approves the saved location for both participants.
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

The map picker uses bundled MapLibre GL JS with OpenFreeMap vector data. Browsers without WebGL2 use Leaflet with a bundled Protomaps canvas renderer and the same vector source. Both modes request English name fields only; missing English labels are omitted rather than falling back to Arabic or another language. No API key is required. Provider attribution remains visible. Map browsing shares the viewed area and site origin with OpenFreeMap. The one-time location request does not save a gym until the user selects a pin and submits it.


### Mobile web app

The responsive UI includes bottom navigation, touch controls, safe-area insets, scrollable mobile sheets, and 16px form inputs. A web manifest and service worker support home-screen installation. On iPhone, open in Safari and use Share → Add to Home Screen; on Android, use Chrome’s Install app / Add to Home screen menu, or Settings → Install GymPact. Menu wording varies by OS/browser.

Deploy behind HTTPS with the correct `ORIGIN` before using on a real phone. Localhost preview is only local to the computer; plain HTTP over a LAN is not enough for camera, location, or service workers. This is a PWA, not an App Store or Play Store native package. The offline page explains that attendance cannot be saved offline. Only public presentation assets are cached; API responses, accounts, location samples and camera evidence are never cached by the service worker. Keep the app foregrounded during attendance: iOS and Android may suspend location/camera/timers when locked or backgrounded.

Validation includes desktop and phone-sized browser layouts and backend HTTP tests. Physical iPhone/Android installation, permissions, keyboard and long-running attendance require device testing against the HTTPS deployment.

### Visual assets

Gym photograph by Ambitious Studio* | Rick Barrett, from [Unsplash](https://unsplash.com/photos/a-gym-filled-with-lots-of-machines-and-weights-1RNQ11ZODJM). Manrope and Barlow Condensed fonts are self-hosted; their licenses are in `public/assets`. Map library licenses are in their vendor directories.

### Optional Google Maps

Create `.env` next to `server.py` (or copy `.env.example`) and set:

```dotenv
GOOGLE_API_KEY=your_google_maps_browser_key_here
```

Restart `python3 server.py`. Production hosting can set `GOOGLE_API_KEY` in its environment settings instead; environment values take precedence. The local `.env` is ignored by Git and is not served over HTTP. Use a Maps JavaScript API **browser key**, enable that API and Google Cloud billing, restrict the key to **Websites**, and restrict its API access to **Maps JavaScript API**. Allow `http://localhost:8765/*` for this preview and your actual HTTPS domain for deployment. A browser map key is necessarily visible to site visitors through the configuration endpoint and Google script request: website/API restrictions protect it, not secrecy. Do not use an unrestricted server key.

When configured, the gym picker loads Google Maps in English. Without a key (or if loading fails), the English-only OpenFreeMap renderer remains available. The API key has not been supplied, so live Google authorisation, billing and rendering must be checked after configuration. Google's English language setting controls its labels; individual places may lack a translated name in Google's dataset.

New gyms default to a 50-metre check-in radius; the form still permits a wider area if deliberately selected. Existing approved gym radii are preserved. Attendance uses the browser's high-accuracy location watch, not Google's Geolocation web service. The server requires the reported position **and its accuracy margin** to fit within the gym radius. A Google map does not increase GPS accuracy or guarantee foreground/background location availability.

References: [Google API setup](https://developers.google.com/maps/documentation/javascript/load-maps-js-api), [browser-key restrictions](https://developers.google.com/maps/api-security-best-practices), [browser geolocation](https://developers.google.com/maps/documentation/javascript/geolocation).

Location requests start directly from the Use my location / Near me button. Denied access, unavailable position, timeout, unsupported browser and insecure origin have separate messages. The app cannot force a permission dialog when the host browser or OS blocks it. Test the HTTPS site in a normal mobile browser if an embedded preview cannot provide location.

### Same-Wi-Fi access

By default the server listens only on loopback. For private LAN testing, set these in the ignored `.env`, replacing the sample address with your computer's Wi-Fi IPv4 address:

```dotenv
GYMPACT_BIND=127.0.0.1,192.168.1.50
GYMPACT_ALLOWED_ORIGINS=http://192.168.1.50:8765
```

Restart the server and open `http://192.168.1.50:8765/` on your phone. The computer must stay running; guest Wi-Fi/client isolation or a firewall can prevent device-to-device access. If DHCP changes the address, update both settings. Origins are explicitly allowlisted; arbitrary Origin headers remain rejected. Do not port-forward this development server to the internet.

LAN HTTP supports browsing and account flows, but phone browsers require trusted HTTPS for camera, location and service workers. Use a trusted HTTPS deployment or a correctly trusted local HTTPS setup for full attendance testing; do not bypass certificate warnings. Add the LAN URL to the Google browser key's Website restrictions when testing maps from it.

### One shared gym and returning members

Each pact has one shared gym. Either member can propose it; the other approves it. Both members then check in against the same coordinates and radius. Joining does not require another gym registration. Duplicate gym proposals are rejected. For legacy pacts with multiple gym records, the earliest approved location (or earliest proposal) is used; previous records remain available to historical attendance.

An invite opens the pact directly for an existing member, including after it starts. A signed-out visitor sees sign-in first, with an option to create an account. After authentication, the invite is resolved automatically; agreement consent still requires the user's explicit acceptance. Localhost and a LAN IP have separate browser cookie scopes, so switching addresses or devices may require signing in again, but never a new account.

Members can create or join additional pacts at any time using the workspace toolbar. The pact selector switches the agreement, shared gym, and attendance view without leaving other pacts. Each pact retains its own two-person membership and approval.
