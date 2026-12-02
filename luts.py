"""Магазин LUT на /luts. Каталог і ціни — з бота (public/catalog.json); сторінка не робить жодних записів.

Оплата як у боті: картка (Creem), зірки (кнопка в бот), крипта (@CryptoBot / USDT на адресу). Замовлення, картку і
крипту веде API бота /shop/api/* на тому ж домені (luts.zatyag.shop: тунель шле /shop/api, /pay, /public на бота);
сторінка замовлення /luts/order/<token> лише малює статус (static/luts/js/pay.js). LUTS_CARD_ENABLED=0 → лише зірки.
"""
import hashlib
import html
import json
import os
import re
import threading
import time

import requests
from markupsafe import Markup, escape
from flask import Blueprint, Response, abort, current_app, g, redirect, render_template, request

import luts_content as content
from luts_media import MEDIA, PAIRS
from luts_text import LUT_LANGS, NAMES, RTL, text, translated

bp = Blueprint("luts", __name__)

CATALOG_URL = os.environ.get("LUTS_CATALOG_URL", "https://homeserver.tail185505.ts.net/public/catalog.json")
# Куди БРАУЗЕР шле події й бере живі сповіщення (activity.json). На luts.zatyag.shop це той самий домен (/public/* тунель веде
# на бота), тож без CORS; адреса каталогу тут не годиться: сервер ходить у бота по внутрішній мережі Docker.
EVENT_URL = os.environ.get("LUTS_EVENT_URL") or CATALOG_URL.rsplit("/", 1)[0] + "/event"
CARD_ENABLED = os.environ.get("LUTS_CARD_ENABLED", "1").lower() in ("1", "true", "yes")  # оплата на сайті
LEGAL_BASE = os.environ.get("LUTS_LEGAL_BASE", "https://luts.zatyag.shop")  # /terms /privacy /refund (Creem), сторінки бота
LEGAL_REDIRECT = ("terms", "privacy", "refund")
HOME_HOSTS = {h.strip() for h in os.environ.get("LUTS_HOME_HOSTS", "luts.zatyag.shop").split(",") if h.strip()}
TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{16,40}")
CACHE_SECONDS = 60
RETRY_SECONDS = 30  # після збою бота — пауза перед наступною спробою
PAGE_CACHE = "public, max-age=0, s-maxage=3600, stale-while-revalidate=86400"
OTHER_LANGS = "uk,ru,ar,fa,es,fr,id"
_cache: dict = {"data": None, "etag": None, "at": 0.0}


def _seed() -> dict:
    with open(os.path.join(current_app.static_folder, "luts", "catalog_seed.json"), encoding="utf-8") as handle:
        return json.load(handle)


def get_catalog() -> dict:
    """Каталог з бота: кеш на 60 с, при збої бота — останній вдалий, а на холодному старті — знімок із репозиторію."""
    now = time.time()
    if _cache["data"] and now - _cache["at"] < CACHE_SECONDS:
        return _cache["data"]
    try:
        headers = {"If-None-Match": _cache["etag"]} if _cache["etag"] and _cache["data"] else {}
        resp = requests.get(CATALOG_URL, headers=headers, timeout=2)
        if resp.status_code == 304 and _cache["data"]:
            _cache["at"] = now
        elif resp.status_code == 200 and resp.json().get("items"):
            _cache.update(data=resp.json(), etag=resp.headers.get("ETag"), at=now)
        else:
            raise ValueError(resp.status_code)
    except (requests.RequestException, ValueError):
        # Бот (домашній сервер) недоступний: 30 с віддаємо останній вдалий каталог без очікування,
        # інакше кожен запит чекав би таймаут, і перевірка здоров'я Fly «вбивала» б увесь сайт.
        _cache["at"] = now - CACHE_SECONDS + RETRY_SECONDS
    if not _cache["data"]:
        _cache.update(data=_seed(), etag=None, at=now - CACHE_SECONDS + 10)  # знімок: пробуємо бота знову за 10 с
    return _cache["data"]


CHANNEL_FEED = "https://t.me/s/blackmagicamera"
POSTS_TTL, POSTS_RETRY = 90, 120   # «чат» на сайті майже наживо: не частіше ніж раз на 90 с ходимо в Telegram
_posts: dict = {"at": -POSTS_TTL, "data": None}


def _tg_text(fragment: str) -> str:
    """HTML тексту поста з Telegram → чистий текст з переносами (емодзі лишаються символами)."""
    fragment = re.sub(r"<br\s*/?>", "\n", fragment)
    fragment = re.sub(r'<i class="emoji"[^>]*><b>(.*?)</b></i>', r"\1", fragment, flags=re.S)
    text = html.unescape(re.sub(r"<[^>]+>", "", fragment))
    return re.sub(r"[ \t]+", " ", re.sub(r"\n{3,}", "\n\n", text)).strip()


def _bg(block: str, cls: str) -> list[str]:
    """URL картинок із background-image у елементах класу cls (Telegram дає їх як //cdn… або https://cdn…)."""
    return ["https://" + m for m in re.findall(rf"{cls}[^>]*background-image:url\('(?:https?:)?//([^']+)'\)", block)]


def _buttons(block: str) -> list[dict]:
    """Кнопки під постом (inline-клавіатура з t.me/s): лише https-посилання, текст як є."""
    out = []
    for m in re.finditer(r'<a class="tgme_widget_message_inline_button[^"]*" href="(https://[^"]+)"[^>]*>\s*<span[^>]*>(.*?)</span>', block, re.S):
        out.append({"href": html.unescape(m.group(1)), "text": _tg_text(m.group(2))})
    return out


def parse_channel(page: str, limit: int = 20) -> dict | None:
    """Публічна сторінка t.me/s/<канал> → шапка каналу й останні пости для «чату» на сайті.
    Пости з текстом або медіа, від старших до новіших; реакції з кількістю, перегляди, час."""
    posts = []
    for block in page.split('<div class="tgme_widget_message_wrap')[1:]:
        post = re.search(r'data-post="(\w+)/(\d+)"', block)
        if not post:
            continue
        body = re.search(r'<div class="tgme_widget_message_text[^>]*>(.*?)</div>', block, re.S)
        text = _tg_text(body.group(1)) if body else ""
        video = re.search(r'<video[^>]+src="(https://[^"]+)"', block)
        thumbs = _bg(block, "tgme_widget_message_video_thumb")
        photos = _bg(block, "tgme_widget_message_photo_wrap")
        reactions = []
        for r in re.finditer(r'<span class="tgme_reaction( tgme_reaction_paid)?">(.*?)</span>', block, re.S):
            inner = r.group(2)
            count = re.search(r"([\d.,]+[KM]?)\s*$", re.sub(r"<[^>]+>", "", inner).strip())
            img = re.search(r"background-image:url\('(?:https?:)?(//telegram\.org/img/emoji/[^']+)'\)", inner)
            char = re.search(r"<b>(.*?)</b>", inner)
            if count:
                reactions.append({"paid": bool(r.group(1)), "img": "https:" + img.group(1) if img else "",
                                  "char": html.unescape(char.group(1)) if char else "", "n": count.group(1)})
        buttons = _buttons(block)
        if not text and not video and not photos:
            continue
        when = re.search(r'<time datetime="([^"]+)"', block)
        views = re.search(r'tgme_widget_message_views">([^<]+)<', block)
        dt = when.group(1) if when else ""
        posts.append({"id": int(post.group(2)), "url": f"https://t.me/{post.group(1)}/{post.group(2)}", "text": text,
                      "video": video.group(1) if video else None, "poster": (thumbs or [None])[0],
                      "photo": None if video else (photos or [None])[0], "photos": [] if video else photos[:4],
                      "buttons": buttons, "reactions": reactions,
                      "views": views.group(1).strip() if views else "", "dt": dt, "day": dt[:10], "time": dt[11:16]})
    if not posts:
        return None
    title = re.search(r'tgme_channel_info_header_title"><span dir="auto">(.*?)</span>', page)
    avatar = re.search(r'tgme_page_photo_image[^>]*><img src="(https://[^"]+)"', page)
    subs = re.search(r'counter_value">([^<]+)</span>\s*<span class="counter_type">subscribers', page)
    return {"title": html.unescape(title.group(1)) if title else "@blackmagicamera", "avatar": avatar.group(1) if avatar else "",
            "subs": subs.group(1) if subs else "", "posts": posts[-limit:]}


# «1 000 000+ переглядів»: сума переглядів УСІХ постів каналу (t.me/s, сторінками через ?before=) мінус ~300 переглядів
# підписників на кожен пост (оцінка власника: підписники дивляться ~300, решта = трафік з TikTok). Це ПЕРЕГЛЯДИ, не люди:
# Telegram рахує перегляд на пост, одна людина гортає десятки постів. Перерахунок раз на 12 год у фоні, сторінку не гальмує.
REACH_SUBS_PER_POST = 300
REACH_TTL = 12 * 3600
REACH_SEED = 1_001_414   # знято 2026-12-02: 72 пости, 1 023 014 переглядів − 72 × 300
_reach: dict = {"at": 0.0, "value": REACH_SEED, "busy": False}


def _views(value: str) -> int:
    value = value.strip().replace(",", ".")
    mult = {"K": 1_000, "M": 1_000_000}.get(value[-1:].upper(), 1)
    return int(float(value[:-1] if mult > 1 else value) * mult)


def count_reach(fetch=None, pages: int = 40) -> int | None:
    """Сума переглядів усіх постів мінус перегляди підписників; None, якщо Telegram не віддав жодного поста."""
    fetch = fetch or (lambda url: requests.get(url, timeout=5, headers={"User-Agent": "Mozilla/5.0"}).text)
    views: dict[int, int] = {}
    before = None
    for _ in range(pages):
        page = fetch(CHANNEL_FEED + (f"?before={before}" if before else ""))
        for block in page.split('<div class="tgme_widget_message_wrap')[1:]:
            post = re.search(r'data-post="\w+/(\d+)"', block)
            seen = re.search(r'tgme_widget_message_views">([^<]+)<', block)
            if post and seen:
                views[int(post.group(1))] = _views(seen.group(1))
        ids = [int(i) for i in re.findall(r'data-post="\w+/(\d+)"', page)]
        if not ids or min(ids) == before or min(ids) <= 1:
            break
        before = min(ids)
    if not views:
        return None
    return max(0, sum(views.values()) - REACH_SUBS_PER_POST * len(views))


def channel_reach() -> int:
    """Останнє пораховане значення одразу; якщо воно старше 12 год, перерахунок іде окремим потоком (у тестах — ні)."""
    if time.time() - _reach["at"] > REACH_TTL and not _reach["busy"] and not current_app.testing:
        _reach["busy"] = True

        def work():
            try:
                value = count_reach()
                if value:
                    _reach["value"] = value
            except Exception:  # noqa: BLE001 — Telegram недоступний: лишаємо попереднє число
                pass
            finally:
                _reach.update(at=time.time(), busy=False)

        threading.Thread(target=work, daemon=True).start()
    return _reach["value"]


def reach_label(value) -> str | None:
    """Гарне кругле число, завжди ВНИЗ: до мільйона — до тисячі (106 000), від мільйона — до сотні тисяч (1 000 000)."""
    if not isinstance(value, int) or value < 1000:
        return None
    step = 100_000 if value >= 1_000_000 else 1000
    return f"{value // step * step:,}".replace(",", "\u00a0")


def channel_feed() -> dict | None:
    """Кеш 90 с; Telegram недоступний — лишаємо останній вдалий, а якщо його нема, блок не показується."""
    now = time.time()
    if now - _posts["at"] < POSTS_TTL:
        return _posts["data"]
    try:
        resp = requests.get(CHANNEL_FEED, timeout=2.5, headers={"User-Agent": "Mozilla/5.0"})
        data = parse_channel(resp.text) if resp.status_code == 200 else None
    except requests.RequestException:
        data = None
    if data:
        _posts.update(data=data, at=now)
    else:
        _posts["at"] = now - POSTS_TTL + POSTS_RETRY
    return _posts["data"]


def tg_text(value: str) -> Markup:
    """Текст поста: екрануємо, посилання й @згадки клікабельні, переноси рядків зберігаємо."""
    out = str(escape(value))
    out = re.sub(r"(https?://[^\s<]+)", r'<a href="\1" rel="noopener nofollow">\1</a>', out)
    out = re.sub(r"(?<![\w/])@(\w{4,32})", r'<a href="https://t.me/\1" rel="noopener">@\1</a>', out)
    return Markup(out.replace("\n", "<br>"))


def site_media(items: list[dict]) -> list[dict]:
    """Медіа бота → легкі копії сайту (scripts/sync_site_media.py): те саме кадрування, менший розмір.
    Якщо копії ще немає (щойно додане в боті), лишається оригінал із бота."""
    result, seen = [], set()
    for media in items:
        match = re.search(r"/media/(\d+)\.", media["url"])
        entry = MEDIA.get(int(match.group(1))) if match else None
        if entry:
            if entry["key"] in seen:
                continue
            seen.add(entry["key"])
            base = f"/static/luts/media/{entry['key']}"
            row = {"video": entry["video"], "url": base + (".mp4" if entry["video"] else ".webp"),
                   "poster": base + ".webp", "w": entry["w"], "h": entry["h"], "local": True}
            if entry.get("start"):  # запис екрана: з цієї секунди LUT увімкнений, картки й плитки грають лише «ON»
                row["start"] = entry["start"]
            if entry.get("before"):  # чистий ролик: є плоска версія «до» для слайдера на відео
                row["before"] = f"/static/luts/media/{entry['before']}.mp4"
                row["bposter"] = f"/static/luts/media/{entry['before']}.webp"
            result.append(row)
        else:
            result.append({"video": media["video"], "url": media["url"], "poster": None, "w": 720, "h": 900, "local": False})
    return result


def _field(item: dict, lang: str, key: str, default: str = "") -> str:
    value = (item["i18n"].get(lang) or {}).get(key) or (item["i18n"].get("en") or {}).get(key) or default
    return value.replace(" — ", ", ").replace("—", ",")


SIDE_WIDTH = 172     # px: ширина колонки відео збоку від великого фото (430 px колаж)
SIDE_BUDGET = 430     # px: скільки висоти колонка відео може зайняти
COLUMNS_FROM = 8      # як у боті: від 8 LUT список у дві колонки
COLUMNS_WIDTH = 52    # символів у рядку двох колонок


def numbered_block(names: list[str], lang: str) -> str:
    """Пронумерований список «що всередині» тим самим форматом, що в боті (handlers/catalog.numbered_columns):
    моноширинний блок, номери праворуч вирівняні, від 8 LUT дві колонки згори вниз (RTL-мови: одна колонка)."""
    digits = len(str(len(names)))
    cells = [f"{i:>{digits}}. {name}" for i, name in enumerate(names, 1)]
    if len(names) >= COLUMNS_FROM and lang not in RTL:
        rows = (len(cells) + 1) // 2
        left, right = cells[:rows], cells[rows:]
        right = [""] * (rows - len(right)) + right
        width = max(len(c) for c in left)
        if width + 2 + max((len(c) for c in right), default=0) <= COLUMNS_WIDTH:
            return "\n".join((left[r].ljust(width) + "  " + right[r]).rstrip() for r in range(rows))
    return "\n".join(cells)


def view_items(catalog: dict, lang: str = "en") -> dict:
    """Паки й окремі LUT для шаблонів: з каталогу + наш текст про пак."""
    copy = content.for_lang(lang)["packs"]
    packs, singles = [], []
    for item in catalog["items"]:
        row = {**item, "title": _field(item, lang, "title", item["slug"].replace("_", " ").title()),
               "desc": _field(item, lang, "desc"), "media": site_media(item["media"])}
        if item["kind"] == "pack":
            row.update(copy.get(item["slug"], {}))
            row["lead_tall"] = bool(row["media"]) and row["media"][0]["h"] > row["media"][0]["w"]
            row["pair_meta"] = row.get("pair")
            packs.append(row)
        else:
            row["pair_meta"] = PAIRS.get(item["slug"])
            singles.append(row)
    packs.sort(key=lambda r: r["sort"])
    seen_clips, work = set(), []
    for pack in packs:  # портфоліо: відео паків з бота, без повторів
        for m in pack["media"]:
            if m["video"] and m["url"] not in seen_clips:
                seen_clips.add(m["url"])
                work.append(m)
    sold_alone = {slug for pack in packs for slug in pack["looks"]}
    by_slug = {s["slug"]: s for s in singles}
    for pack in packs:
        names = pack.get("look_names") or {}
        pack["per"] = round(pack["price_stars"] / pack["count"]) if pack["count"] > 1 else None
        alone_prices = [by_slug[slug]["price_stars"] for slug in pack["looks"] if slug in by_slug]
        total = sum(alone_prices)
        pack["save"] = round((1 - pack["price_stars"] / total) * 100) if len(alone_prices) == pack["count"] and total > pack["price_stars"] else None

        def look_title(slug: str) -> str:
            data = names.get(slug) or {}
            return (data.get(lang) or data.get("en") or {}).get("title") or slug.replace("_", " ").title()

        pack["inside"] = [by_slug.get(slug) or {"slug": slug, "title": look_title(slug), "alone": False} for slug in pack["looks"]]
        for look in pack["inside"]:
            look.setdefault("alone", True)
        pack["has_alone"] = any(look["alone"] for look in pack["inside"])
        pack["code"] = numbered_block([look["title"] for look in pack["inside"]], lang)
        # колаж: велике (відео-слайдер LUT OFF/ON з чистого ролика, інакше фото-слайдер, інакше перше відео)
        # і під ним відео-плитки, обрізані без бокового меню камери, на всю плитку
        big = next((m for m in pack["media"] if m.get("before")), None)
        if big is None and pack.get("big_clip"):  # ролик з іншого товару, що ідентичний фото-слайдеру цього паку
            extra = site_media([{"url": f"/media/{pack['big_clip']}.mp4", "video": True}])[0]
            big = extra if extra.get("before") else None
        pack["big_video"] = big
        rest = [m for m in pack["media"] if m["video"] and not (big and m["url"] == big["url"]) and m["w"] > m["h"]]
        if big is None and not pack.get("pair_meta") and rest:
            pack["big_video"] = rest.pop(0)
        pack["tiles"] = rest[:4]
    big_urls = {p["big_video"]["url"] for p in packs if p.get("big_video")}
    for p in packs:  # відео, що вже стало великим в іншому паку, не повторюємо плиткою
        p["tiles"] = [m for m in p["tiles"] if m["url"] not in big_urls]
    hero_pool = [m for p in packs for m in p["media"] if m.get("before") and m["h"] > m["w"] and m is not p.get("big_video")]
    hero_clip = hero_pool[0] if hero_pool else None
    return {"hero_clip": hero_clip, "work": work, "packs": packs, "singles": singles, "by_slug": {i["slug"]: i for i in packs + singles}, "alone": sold_alone}


def _lang(lang: str) -> str:
    return lang if lang in LUT_LANGS else "en"


def _base_ctx(lang: str, **extra) -> dict:
    lang = _lang(lang)
    catalog = get_catalog()

    def u(path: str = "", target: str | None = None) -> str:
        code = target or lang
        return ("/luts" if code == "en" else f"/{code}/luts") + path

    base = current_app.config.get("LUTS_BASE_URL", "")
    path = request.path
    sub = path.split("/luts", 1)[1] if "/luts" in path else ""  # шлях без префікса мови: однаковий у всіх мов
    done = translated()
    T = text(lang)
    return {
        "pay_t": {k[2:]: v for k, v in T.items() if k.startswith("o_")},
        "lang": lang, "dir": "rtl" if lang in RTL else "ltr", "T": T, "u": u, "bot": catalog["bot"],
        "starter": catalog.get("starter"), "members": members_label(catalog.get("channel_members")), "members_live": members_exact(catalog.get("channel_members")), "members_short": members_short(catalog.get("channel_members"), lang), "users": reach_label(channel_reach()), "card_enabled": CARD_ENABLED, "legal_base": LEGAL_BASE, "event_url": EVENT_URL,
        "translated": lang in done, "year": time.gmtime().tm_year,
        "live_titles": {i["slug"]: _field(i, lang, "title", i["slug"].replace("_", " ").title()) for i in catalog["items"]}, "alternates": done, "sub": sub,
        "switch": [(c, NAMES[c], u(sub, c)) for c in done],
        "base_url": base, "path": path, "pair_url": lambda name, kind, w, ext: f"/static/luts/img/pairs/{name}-{kind}-{w}.{ext}",
        **extra,
    }


def faq_ld(T: dict) -> dict:
    return {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in T["faq"]]}


def _crumbs(ctx: dict, *trail: tuple[str, str]) -> dict:
    items = [(ctx["T"]["brand"], ctx["u"]())] + list(trail)
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": name, "item": ctx["base_url"] + url}
        for i, (name, url) in enumerate(items, 1)]}


def _page(template: str, lang: str, **extra) -> Response:
    ctx = _base_ctx(lang, **extra)
    ctx["ld"] = {"@context": "https://schema.org", "@graph": ctx.pop("graph", lambda c: [])(ctx)}
    resp = Response(render_template(f"luts/{template}", **ctx))
    resp.headers["Cache-Control"] = PAGE_CACHE
    resp.headers["Content-Language"] = ctx["lang"]
    bot_origin = "/".join(CATALOG_URL.split("/")[:3])  # події і медіа йдуть на бота
    resp.headers["Content-Security-Policy"] = (
        f"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' https: data:; "
        f"media-src 'self' {bot_origin} https://*.telesco.pe; connect-src 'self' {bot_origin}; frame-ancestors 'none'; base-uri 'self'; form-action 'none'")
    return resp


def _route(rule: str):
    """Одне правило на англійську (/luts…) і одне з префіксом мови (/<lang>/luts…)."""
    def deco(fn):
        bp.add_url_rule(f"/luts{rule}", endpoint=fn.__name__, view_func=fn, defaults={"lang": "en"})
        bp.add_url_rule(f"/<any({OTHER_LANGS}):lang>/luts{rule}", endpoint=fn.__name__, view_func=fn)
        return fn
    return deco


@_route("")
def home(lang):
    shop = view_items(get_catalog(), lang)
    return _page("home.html", lang, shop=shop, feed=channel_feed(), graph=lambda c: [
        {"@type": "WebSite", "name": c["T"]["brand"], "url": c["base_url"] + c["u"]()},
        {"@type": "Person", "@id": c["base_url"] + "/luts#author", "name": "Mykhailo", "jobTitle": "LUT creator",
         "url": c["base_url"] + c["u"](), "image": c["base_url"] + "/static/luts/img/bust-768.webp",
         "sameAs": ["https://t.me/blackmagicamera"]},
    ])


@bp.route("/luts/channel.json")
def channel_json():
    """Свіжий «чат» каналу для живого оновлення на сайті: html стрічки + підпис стану (міняється, коли є нові пости чи цифри)."""
    feed = channel_feed()
    if not feed:  # Telegram недоступний: віддаємо хоча б живе число підписників
        members = members_exact(get_catalog().get("channel_members"))
        return Response(json.dumps({"members": members, "members_n": get_catalog().get("channel_members")} if members else {}), mimetype="application/json", headers={"Cache-Control": "no-store"})
    html_list = render_template("luts/_channel.html", feed=feed)
    sig = hashlib.sha1(json.dumps([[p["id"], p["views"], p["reactions"]] for p in feed["posts"]], sort_keys=True).encode()).hexdigest()[:12]
    members = members_exact(get_catalog().get("channel_members"))
    body = json.dumps({"sig": sig, "ids": [p["id"] for p in feed["posts"]], "html": html_list, "subs": members or feed["subs"], "members": members,
                       "members_n": get_catalog().get("channel_members")})
    return Response(body, mimetype="application/json", headers={"Cache-Control": "public, max-age=0, s-maxage=60"})


@_route("/free")
def free(lang):
    return _page("free.html", lang, graph=lambda c: [_crumbs(c, (c["T"]["free_title"], c["u"]("/free")))])


@_route("/rec709-vs-log")
def compare(lang):
    page = content.for_lang(lang)["compare"]
    return _page("compare.html", lang, page=page, graph=lambda c: [_crumbs(c, (page["title"], c["u"]("/rec709-vs-log")))])


@_route("/guide/<name>")
def guide(lang, name):
    guides = content.for_lang(lang)["guides"]
    page = guides.get(name)
    if page is None:
        abort(404)
    def graph(c):
        how = {"@type": "HowTo", "name": page["title"], "step": [
            {"@type": "HowToStep", "name": n, "text": d} for n, d, _ in page["steps"]]}
        return [how, _crumbs(c, (page["title"], c["u"](f"/guide/{name}")))]
    return _page("guide.html", lang, page=page, name=name, guides=guides, sizes=content.SHOT_SIZE, graph=graph)


@_route("/order/<token>")
def order(lang, token):
    """Замовлення з сайту (крипта): статус, мережі USDT, кнопка «Отримати в Telegram». Дані малює pay.js."""
    if not TOKEN_RE.fullmatch(token):
        abort(404)
    resp = _page("order.html", lang, token=token)
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Robots-Tag"] = "noindex"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


@bp.before_app_request
def _luts_home():
    """luts.zatyag.shop/ — одразу магазин LUT (головна старого сайту — інструкція для iPhone)."""
    if request.path == "/" and request.host.split(":")[0] in HOME_HOSTS:
        return redirect("/luts" + (f"?{request.query_string.decode()}" if request.query_string else ""), 302)


@_route("/legal/<name>")
def legal(lang, name):
    if name in LEGAL_REDIRECT:  # одні умови для сайту й бота: сторінки, які перевірив Creem (англійською)
        return redirect(f"{LEGAL_BASE}/{name}", 302)
    page = content.for_lang(lang)["legal"].get(name)
    if page is None:
        abort(404)
    return _page("legal.html", lang, page=page, name=name, graph=lambda c: [
        _crumbs(c, (page["title"], c["u"](f"/legal/{name}")))])


@_route("/<slug>")
def product(lang, slug):
    shop = view_items(get_catalog(), lang)
    item = shop["by_slug"].get(slug)
    if item is None:
        abort(404)
    parents = [p for p in shop["packs"] if slug in p["looks"]] if item["kind"] == "look" else []
    def graph(c):
        photo = next((m["url"] for m in item["media"] if not m["video"]), None)
        photo = (c["base_url"] + photo) if photo and photo.startswith("/") else photo
        product_ld = {"@type": "Product", "name": item["title"], "brand": {"@type": "Brand", "name": "@blackmagicamera"},
                      "description": item.get("tagline") or item["desc"] or item["title"],
                      "category": "LUT", **({"image": photo} if photo else {})}
        return [product_ld, _crumbs(c, (item["title"], c["u"](f"/{slug}")))]
    return _page("product.html", lang, item=item, shop=shop, parents=parents, graph=graph)


def sitemap_entries(base_url: str) -> list[tuple[str, str, list[tuple[str, str]]]]:
    """(url, пріоритет, [(hreflang, url)]) для /sitemap.xml: усі мови з готовим перекладом."""
    shop = view_items(get_catalog())
    done = translated()
    paths = ["", "/free", "/rec709-vs-log"] + [f"/guide/{n}" for n in content.GUIDES]
    paths += [f"/{slug}" for slug in shop["by_slug"]] + [f"/legal/{n}" for n in content.LEGAL if n not in LEGAL_REDIRECT]
    def url(code: str, p: str) -> str:
        return f"{base_url}{'/luts' if code == 'en' else f'/{code}/luts'}{p}"

    return [(url(code, p), "0.9" if p in ("", "/free") else "0.7", [(c, url(c, p)) for c in done] + [("x-default", url("en", p))])
            for p in paths for code in done]


STAR_SVG = '<svg class="star" viewBox="0 0 86 82" aria-hidden="true"><use href="#tg-star" fill="currentColor"/></svg>'  # офіційна форма зірки Telegram Stars, колір кнопки


def usd(cents) -> str:
    """399 → «$3.99», 3900 → «$39»."""
    if not cents:
        return ""
    return "$" + f"{int(cents) / 100:.2f}".removesuffix(".00")


def star(value) -> Markup:
    """⭐ у тексті кнопки замінюємо на SVG-зірку: емодзі виглядають по-різному на різних пристроях."""
    return Markup(str(escape(value)).replace("⭐", STAR_SVG))


_SHORT = re.compile(r"(?<!\w)(\w{1,3}) +", re.UNICODE)


def nb(value) -> Markup:
    """Нерозривні пробіли: короткі слова («я», «в», «I'm») не лишаються на кінці рядка, а останнє слово не стоїть самотнім."""
    text = str(escape(value))
    text = _SHORT.sub(lambda m: m.group(1) + "\u00a0", text)
    return Markup(re.sub(r" +(\S+)$", "\u00a0\\1", text))


def bio(value) -> Markup:
    """*слово* у біографії стає посиланням на канал."""
    channel = "https://t.me/blackmagicamera"
    text = str(nb(value))
    return Markup(re.sub(r"\*(.+?)\*", f'<a href="{channel}" rel="noopener">\\1</a>', text))


def users_label(count) -> str | None:
    """«6 000+ людей користуються моїми LUT»: тут округлення вниз до тисячі, щоб число завжди було правдою."""
    if not isinstance(count, int) or count < 1000:
        return None
    return f"{count // 1000 * 1000:,}".replace(",", "\u00a0")


def members_exact(count) -> str | None:
    """Живий лічильник підписників: точне число з бота (Bot API, оновлюється щохвилини), групи розрядів через нерозривний пробіл."""
    if not isinstance(count, int) or count < 1:
        return None
    return f"{count:,}".replace(",", "\u00a0")


# Біографія: підписники в тисячах із точністю до сотні, округлення ВНИЗ (6 956 → «6,9 тисячі»), щоб число завжди було правдою.
# Ті самі правила повторює s.js (shortMembers), коли оновлює число наживо.
_K_UNIT = {"en": "K", "es": "\u00a0mil", "fr": "\u00a0k", "id": "\u00a0rb", "ar": "\u00a0ألف", "fa": "\u00a0هزار"}
_K_PLURAL = {"uk": ("тисяча", "тисячі", "тисяч"), "ru": ("тысяча", "тысячи", "тысяч")}


def members_short(count, lang: str = "en") -> str | None:
    if not isinstance(count, int) or count < 1000:
        return None
    tenths = count // 100   # 6956 → 69 (= 6,9 тис.)
    whole = tenths % 10 == 0
    number = str(tenths // 10) if whole else f"{tenths // 10}{'.' if lang in ('en', 'ar', 'fa') else ','}{tenths % 10}"
    if lang in _K_PLURAL:
        one, few, many = _K_PLURAL[lang]
        k = tenths // 10
        word = few if not whole else one if k % 10 == 1 and k % 100 != 11 else few if 2 <= k % 10 <= 4 and not 12 <= k % 100 <= 14 else many
        return f"{number}\u00a0{word}"
    return number + _K_UNIT.get(lang, "K")


LIVE_N = '<span class="live-n" data-live-subs data-lang="{lang}"><bdi>{n}</bdi></span>'


def bio_live(value, n, lang="en") -> Markup:
    """Біографія з живим числом підписників: {n} стає лічильником, який s.js оновлює щохвилини."""
    marked = bio(str(value).replace("{n}", "\x00"))
    return Markup(str(marked).replace("\x00", LIVE_N.format(n=escape(n), lang=escape(lang))))


def members_label(count) -> str | None:
    """Підписники каналу для біографії: округлюємо ВНИЗ до 500 («понад 6 500»), щоб число завжди було правдою."""
    if not isinstance(count, int) or count < 1000:
        return None
    return f"{count // 500 * 500:,}".replace(",", "\u00a0")


STAR_FX = '<svg class="star-fx" viewBox="0 0 88 84" aria-hidden="true"><use href="#tg-star-gold"/></svg>'  # офіційна золота зірка Telegram Stars


def star_fx(value) -> Markup:
    """⭐ у ціні пака: власна зірка з градієнтом і тихим блиском (замість емодзі)."""
    return Markup(str(escape(value)).replace("⭐", STAR_FX))


def h1_lines(value) -> Markup:
    """«Привіт, я Михайло.» у два рядки: слово привітання окремо, ім'я окремо (ділимо за першою комою)."""
    text = str(value)
    match = re.search(r"[,،]\s+", text)
    if not match:
        return nb(text)
    head, tail = text[: match.end()].rstrip(), text[match.end():]
    return Markup(f'<span class="h1-l">{escape(head)}</span><span class="h1-l">{nb(tail)}</span>')


def desc_lines(value: str) -> list[str]:
    """Опис пака з бота: рядки й « / » розбиваємо на окремі рядки (як у картці бота)."""
    return [part.strip() for line in value.split("\n") for part in line.split(" / ") if part.strip()]


def register(app, base_url: str = "") -> None:
    app.jinja_env.filters["star_fx"] = star_fx
    app.jinja_env.filters["tg_text"] = tg_text
    app.jinja_env.filters["h1"] = h1_lines
    app.jinja_env.filters["lines"] = desc_lines
    app.jinja_env.filters["star"] = star
    app.jinja_env.filters["usd"] = usd
    app.jinja_env.filters["nb"] = nb
    app.jinja_env.filters["bio"] = bio
    app.jinja_env.filters["bio_live"] = bio_live
    app.config["LUTS_BASE_URL"] = base_url  # абсолютні canonical, hreflang і og:image
    app.register_blueprint(bp)
