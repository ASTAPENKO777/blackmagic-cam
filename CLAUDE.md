# BlackmagicCam — CLAUDE.md

## Project Overview

Flask web app selling device-specific Blackmagic Camera settings guides for iPhone.
Users pay $4.99 via Ko-fi/Payhip (card, automated) or USDT direct to the owner's Binance wallet on one of four networks (TRC20 / BEP20 / ERC20 / TON — all manually fulfilled by the owner) → get a permanent access link → see a guide for their exact iPhone model.

## Stack

- **Backend:** Python 3.13 + Flask 3.1
- **Payments:** Ko-fi/Payhip (primary, card, automated) + USDT direct to owner's Binance wallet on TRC20 / BEP20 / ERC20 / TON networks — all owner-confirmed
- **DB:** SQLite (`purchases.db`) via `db.py`
- **Deploy:** Vercel (`vercel.json` → `@vercel/python`)
- **i18n:** Custom (`translations.py`) — EN / RU / AR with RTL support

## Dev Server

```bash
python3 app.py          # runs on http://localhost:5001
```

No build step. No package manager. Pure Flask.

## Key Files

| File | Purpose |
|------|---------|
| `app.py` | Routes: pages, Payhip webhook, crypto checkout/confirm, HMAC tokens, email |
| `translations.py` | All UI strings for EN / RU / AR |
| `devices.py` | Device list + group mapping (A–H) |
| `db.py` | SQLite helpers (init, save, lookup purchases) |
| `learn.py` | Free `/learn` articles + the quality gate that decides which are indexable |
| `scripts/seo_check.py` | Post-deploy SEO smoke test — run it against the live URL after every deploy |
| `vercel.json` | Vercel deployment config |
| `templates/base.html` | Nav, footer, RTL styles, lang switcher, `window.BMC_I18N` |
| `templates/index.html` | Landing page |
| `templates/learn_hub.html` | `/learn` index of free articles |
| `templates/learn_article.html` | `/learn/<slug>` article + Article/FAQ/Breadcrumb JSON-LD |
| `templates/select.html` | Device picker → Payhip (card) + crypto form |
| `templates/crypto_pay.html` | Instructions page after crypto form submit (address + QR + amount) |
| `templates/crypto_confirmed.html` | Owner-side confirmation view (after clicking magic link) |
| `templates/content/base_content.html` | Paid guide shell (sidebar, restore bar) |
| `templates/content/group-{a-h}.html` | Per-chip-group guide content |

## Architecture

### Device groups (A–H by chip)
- `devices.py` maps each iPhone slug → group letter
- `group_template(slug)` returns `content/group-X.html`
- Adding a new iPhone = add entry to `DEVICES` list only

### Purchase flow

**Card (Ko-fi / Payhip)** — device picked AFTER payment:
1. User clicks Payhip link on `/select` → pays externally.
2. Payhip webhook `POST /payhip/webhook` (account-wide: fires for every product and every event type, retried hourly for 3 h until it gets a 200):
   - signature must equal `sha256(PAYHIP_API_KEY)` (never logged);
   - `type == "refunded"` with `amount_refunded >= price` (or either amount missing) → `deny:s:<sale_id>` in KV (revokes every link of that sale), no email. If that KV write fails the webhook answers 503 so Payhip retries. **Partial refunds** (`0 < amount_refunded < price`, e.g. a goodwill discount) do NOT revoke access: they are logged at WARNING ("PARTIAL refund") and the owner decides by hand (set `deny:s:<sale_id>` in Upstash to revoke);
   - `type == "paid"` is processed only if an `items[]` entry matches the guide product (`PAYHIP_GUIDE_PRODUCT_KEYS`, else the key parsed from `PAYHIP_PRODUCT_URL` — `payhip.com/b/<KEY>` or `payhip.com/buy?link=<KEY>` — compared with `product_key` / `product_id` / `product_permalink`). If neither yields a key the webhook answers **503** (unconfigured). A paid sale with no matching item → 200 no-op, logged at WARNING as "paid sale with no guide item" with the item keys — **if real sales show up there, the product key is misconfigured** (Payhip does not retry a 200). Every other event type → 200 no-op;
   - each sale is processed once (`payhip:sale:<id>`), then a `pick` token `{t:"pick", e, s}` is emailed with the `/pick/<token>` link (or, when `/checkout/card` recorded a device, the access email directly). If the email fails, `payhip:sale:<id>` is deleted again and the webhook answers 503, so Payhip's retry re-sends it.
3. User opens email → `/pick/<token>` → picks device → `POST /pick/<token>/confirm` binds the sale to that first device (`pick:<sale_id>`); the same device again just re-sends the access email, a different device gets a 409 "already linked" page. Access email carries `/access/<acc token>`.

**Crypto (multi-network, manual fulfillment)** — device picked BEFORE payment:
1. User picks device + email + network on `/select` → `POST /crypto/checkout` validates inputs and network and mints **two** tokens for the order `{n, d, e, net}`: a `cfm` token that goes **only** into the owner's (`ADMIN_EMAIL`) notification email as the "Confirm & send guide" link, and an `ord` token for the customer redirect `/crypto/pay/<ord token>` (`crypto_pay.html`: address, exact amount, QR, and for TON the MEMO from `BINANCE_USDT_MEMO_TON`; with a MEMO the QR encodes `ton://transfer/<address>?text=<memo>` so a scanning wallet pre-fills it). The `ord` token opens nothing but that page.
2. Customer sends the chosen coin on the chosen network directly to the owner's wallet.
3. **Owner** checks Binance/wallet for the deposit → clicks the magic link → `GET /crypto/confirm/<cfm token>` only renders a page with a POST button (no side effects — mail scanners and link previews issue GETs) → pressing it sends `POST /crypto/confirm/<cfm token>`, which fulfils once per order (`crypto:cfm:<n>` via `_kv_set_nx`, plus the SQLite row `crypto:manual:{nonce}:{device_slug}:{network}` as a fallback guard) and emails an `acc` token `{n, t:"acc", e, d, s:n}`. If the email fails, `crypto:cfm:<n>` is deleted again, no SQLite row is written and the page shows "could not be sent — press again" (502).
4. Customer receives the access email with `/access/<token>` and opens their guide.

Supported networks live in `CRYPTO_NETWORKS` at the top of `app.py`. Each entry needs an env var with the deposit address — only networks with an address appear in the UI. Adding a new network = add a dict entry + env var. Legacy `BINANCE_USDT_ADDRESS` is honored as a fallback for TRC20.

This flow trades automation for simplicity: at $4.99 per sale, no crypto gateway (NOWPayments, CoinGate, CoinPayments) has a low enough per-coin minimum to accept the payment — they all require $8–15 minimums because of network fees and per-coin thresholds. Direct wallet deposits have no such minimum, but there's no webhook, so fulfillment is manual. The magic link turns "manual" into one click for the owner.

**Access** — `GET /access/<token>` accepts only an `acc` token (stateless HMAC, `d` from the token) that is not on the deny list. There is no DB fallback any more: the stored `token[:43]` of a legacy token is base64 of `{"e":<email>,"d":...` and could be rebuilt from an email address.

### Token purposes

All tokens are `base64url(JSON) + "." + hexdigest[:20]`. `_claims(token, purpose)` is the only way a route reads a token. New tokens carry `t=<purpose>` and are signed with `HMAC_SHA256(KOFI_FULFILL_SECRET, "purpose:" + purpose)` (raw digest as the key). Legacy tokens (signed with `KOFI_FULFILL_SECRET` itself, no `t`) are accepted only by exact key set, so links already in customers' inboxes keep working. **Never rotate or rename `KOFI_FULFILL_SECRET`** — every emailed link dies with it.

| Purpose | Used by | New token | Legacy accepted |
|---------|---------|-----------|-----------------|
| `acc` | `/access/<t>`, `/api/ai/chat` | `{n, t:"acc", e, d, s}` (`n` first: per-purchase) | exactly `{e, d, s}` |
| `pick` | `/pick/<t>`, `/pick/<t>/confirm` | `{t:"pick", e, s}` | exactly `{e, s}` |
| `cfm` | `GET/POST /crypto/confirm/<t>` (owner only) | `{n, t:"cfm", d, e, net}` | none |
| `ord` | `/crypto/pay/<t>` (customer order page) | `{n, t:"ord", d, e, net}` | none |

A legacy crypto confirm token `{d, e, n, net}` matches none of these and opens nothing. Revoke any access link by setting `deny:s:<sale_id>` or `deny:n:<n>` in Upstash (no TTL); `/access`, `/api/ai/chat` and `/pick` check both.

### KV keys (Upstash REST)

The SQLite DB lives in `/tmp` on Vercel and disappears, so every durable fact is in Upstash. Commands use the JSON form (`POST <UPSTASH_URL>` with body `["SET", key, value, "NX"]`) via `_kv_cmd`. `_kv_set_nx` **fails open** (returns True and logs an ERROR) when KV is missing or down, so an outage never blocks a paying customer — but it also disables the one-device and once-only guards until KV is back.

| Key | Value | TTL | Written by |
|-----|-------|-----|------------|
| `pay:card:<email>` | device slug chosen before Payhip | 24 h | `/checkout/card` (read + deleted by the webhook) |
| `payhip:sale:<sale_id>` | `1` | none | webhook, once per paid guide sale (dedupes Payhip retries); deleted again if the email fails |
| `pick:<sale_id>` | bound device slug | none | `/pick/<t>/confirm` (first device wins), webhook direct path |
| `crypto:cfm:<n>` | device slug | none | `POST /crypto/confirm` (once per crypto order); deleted again if the email fails |
| `deny:s:<sale_id>` | `refunded` / anything | none | webhook on a full `refunded`; owner by hand (partial refunds) |
| `deny:n:<n>` | anything | none | owner by hand (revoke one crypto order / token) |
| `ai:rl:<sha256(token)[:32]>:<YYYYMMDD>` | message count | 36 h | `/api/ai/chat` |

### AI assistant (paid-only chat)

`POST /api/ai/chat` — chat widget rendered on every `/access/<token>` page (added to `templates/content/base_content.html`).
- Auth goes through `_claims(token, "acc")` and the deny list, same as `/access`.
- Rate-limit: per-token, default 30 messages/day, stored in Upstash KV (`ai:rl:{sha256(token)[:32]}:{YYYYMMDD}`, TTL 36h). Plus IP-level via Flask-Limiter (60/h). Not keyed on a token prefix: legacy tokens share long prefixes (`{"e":...`).
- Provider: Groq API (free tier) → `llama-3.3-70b-versatile`, streamed back to the browser via SSE (`text/event-stream`).
- System prompt is built per request from `_device_capabilities(device)` (chip-specific BMC features) + `detect_language()`, so the model never recommends features the device can't do (e.g. no Apple Log on A14).
- Optional: if `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` are set, every Q/A is forwarded to the owner via Telegram (fire-and-forget thread, doesn't block the stream).
- Disabled gracefully: if `GROQ_API_KEY` is missing, the endpoint returns 503 and the widget shows the network error.

### SEO

The site runs on `blackmagiccam.vercel.app` — no custom domain by choice. Every URL is
built from `BASE_URL`, so moving to a real domain later is a one-variable change.

- **`/robots.txt` and `/sitemap.xml` are Flask routes, not static files.** `vercel.json`
  only maps `/static/(.*)`, so a static `static/robots.txt` is served at
  `/static/robots.txt` and `/robots.txt` 404s. Do not reintroduce the static file.
- **Three indexing states**, decided in `inject_i18n` and rendered by `base.html`:
  1. `canonical_path` + `emit_hreflang` — the localized pages (`/`, `/select`,
     `/guide/<slug>` in English): canonical plus `hreflang` alternates.
  2. `canonical_path` without `emit_hreflang` — `/learn` pages: English-only, so they
     get a canonical but must never advertise `/ru/` or `/ar/` variants.
  3. `seo_noindex_follow` — `/ru/guide/*` and `/ar/guide/*`. Guide bodies are English;
     declaring them as Russian/Arabic across 60 URLs is a wrong-language signal. They
     stay reachable for the language switcher but are `noindex, follow` and are absent
     from the sitemap. **If guides are ever translated, flip this off in one place.**
- **`_is_publicly_localized` validates the slug** against `DEVICES`. Accepting any
  `/guide/*` string made every 404 under `/guide/` self-canonical and indexable.
- **`/learn` quality gate** (`learn.review()`): an article needs `MIN_WORDS` and at
  least one link into a device guide before it is listed or put in the sitemap. It
  returns the *reason* it failed, so a thin draft is visible rather than silently
  dropped. Facts in `learn.py` must match `bmc_knowledge.py` — that module is the
  source of truth for the paid guide and the AI assistant.
- **No `aggregateRating` anywhere.** It previously claimed 4.9 from 1200 reviews with
  14 testimonials on the page, which risks a manual action across the whole domain.
  Do not re-add it without real `Review` markup behind it.
- Homepage device chips link to all 30 guides — those pages had no other inbound link.
- After deploying: `python3 scripts/seo_check.py https://blackmagiccam.vercel.app`.

### i18n / Language
- **URL-based routing for SEO.** Indexable pages have 3 variants:
  - `/`, `/select`, `/guide/<slug>` → English (x-default)
  - `/ru/`, `/ru/select`, `/ru/guide/<slug>` → Russian
  - `/ar/`, `/ar/select`, `/ar/guide/<slug>` → Arabic
  - Implemented via dual `@app.route` with `<any(ru, ar):lang>` converter; handler stashes lang in `g.url_lang`.
- `detect_language()` priority: `g.url_lang` (URL) → `lang` cookie → `Accept-Language` header → EN.
- **Soft auto-redirect**: direct visitors hitting `/` with no cookie and RU/AR `Accept-Language` are 302-redirected to `/ru/` or `/ar/`. Googlebot (sends `en`) stays on `/` so canonical indexing stays correct.
- **Non-indexable routes** (`/access/<token>`, `/pick/<token>`, `/crypto/*`, `/checkout/card`) have no URL prefix — language comes from the cookie set by `/set-lang/<lang>`.
- `_strip_lang_prefix()` and `_localize_path()` in `app.py` build URL variants for sitemap + hreflang + `lang_link` helper.
- `@app.context_processor` injects `lang`, `t`, `lang_alternates` (canonical URLs per language for current page), and `lang_link(path)` for template internal links.
- `sitemap.xml` emits every public page × 3 languages with `<xhtml:link rel="alternate" hreflang>` alternates including `x-default`.
- `<link rel="canonical">` + `<link rel="alternate" hreflang>` in `base.html` are generated from `lang_alternates`.
- Language switcher in nav links directly to the localized URL variant of the current page (keeps SEO-friendly URLs; `/set-lang/<lang>` stays as a cookie-setting redirect fallback).
- Arabic: `dir="rtl"` on `<html>`, RTL CSS injected inline in `base.html`.
- JS strings passed via `window.BMC_I18N` rendered in `<head>` of `base.html`.

## Environment Variables

```
# HMAC for stateless access tokens + crypto order_id signing
KOFI_FULFILL_SECRET=...

# Payhip (card checkout)
PAYHIP_PRODUCT_URL=https://payhip.com/b/<product-id>
PAYHIP_API_KEY=...                 # webhook signature = sha256(this)
PAYHIP_GUIDE_PRODUCT_KEYS=...      # optional comma list of product_key/product_id/permalink that unlock the guide; default = key from PAYHIP_PRODUCT_URL

# Crypto (manual fulfillment) — set one or more; only configured networks appear in the UI
BINANCE_USDT_ADDRESS_TRC20=T...    # owner's USDT-TRC20 deposit address on Binance (Tron)
BINANCE_USDT_ADDRESS_BEP20=0x...   # owner's USDT-BEP20 deposit address on Binance (BNB Chain)
BINANCE_USDT_ADDRESS_ERC20=0x...   # owner's USDT-ERC20 deposit address on Binance (Ethereum)
BINANCE_USDT_ADDRESS_TON=UQ...     # owner's USDT-TON deposit address on Binance (The Open Network)
BINANCE_USDT_MEMO_TON=...          # MEMO Binance requires for TON deposits — shown with a copy button; without it deposits are not credited
BINANCE_USDT_ADDRESS=T...          # legacy fallback — used as TRC20 if BINANCE_USDT_ADDRESS_TRC20 not set
ADMIN_EMAIL=you@example.com        # receives "Confirm & send guide" magic link; defaults to GMAIL_USER

# Email (Gmail SMTP)
GMAIL_USER=...
GMAIL_APP_PASSWORD=...

# URLs
BASE_URL=https://yourdomain.com   # used in confirm-link URLs, access-link emails, canonical URLs and the sitemap
GOOGLE_SITE_VERIFICATION=...      # optional — meta-tag verification for Search Console
UPSTASH_REDIS_REST_URL=...        # KV (or KV_REST_API_URL) — required in production, see "KV keys"
UPSTASH_REDIS_REST_TOKEN=...
DB_PATH=purchases.db              # optional, defaults to /tmp/purchases.db

# AI assistant (paid-guide chat widget on /access/<token>)
GROQ_API_KEY=gsk_...                     # free tier from console.groq.com — required to enable chat
GROQ_MODEL=llama-3.3-70b-versatile       # optional, default
AI_DAILY_LIMIT_PER_USER=30               # optional, per-token daily cap, default 30
TELEGRAM_BOT_TOKEN=...                   # optional — enables owner notifications of every chat
TELEGRAM_CHAT_ID=...                     # optional — owner's Telegram chat id
```

Local: create `.env` file (loaded via `python-dotenv`).

## Adding a New Language

1. Add new locale key to `TRANSLATIONS` dict in `translations.py`
2. Add to `SUPPORTED_LANGS` tuple in `app.py`
3. Add lang button in `base.html` nav switcher
4. Add RTL block in `base.html` if needed
5. Add `{% if lang == 'xx' %}` blocks in all group templates

## Adding a New iPhone Model

1. Add entry to `DEVICES` list in `devices.py` (slug, name, chip, group, image)
2. If new chip group needed: create `templates/content/group-X.html`
3. Add group label key to `translations.py` (`group_X`) for all 3 languages
4. Add group to `groups` dict in `select.html`

## Gotchas

- `purchases.db` is a local file — **not persisted on Vercel** (ephemeral filesystem). Access is stateless HMAC; anything that must survive (dedupe, device binding, refunds) lives in Upstash KV.
- `BASE_URL` must match the actual deployed domain or confirm-link URLs in owner-notification emails break.
- DB column `stripe_session_id` is a misnomer (historical) — it stores Payhip `sale_id:device_slug` or `crypto:manual:{nonce}:{device_slug}:{network}`.
- Crypto confirm magic link is a `cfm`-purpose token that exists only in the owner's email; the customer gets a separate `ord` token. Opening the link (GET) never fulfils — only the POST button does.
- TON on Binance needs a MEMO. If `BINANCE_USDT_ADDRESS_TON` is set, `crypto_pay.html` shows a warning; set `BINANCE_USDT_MEMO_TON` so the MEMO is shown with a copy button.
- Tests: `python3.13 -m venv .venv-test && .venv-test/bin/pip install -r requirements.txt pytest && .venv-test/bin/python -m pytest tests -q`. They never load `.env`, KV and email are faked.
- `_send_admin_crypto_notification` uses the same Gmail SMTP path as customer emails — failures are logged but don't block the checkout page render (customer still sees the pay instructions).
- `make_response` is imported from Flask for `/set-lang` cookie response — don't remove it.
- Group templates use `{% if lang == 'ru' %} ... {% elif lang == 'ar' %} ... {% else %} ... {% endif %}` pattern inline — no separate template files per language.
- `BASE_URL` is `.strip().rstrip("/")`-ed at import. A trailing newline in the Vercel env value once put a literal `\n` inside all 96 sitemap `<loc>` values, which made the whole sitemap unparseable. Set env vars with `printf`, never `echo`.
- `static/img/` holds `og-image.jpg` and both video posters. It was untracked for months, so every share unfurled without an image and the hero showed black until the video painted. Keep it committed.
- Hero video is ~45 MB on Cloudflare R2 with `moov` at the end of the file. `preload` must stay `metadata` — `auto` makes every first visit pull the whole file.
- Mobile homepage rules live in `@media (max-width: 640px)` / `(max-width: 400px)` blocks at the end of `style.css`. Note that a 375 px phone matches **both**, so the 400 px block wins — check it first when a mobile value seems ignored.
- In the 2×2 benefit cards the icon is absolutely positioned and only the title's first line is indented past it. A grid column or a float both shortened *every* line and split the Russian word "кинематографические"; it needs the full 138 px tile width.

## Deployment (Vercel)

```bash
vercel                  # preview deploy
vercel --prod           # production deploy
vercel env pull .env    # sync env vars locally
```

Set env vars in Vercel dashboard or via `vercel env add`.

Deploy checklist:
- Upstash KV env vars are set in production (otherwise the once-only / one-device guards fail open).
- Guide product key: confirm the production `PAYHIP_PRODUCT_URL` has the form `https://payhip.com/b/<KEY>` or `https://payhip.com/buy?link=<KEY>`, or (safer) set `PAYHIP_GUIDE_PRODUCT_KEYS=<KEY>` explicitly. No parsable key → paid webhooks return 503 (Payhip retries for 3 h). A key that parses but is **wrong** → every sale is a silent 200 "paid sale with no guide item" WARNING and no customer gets an email — after the first real sale, check the logs for that line.
- `BINANCE_USDT_MEMO_TON` is set if TON is enabled with a Binance address.
- crypto orders pending at deploy time must be confirmed manually (old confirm links stop working). Procedure, run locally with the **production** `KOFI_FULFILL_SECRET` and `BASE_URL` in the environment (e.g. after `vercel env pull .env`), once per pending order whose deposit you have verified:
  ```bash
  python3 -c 'import os,secrets,app; assert app.HMAC_SECRET==os.environ["KOFI_FULFILL_SECRET"]; n=secrets.token_hex(6); print(app.BASE_URL+"/crypto/confirm/"+app._encode_token({"n":n,"t":"cfm","d":"<device-slug>","e":"<customer-email>","net":"<trc20|bep20|erc20|ton>"},"cfm"))'
  ```
  Open the printed link and press "Confirm & send guide" — the normal, once-only fulfilment sends the access email. (`<device-slug>` and the email are in the old owner notification; the old link's payload is plain base64 if you need them.) Alternatively ask the customer to submit `/crypto/checkout` again and confirm the new order.


## /luts — LUT shop (Telegram-first)

Self-contained Flask blueprint (8 languages: `/luts`, `/<uk|ru|ar|fa|es|fr|id>/luts`; ar/fa are machine translations pending a native review): `luts.py` (routes, catalog fetch), `luts_text.py` (EN strings; other langs live in `luts_i18n/<lang>.json` — ui, packs, guides, compare, legal — and fall back to EN key by key; a language with a JSON file is automatically in hreflang/sitemap; `tests/test_luts.py` checks every file is complete and keeps placeholders), `luts_content.py` (pack copy, guides, legal), `templates/luts/*`, `static/luts/{css,js,img}`. It does NOT use `base.html`, `translations.py` or the `/ru` `/ar` machinery.

- Catalog and prices come from the bot: `GET /public/catalog.json` (env `LUTS_CATALOG_URL`; on the home server = `http://lut-bot:8080/...`, see HOME SERVER WIRING), 60 s in-process cache, last good copy on failure (then no retry for 30 s — a slow /luts fails the Fly health check and takes the WHOLE site down), `static/luts/catalog_seed.json` on cold start with the bot down. Refresh the seed when the catalog changes a lot (`curl ... > static/luts/catalog_seed.json`).
- HOSTING (2026-11-29): the site lives on the owner's home server, `~/apps/bmc-site` (container `bmc-site`, 127.0.0.1:8081), public https://luts.zatyag.shop via Cloudflare Tunnel `homeserver`. Deploy = `sh deploy/homeserver/deploy.sh` (rsync + docker build on the server + `deploy/homeserver/tunnel.py`, which routes bot paths `/shop*`, `/pay/`, `/public/`, `/creem/`, `/payhip/`, `/terms|privacy|refund|contact` to the bot :8080 and everything else to the site). Secrets in server `~/apps/bmc-site/.env` (copied from Fly). On that host «/» → /luts. The Fly app `blackmagiccam` (blackmagiccam.fly.dev) is the OLD copy: account has overdue invoices, do not deploy there; it still receives the iPhone-guide Payhip webhook.
- PAYMENTS = like the bot (owner: one site, one bot, no separate payment page): `pay()` macro in `_m.html` → «Pay by card · $X» (primary) → `POST /shop/api/card` → Creem; «Pay with Stars · N ⭐» → `t.me/<bot>?start=web_<src>__<slug>` (built by `s.js`, first source in cookie `bmc_src` 90 days); «Pay with crypto USDT» → `POST /shop/api/order` → `/luts/order/<token>` (status, @CryptoBot, USDT networks, «Get LUTs in Telegram» claim link) — all in `static/luts/js/pay.js`, texts `o_*` keys in `luts_text`/`luts_i18n`. The API is the bot's (same domain). `LUTS_CARD_ENABLED=0` → only the Stars button. Prices: `$` from catalog `price_usd_cents`. Legal /luts/legal/terms|privacy|refund → 302 to the Creem-reviewed pages `LUTS_LEGAL_BASE` (/terms …).
- `s.js` sends `view` / `slider` / `tg_click` to the bot's `/public/event` (sendBeacon). `/luts` pages get their own CSP allowing only the bot origin.
- Before/after frames: `~/Dev/lut_bot/scripts/site_frames.py` (`--flatten` makes the «before» from a graded frame). Pairs live in `static/luts/img/pairs/`; `luts_content.PACK_COPY[slug]["pair"]` picks the pair per pack.
- Deploy: `sh deploy/homeserver/deploy.sh` (NOT Vercel/Fly any more). Tests: `.venv-test/bin/python -m pytest tests -q`.
- Look: dark "camera monitor" brand (graphite + amber + teal, REC/viewfinder brackets, colour-bar dividers, film grain); tokens in `static/luts/css/tokens.css`. Hero = cut-out portrait (`static/luts/img/portrait-*`, matted with pymatting from a Vision mask) + `LUT OFF / LUT ON` slider. Portfolio clips: `static/luts/video/work-N.mp4` (from the owner's graded demo footage; no client footage).
- ALWAYS reference `/luts` CSS/JS/portrait through `static_v('luts/…')` (content-hash `?v=`): `/static/*` is served `immutable` for a year, so an unversioned URL keeps the old file in visitors' browsers forever. `tests/test_luts.py` enforces it.
- CSP for `/luts` is set in `luts._page` (no inline styles/scripts; use classes, not `style=`).
- MEDIA RULE: every photo/video on `/luts` is a light copy of what the bot shows, in the SAME framing (no 4:5 cropping, native aspect, `width`/`height` attrs). Nothing else is added by hand. Copies live in `static/luts/media/<hash>.{mp4,webp}` and are mapped by bot media id in `luts_media.py`, both generated by `~/Dev/lut_bot/scripts/sync_site_media.py` — rerun it (then deploy) whenever the owner changes media in the bot; until then new media falls back to the heavy original from the bot. Hero/pack slider frames (`static/luts/img/pairs/s-*`) are frames of bot videos made with `lut_bot/scripts/site_frames.py --flatten`.
- Home = author profile (portrait right, bio left, NO slider). The LUT OFF / LUT ON slider lives only on pack and single-LUT pages: starts at 36%, a quiet nudge to 41% about every 2 s until first touch, eased dragging (rAF lerp in `s.js`). Packs use hand-picked frames of bot videos (`s-*`), singles get a pair from their own bot photo (`PAIRS` in `luts_media.py`, made by `sync_site_media.py`; photos narrower than 600 px get none).
- Copy rules from the owner: pathos, short, brutal, no filler, NO long dashes or other AI tells (`tests/test_luts.py::test_no_long_dashes_in_visible_site_text`). Bio facts allowed: first name Mykhailoy/Mykhailo, almost two years in Blackmagic Camera, learned to shoot max quality via LUTs instead of learning to grade. Do not invent age/dates.
- Portrait: `~/Dev/lut_bot/scripts/portrait/` (Vision mask + pymatting + highlight recovery + soft rim glow baked into the PNG).
- DESIGN RULES (owner hates "AI look"): flat surfaces, ONE accent (amber), no gradients/gradient text, no frosted glass, no grain, no glows, no colour bars, no badge or accent rule above headings, no numbered section labels, no decorative icons in buttons. Hero portrait: `portrait-*` (full figure, desktop) and `bust-*` (head and chest, mobile), cut out by `lut_bot/scripts/portrait/make_portrait.py --no-recover --glow 0` from the owner's AI-corrected photo with a flat grey background. Bio is 4 short paragraphs (`bio_1..bio_4`); the quote lives under "LUTs in action".
- HOME PACKS = big alternating rows (`.pack-row`, odd: collage left / card right, even flipped): collage = the pack's LUT OFF/ON slider (36%, nudging) as the big lead + up to 4 bot videos in a grid; the info card is `position: sticky` (title, tagline, text, looks inside with real names from catalog `look_names`, Buy in Telegram, View). Hero has NO slider. h1/bio use the `nb` filter (non-breaking spaces so "я Михайло" never splits); bio_1 `*channel*` becomes a link via the `bio` filter.
- UPDATE (owner on a 21:9 PC): home pack rows = collage (SQUARE big slider + up to 3-4 bot videos beside it, up to 2 below) next to a frameless Telegram-message-style text (`.msg`: bold title, text, "N LUTs / versions", numbered monospace list in the SAME format as the bot's `numbered_columns` (2 columns from 8 looks), price, "≈ N ⭐ per LUT", "Save X%", "Pack only" strings copied from the bot's texts) + full-width Buy button below. No "View" link: packs are fully described on home (pack pages still exist). Singles = Ko-fi-like 3-column cards (photo, title, 2-line description, price, NO buy button). `.wrap` is 1360px from 1500px up; hero h1 is sized to stay on one line.
- FINAL pack look (owner gave a reference of a cabin-rental site): compact rows in a 980px column (`.packs-wrap`), thin dividers, alternating. Collage 430px = big 4:5 slider + 2 smaller bot videos beside it + up to 3 more in a row below; text column = h3, muted description, "N LUTs / versions", numbered monospace list (bot format), price + "≈ N ⭐ per LUT · Save X%", compact amber Buy button. No Telegram bubble, no frame, no View link. Text column is sticky on desktop.
- PACKS PANEL (owner): the pack rows sit inside one framed warm-brown panel (`.packs-panel`, #17130e, 28px radius) that shades the page; text column copies the bot card (bot `desc` lines, "N LUT / versions", `pre`-style numbered block with blue left bar and `</>`, price with the custom animated violet star `star_fx`, "≈ N ⭐ за LUT", bold "Економія X%…", "Окремо не продаються…", "Оплачуючи, ви приймаєте умови" linking /legal/terms). NO emoji anywhere on the site (stars are SVG, `test_no_emoji_anywhere_on_the_home_page`). No quote and no "the more you take" line under Packs. Hero h1 is two lines (`h1` filter splits at the first comma).
- Bio shows the channel audience LIVE (2026-12-02): bot `catalog.json` `channel_members` (`getChatMemberCount`, bot cache 60 s). Bio = thousands to the hundred, rounded DOWN, no dot (`members_short`: 6956 → "6,9 тисячі" / "6.9K", plurals per language); the channel window shows the exact number (`members_exact`). `s.js` polls `/luts/channel.json` every 60 s and swaps both in place. Below 1000 or unknown → text without a number. Never inflate it.
- PROOF BADGE = channel views, not people: `count_reach` sums all post views from t.me/s (paged via `?before=`) minus 300 subscriber views per post (owner's estimate), recounted every 12 h in a background thread, `reach_label` rounds down (1 000 000+). Seed `REACH_SEED` until the first count.
- HOME SERVER WIRING: the site container joins the bot's docker network `lut_bot_default` and reads `LUTS_CATALOG_URL=http://lut-bot:8080/public/catalog.json` (the Funnel URL is unreachable from inside Docker, the site silently served the seed). Browser-side calls must stay same-origin: `LUTS_EVENT_URL=/public/event`, activity via `/public/activity.json` (tunnel routes `/public/*` to the bot). Never leak the internal URL to the page.
- LIVE TOASTS: `s.js` shows bot activity (Starter claims, purchases; admin/test buys hidden). `who` = Telegram first name only (bot `services/web_site._display_name`: first word, plain letters of living scripts, junk like "Noname" dropped), otherwise the initial + "***". Never @username/surname/id; privacy page says so.
- LIQUID GLASS (owner asked for Apple-like glass on 2026-12-02, overrides "no frosted glass" below for these controls only): section nav pill (`.lq-pill`, WAAPI flow in `liquid()`), footer language capsule (spring follower), language dropdown, glass secondary buttons/slider tags, Telegram header disc. Amber `.btn-primary` keeps its look; hover = glint sweep (`background-position` on a 250% tile inside `border-radius: inherit` pseudos, never a transformed box: square corners). Prices `$X / N★` with the bold skewed `.pr-sep` slash. Desktop channel = `.ch-grid` (600px chat + sticky `.ch-why` column: why subscribe + Starter −30% offer); posts show albums and inline buttons.
- COLLAGE RULES (owner): collage height == text column height (desktop: `.pack-row` `align-items: stretch`, collage `height: 100%`, no sticky). Side column holds bot videos at their NATURAL aspect (`luts.SIDE_WIDTH`/`SIDE_BUDGET` pick how many fit, rest go to a bottom row); `object-fit: contain` so phone screen recordings show the whole app menu. A single vertical video gets two equal columns (`collage-tall`). Videos are the bot's cuts IN FULL (no time limit; `sync_site_media.py` bumps `KEY_SUFFIX` to bust the immutable cache when encoding changes).
- LOGO: the header mark and `static/luts/favicon.svg` are a vector copy of the LUT button from the Blackmagic Camera app (white rounded outline, light grey face, bold black "LUT" letters, darker offset card behind). Header text is `T.brand_short` ("@blackmagicamera").
