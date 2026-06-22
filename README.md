# Transaction &amp; Ranking Service

A small, production-flavoured backend with a live frontend that demonstrates
**clean API design, strict validation, true idempotency, concurrency-safe
data consistency, and a fair, manipulation-resistant ranking system.**

Built with **FastAPI**, **Prisma (Python)** and **PostgreSQL**.

> **Stack:** Python 3.10+ · FastAPI · Prisma Client Python · PostgreSQL · vanilla-JS frontend (zero build step)

---

## Table of contents

- [Transaction \& Ranking Service](#transaction--ranking-service)
  - [Table of contents](#table-of-contents)
  - [1. Quick start](#1-quick-start)
    - [Prerequisites](#prerequisites)
    - [Setup](#setup)
    - [Open the app](#open-the-app)
  - [2. Architecture \& project structure](#2-architecture--project-structure)
  - [3. API reference](#3-api-reference)
    - [`POST /api/v1/transaction`](#post-apiv1transaction)
    - [`GET /api/v1/summary/:userId`](#get-apiv1summaryuserid)
    - [`GET /api/v1/ranking?limit=10`](#get-apiv1rankinglimit10)
  - [4. Database schema \& data flow](#4-database-schema--data-flow)
  - [5. How ranking is calculated](#5-how-ranking-is-calculated)
  - [6. How duplicate requests are prevented](#6-how-duplicate-requests-are-prevented)
  - [7. Concurrency \& data consistency](#7-concurrency--data-consistency)
  - [8. Validation \& error handling](#8-validation--error-handling)
  - [9. Abuse / manipulation prevention](#9-abuse--manipulation-prevention)
  - [10. Database optimisations](#10-database-optimisations)
  - [11. Assumptions \& limitations](#11-assumptions--limitations)
  - [12. Requirements checklist](#12-requirements-checklist)

---

## 1. Quick start

### Prerequisites
- **Python 3.10–3.12** (3.13 works but is outside the Prisma Client Python support matrix)
- A reachable **PostgreSQL** database (local, Neon, Supabase, Railway… anything works)

### Setup

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env                 # then edit .env and paste your DATABASE_URL

prisma generate                      # generates the Python client (NOT `npx prisma`)
prisma db push                       # creates the tables (or `prisma migrate dev` for migrations)

python main.py                       # serves on http://localhost:8000
```

> ⚠️ This is **Prisma Client Python** (`prisma==0.15.0`). Always use the
> bundled CLI — `prisma ...` or `python -m prisma ...` — **never `npx prisma`**,
> which would pull the unrelated npm Prisma 7 CLI and reject this schema.

### Open the app

| What | URL |
| --- | --- |
| Live frontend (UI) | http://localhost:8000/ &nbsp;→ redirects to&nbsp; `/api/v1/frontend/` |
| Swagger / OpenAPI docs | http://localhost:8000/api/v1/docs |
| ReDoc | http://localhost:8000/api/v1/redoc |
| Health check | http://localhost:8000/api/v1/health |

The frontend is bundled and served by FastAPI from
`app/static/frontend/index.html` — no separate dev server needed.

---

## 2. Architecture &amp; project structure

A thin, layered structure keeps routing, business logic and persistence
cleanly separated:

```
transaction-system/
├── main.py                      # entrypoint (uvicorn runner)
├── requirements.txt
├── .env.example                 # DATABASE_URL template
├── prisma/
│   └── schema.prisma            # User + Transaction models
└── app/
    ├── main.py                  # FastAPI app, CORS, error handlers, /api/v1 router
    ├── db.py                    # Prisma client + connection lifespan
    ├── errors.py                # centralised exception handlers (unified error envelope)
    ├── controllers/             # HTTP layer (thin routers)
    │   ├── health.py  transaction.py  summary.py  ranking.py
    ├── services/                # business logic
    │   ├── transaction_service.py    # idempotency, tx, scoring
    │   ├── summary_service.py
    │   └── ranking_service.py
    ├── models/
    │   └── schemas.py           # Pydantic request/response models + validators
    └── static/frontend/
        └── index.html           # live UI (vanilla JS + fetch, toasts, validation)
```

**Layering:** `controller → service → Prisma`. Controllers only parse/validate
and delegate; all data rules live in the service layer; the schema enforces the
hard invariants (uniqueness, FKs, indexes).

> **Note on base path:** all endpoints are served under the **`/api/v1`**
> prefix (e.g. `POST /api/v1/transaction`). The assignment lists them without a
> prefix; the prefix is a versioning convention. They can be exposed at the root
> as well if strict path-matching is required.

---

## 3. API reference

> Base URL: `http://localhost:8000/api/v1`

### `POST /api/v1/transaction`
Creates a transaction: upserts the user, inserts the transaction, updates the
denormalised aggregates and recomputes the score — **all inside one DB
transaction**.

**Request**
```json
{
  "idempotencyKey": "a-unique-client-generated-key",
  "username": "alice",
  "amount": 120.50,
  "type": "credit",            // "credit" | "debit"
  "status": "success"          // "success" | "failed"  (default: "success")
}
```

**Response `201 Created`**
```json
{
  "id": "ckx...", "idempotencyKey": "...", "userId": "ckx...", "username": "alice",
  "amount": 120.5, "type": "credit", "status": "success",
  "createdAt": "2026-06-23T19:45:00Z", "duplicate": false
}
```

**Behaviours / errors**
- `duplicate: true` — the same `idempotencyKey` was seen before; the stored
  record is returned and **no new write happens** (idempotent replay, not an error).
- `422` — invalid input (see [validation](#8-validation--error-handling)).
- `429` — per-user rate limit exceeded (> 30 transactions / minute).

**Example**
```bash
curl -X POST http://localhost:8000/api/v1/transaction \
  -H "Content-Type: application/json" \
  -d '{"idempotencyKey":"key-12345678","username":"alice","amount":120.5,"type":"credit","status":"success"}'
```

### `GET /api/v1/summary/:userId`
`:userId` accepts the **user id** *or* the **username** for convenience.

**Response `200`**
```json
{
  "userId": "ckx...", "username": "alice",
  "totalAmount": 1240.50, "totalCount": 12,
  "successCount": 11, "failedCount": 1,
  "successRate": 0.9167, "score": 6.4231,
  "lastTransactionAt": "2026-06-23T19:45:00Z"
}
```
`404` if the user does not exist.

### `GET /api/v1/ranking?limit=10`
Returns the top users by score, ordered DESC. `limit` is `1–100` (default `10`).
Users with zero transactions are excluded.

**Response `200`**
```json
[
  { "rank": 1, "userId": "ckx...", "username": "alice",
    "score": 6.4231, "totalAmount": 1240.5, "totalCount": 12, "successRate": 0.9167 }
]
```

---

## 4. Database schema &amp; data flow

Two tables, defined in `prisma/schema.prisma`:

**`User`** — one row per participant. Holds **denormalised counters**
(`totalAmount`, `totalCount`, `successCount`, `failedCount`, `lastTransactionAt`)
and the precomputed `score`. These are kept in sync inside the same DB
transaction that inserts each `Transaction`, so the read endpoints never run an
aggregation.

**`Transaction`** — one row per money-movement event. `idempotencyKey` is
`@unique` — the hard duplicate-prevention guarantee.

**Write data flow (`POST /transaction`):**
```
fast-path: find transaction by idempotencyKey → if found, return it (duplicate:true)
otherwise BEGIN:
  upsert user by username
  count this user's txns in the last 60s   → 429 if >= 30
  insert transaction                        → unique violation here ⇒ duplicate
  recompute counters + score from prior user state
  update user row
COMMIT
```

**Read data flow:** `/summary` and `/ranking` read precomputed columns directly
— no joins or `GROUP BY` on the hot path.

---

## 5. How ranking is calculated

The score combines **four factors** plus an abuse penalty:

```
volume   = log1p(min(totalAmount, 10_000 * max(successCount, 1)))   # diminishing returns + per-user cap
activity = log1p(successCount)                                      # rewards sustained activity
quality  = (successCount + 0.8 * 5) / (totalCount + 5)              # Bayesian-smoothed success rate
recency  = 0.5 ** (days_since_last_txn / 7)                         # 7-day half-life decay
score    = (volume + activity) * quality * recency - 0.5 * failedCount
```

Why these choices — each targets a specific fairness/abuse concern:

| Concern | Mitigation |
| --- | --- |
| Whale with one huge txn dominates | `log1p` + per-user amount cap tied to success count |
| New user with 1/1 success beats veterans | Bayesian prior (5 txns @ 80%) pulls them toward the mean |
| Inactive accounts keep top spots forever | Exponential recency decay (7-day half-life) |
| Spamming failed txns to look busy | `-0.5 * failedCount` penalty + 30/min rate limit |
| Bot-replay of the same successful txn | DB-unique `idempotencyKey` |

Score is recomputed **inside the same DB transaction** that inserts the row and
stored on `User` with an index on `(score DESC)`, so `GET /ranking` is a single
indexed `ORDER BY … LIMIT N`.

---

## 6. How duplicate requests are prevented

Two complementary layers:

1. **Application fast-path.** Before opening a transaction we `find_unique` on
   `idempotencyKey`. If it already exists, we return the stored result with
   `duplicate: true` — zero writes.

2. **Database hard guarantee.** `Transaction.idempotencyKey` is `@unique`. If two
   requests with the same key race past the fast-path simultaneously, Postgres
   rejects the second `INSERT` with a unique violation. We catch
   `UniqueViolationError`, re-read the committed row and return it.

This means the guarantee **does not depend on the application layer being correct
or fast** — it is enforced by the database.

---

## 7. Concurrency &amp; data consistency

Every write runs inside `async with db.tx()`:

```
BEGIN
  upsert user by username
  count txns for that user in the last 60s   → 429 if >= 30
  insert transaction (FAILS HERE if duplicate idempotencyKey)
  recompute counters + score
  update user row
COMMIT
```

If any step fails, Postgres rolls everything back — the user's counters can never
drift away from the actual `Transaction` rows. The counters are denormalised
purely for read performance; correctness is guaranteed by keeping them in the
**same transaction** as the row that produced them.

---

## 8. Validation &amp; error handling

**Validation (Pydantic v2, `app/models/schemas.py`):**
- `amount` within `[0.01, 1_000_000]`, rounded to 2 dp
- `username` 2–64 chars, alphanumeric (`_` and `-` allowed)
- `type` ∈ {`credit`, `debit`}, `status` ∈ {`success`, `failed`}
- `idempotencyKey` 8–128 chars

**Unified error envelope (`app/errors.py`).** Every error — validation, HTTP,
database, or unexpected — leaves the API in **one consistent JSON shape**, so the
frontend can render it reliably:

```json
{
  "error": {
    "code": "validation_error",
    "message": "One or more fields are invalid.",
    "details": [{ "field": "amount", "message": "Input should be greater than 0" }]
  }
}
```

| Situation | HTTP | `code` |
| --- | --- | --- |
| Invalid request body / query | `422` | `validation_error` (with per-field `details`) |
| User not found | `404` | `not_found` |
| Rate limit exceeded | `429` | `rate_limited` |
| Unique constraint hit | `409` | `conflict` |
| Database unavailable / Prisma error | `503` | `database_error` |
| Anything unexpected | `500` | `internal_error` (logged server-side, no stack leaked) |

The **frontend** consumes this envelope and shows friendly **toasts**, inline
field errors, a live **connection indicator**, and loading states — never a raw
stack trace.

---

## 9. Abuse / manipulation prevention

- **Idempotency** — DB-unique key blocks replay/duplicate processing.
- **Per-user rate limit** — max 30 transactions/minute (in-DB, transactional).
- **Amount cap in scoring** — a single large amount can't dominate the ranking.
- **Failed-transaction penalty** — discourages spamming `failed` txns to look active.
- **Bayesian smoothing** — prevents tiny high-success-rate samples from outranking veterans.

---

## 10. Database optimisations

- `User.score` indexed `DESC` → `/ranking` is `O(log N + limit)`.
- `User.username` unique index → `/summary` by username is O(1).
- `Transaction.idempotencyKey` unique index → dedup check is O(1).
- Composite `(userId, createdAt DESC)` → fast per-user history paging.
- Denormalised `totalAmount / totalCount / score` on `User` → neither `/summary`
  nor `/ranking` ever runs a `GROUP BY` over `Transaction`.

---

## 11. Assumptions &amp; limitations

- **Auth is out of scope.** In a real system every request would carry a bearer
  token and the server would derive `username` from it, not trust the body.
- **`status` is client-supplied** for demo purposes. In reality a payment
  processor / ledger would determine success.
- **Rate limit is per-user, in-DB.** For very high QPS this would move to Redis
  (token bucket); 30/min is plenty for the demo.
- **No soft delete / audit table.** Transactions are append-only — they *are*
  the audit log.
- **API base path is `/api/v1`** (versioning convention); see the note in
  [§2](#2-architecture--project-structure).

---

## 12. Requirements checklist

Mapping to the assignment &amp; evaluation criteria:

| Requirement | Status | Where |
| --- | --- | --- |
| `POST /transaction` | ✅ | `controllers/transaction.py` → `services/transaction_service.py` |
| `GET /summary/:userId` | ✅ | `controllers/summary.py` |
| `GET /ranking` | ✅ | `controllers/ranking.py` |
| Live frontend consuming the APIs | ✅ | `app/static/frontend/index.html` |
| Request validation | ✅ | `models/schemas.py` (Pydantic v2) |
| Safe simultaneous-request handling | ✅ | DB transactions (`db.tx()`) |
| Duplicate-processing prevention | ✅ | idempotency fast-path + unique constraint |
| Consistent data updates | ✅ | counters updated in the same transaction |
| Ranking on more than one factor | ✅ | volume · activity · quality · recency − penalty |
| Abuse / manipulation prevention | ✅ | rate limit, caps, penalties, idempotency |
| Graceful edge-case / invalid-input handling | ✅ | unified error envelope (`errors.py`) + frontend UX |
| Documented assumptions | ✅ | [§11](#11-assumptions--limitations) |
| README (run / APIs / ranking / duplicates) | ✅ | this file |
