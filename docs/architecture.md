# GymPact web architecture

## Modules and implementation order
1. Foundation: Python 3.12 HTTP JSON API, SQLite relational persistence, password hashing, opaque cookie sessions, responsive HTML/CSS/JavaScript client.
2. Challenge engine: two members, immutable versioned terms, explicit consent, Sunday-start Dubai weeks, invitations, deterministic weekly outcomes.
3. Attendance: partner-approved gym coordinates, camera-only client capture, server-issued capture tickets, fresh GPS, server time, periodic samples, minimum duration, one counted visit per Dubai start date.
4. Accountability: private evidence, random and partner presence requests, review, disputes, documented mutual emergency cancellation.
5. Results: periodic server evaluation, one settlement per challenge, manual sent/received confirmation, history and in-app notifications.
6. Validation: engine unit tests, two-account integration tests, responsive browser inspection.

## State machines
Challenge: awaiting acceptance → scheduled/active → completed | ended | cancelled. Both members must accept version 1 before activation; accepted terms have no update endpoint. Start dates are Sundays to avoid a partial first week. No automatic renewal.
Session: active → pending_review | incomplete; pending_review → verified | rejected by the other member. Evidence is always human-reviewed: browser GPS/camera claims are not tamper-proof. Disputes freeze unresolved weekly evaluation. Abandoned active sessions become pending_review.
Settlement: awaiting_payment → sent → confirmed; only the debtor may mark sent and only the creditor confirms. Exactly one row per challenge.

## Relational schema
users, auth_sessions, challenges, challenge_participants, agreements, gyms, attendance_sessions, location_samples, verification_requests, capture_tickets, evidence, weekly_results, settlements, disputes, notifications, audit_log. Foreign keys enabled. Partial unique index prevents simultaneous active sessions. A partial date index prevents duplicate counted sessions. All reads and writes require membership checks. SQLite has no row-level security facility: equivalent access control is enforced in API queries and tested. Move to PostgreSQL RLS for hosted scale.

## Attendance validation
Server issues a single-use capture ticket tied to user/purpose, expiring in 120 seconds. Starting requires accepted active challenge, approved gym, current eligible week, explicit consent, camera evidence, finite coordinates, accuracy <= radius and distance + accuracy <= radius. Server records time and Dubai calendar date. GPS is sampled every 30 seconds while active. Gaps over 120 seconds, out-of-fence readings, missing presence responses, and incomplete departure evidence are review flags. Elapsed duration is computed from server timestamps. Completion requires arrival/departure evidence and duration; partner reviews photographs and flags before credit. Early finish is incomplete. Only one verified session per local start day; no carry-over. Pending sessions and disputes block final evaluation. At week end both successful continues, exactly one successful creates a single optional settlement and ends challenge, both failing ends without a settlement. Last successful week completes challenge.

## Web constraints and deployment
GPS and camera require HTTPS except localhost. Background tabs/locked phones can suspend location and timers; keep the site visible, optionally use screen wake lock, never claim uninterrupted background tracking. No location collection outside a session except explicit one-time gym registration/start measurement. The camera UI does not allow gallery upload, but a hostile client/virtual camera can forge evidence; peer review is mandatory. No automated face recognition or device attestation.

Local development binds loopback. Before internet deployment put the server behind a production HTTPS reverse proxy, set GYMPACT_ORIGIN and GYMPACT_SECURE_COOKIE=1, back up the database, and review production operations. No financial transfers are initiated. In-app notifications poll while open; push/email delivery is not included. Gym coordinates are selected with a zoomable Leaflet map and draggable pin, or obtained from a one-time current position request. Users do not enter coordinates. The map shows the check-in radius, and partner approval is still required. Gym-name search is not integrated. Leaflet assets are local; OpenStreetMap tiles load directly from its tile endpoint with attribution and browser caching. Evidence is private and removed 14 days after completion when no disputes remain. Evidence links expire and require authentication. Password reset/email verification and profile photo uploads are future work. Real-device camera/GPS testing is required before relying on attendance decisions.
