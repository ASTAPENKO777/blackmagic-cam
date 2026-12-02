"""Тексти магазину /luts. EN — основа; інші мови додаються в TEXT[lang], відсутні ключі беруться з EN.

Правило: тут немає цін у $ (поки немає оплати карткою — див. luts.CARD_ENABLED) і жодних обіцянок, яких не має каталог.
"""
import json
import os

LUT_LANGS = ("en", "uk", "ru", "ar", "fa", "es", "fr", "id")
RTL = {"ar", "fa"}
NAMES = {"en": "English", "uk": "Українська", "ru": "Русский", "ar": "العربية", "fa": "فارسی", "es": "Español",
         "fr": "Français", "id": "Bahasa Indonesia"}
I18N_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "luts_i18n")

EN = {
    "brand": "@blackmagicamera LUTs",
    "brand_short": "@blackmagicamera",
    "nav_channel": "Channel",
    "nav_free": "Free Starter",
    "nav_guides": "Guides",
    "prod_title": "{title} LUT for Blackmagic Camera ({versions})",
    "free_page_title": "Free Starter pack: free LUTs for iPhone and Blackmagic Camera",
    "lang_label": "Language",
    "title_home": "LUTs for iPhone and Blackmagic Camera: Rec.709 and Apple Log",
    "desc_home": "Cinematic LUTs I grade with every day. Made for Blackmagic Camera on iPhone, in Rec.709 and Apple Log. Free Starter pack included.",
    "h1": "Hi, I'm Mykhailo.",
    "bio_1": "Almost two years in Blackmagic Camera. I run *@blackmagicamera* and shoot everything on iPhone.",
    "bio_1_n": 'Almost two years in Blackmagic Camera. I run *@blackmagicamera*, followed by more than {n} people, and shoot everything on iPhone.',
    "bio_2": "I skipped the long road of learning to color-grade in post. Learned to shoot in maximum quality from the first frame, with presets called LUTs. The color is on the screen while I film.",
    "bio_3": "Every look in this shop is my own work, built and checked on my own footage, in Rec.709 and Apple Log. I sell only what I shoot with myself.",
    "bio_4": "What I learned about shooting and color, I share: in the channel, in the free Starter pack, in the bot. Questions about any file reach me directly.",
    "quote": "The shot is finished before you hit record.",
    "cta_all": "See all looks",
    "cta_channel": "Telegram channel",
    "cta_free": "Get free Starter",
    "drag": "Drag",
    "before": "LUT OFF",
    "after": "LUT ON",
    "kicker": "LUTs for Blackmagic Camera · iPhone & Android",
    "work_title": "LUTs in action",
    "work_sub": "The same videos you see in the bot. Real footage, no stock.",
    "work_alt": "LUT demo clip",
    "per_lut": '≈ {per} ⭐ per LUT',
    "save": 'Save {pct}% vs. buying one by one',
    "pack_only": 'Not sold separately. Pack only.',
    "lut_count": '{count} LUTs',
    "pay_note": 'By paying, you accept {terms}',
    "terms_link": 'the terms',
    "price": "Price",
    "prev": "Previous",
    "next": "Next",
    "slider_label": "Compare before and after",
    "proof_1": "Almost 2 years",
    "proof_2_v": "{n} views",
    "proof_2": "of my LUT footage",
    "proof_3_v": "Own LUTs",
    "proof_3_l": "Checked on my footage",
    "proof_4_v": "Any video",
    "proof_4": "normal and Apple Log",
    "portrait_alt": "Mykhailo, creator of the @blackmagicamera LUTs",
    "strip_1": "Color right in the frame",
    "strip_2": "For the Blackmagic Camera app",
    "strip_3": "Installs in 30 seconds",
    "strip_4": "Free updates for packs",
    "packs": "Packs",
    "packs_sub": "The more you take, the less each look costs.",
    "singles": "Single looks",
    "singles_sub": "One look. Take only the color you like.",
    "looks_n": "{n} looks",
    "look_1": "1 look",
    "best_value": "Best value",
    "only_in_pack": "Only in this pack",
    "buy_tg": "Buy in Telegram",
    "pay_card": "Pay by card · {usd}",
    "pay_stars": "Pay with Stars · {stars} ⭐",
    "pay_crypto": "Pay with crypto USDT",
    "stars_note": "Card, Apple Pay, Google Pay, Telegram Stars or crypto. The files arrive in Telegram.",
    "o_waiting": "Waiting for payment",
    "o_waitingNote": "Pay in @CryptoBot. This page updates by itself. After payment @CryptoBot shows the button to open our bot.",
    "o_payBtn": "Pay in @CryptoBot",
    "o_orUsdt": "Or send USDT straight to the address",
    "o_network": "Network",
    "o_amount": "Send exactly",
    "o_address": "Address",
    "o_memo": "MEMO (required)",
    "o_memoNote": "Without the MEMO the payment is lost.",
    "o_exact": "The amount must be exact: that is how we recognise your payment. If your exchange takes a fee, add it on top. This page updates by itself a few minutes after the transfer.",
    "o_copy": "Copy",
    "o_copied": "Copied",
    "o_left": "Invoice valid for {t}",
    "o_paid": "Payment received",
    "o_getBtn": "Get LUTs in Telegram",
    "o_getNote": "One-time link. Open it in the Telegram account that should receive the LUTs.",
    "o_claimed": "Already received in Telegram",
    "o_openBot": "Open the bot",
    "o_claimedNote": "The LUTs are in the bot chat. All purchases: /my",
    "o_expired": "The invoice has expired",
    "o_expiredNote": "Nothing was charged. Choose the look again to get a new invoice.",
    "o_notFound": "Order not found.",
    "o_back": "All LUTs",
    "o_netErr": "This network is unavailable right now. Choose another one.",
    "o_cardBtn": "Pay by card",
    "o_cardNote": "Visa, Mastercard, Apple Pay, Google Pay. Taxes included. After payment Telegram opens with your LUTs.",
    "o_cardErr": "Card payment is unavailable right now. Try again in a minute or pay with crypto.",
    "o_orCrypto": "Or pay with crypto",
    "o_off": "Payments are paused. Try again later.",
    "o_rate": "Too many invoices. Try again in an hour.",
    "o_err": "Could not create the invoice. Try again in a minute.",
    "buy_tg_stars": "Buy in Telegram · {stars} ⭐",
    "buy_short": "Buy · {stars} ⭐",
    "view": "View",
    "versions": "Versions",
    "what_inside": "What's inside",
    "sold_alone": "Also sold on its own",
    "how_title": "Install in 30 seconds",
    "how_steps": [
        "Save the zip to Files.",
        "Blackmagic Camera → LUTs Manager → Import LUT.",
        "Open the LUTs folder, Select All, tap Open.",
        "Tap the LUT button and pick your look.",
    ],
    "how_more": "Full guide with screenshots",
    "who_title": "Who makes these",
    "who_text": "I run @blackmagicamera. I shoot on iPhone in Blackmagic Camera, and these are the LUTs I use on my own footage. I grade by eye on the phone screen, so what you see while filming is what you keep.",
    "who_link": "Follow the channel",
    "cmp_title": "Rec.709 or Apple Log?",
    "cmp_709_h": "Rec.709",
    "cmp_709_p": "Normal iPhone video. Pick this if you film in the default mode. The look is ready the moment you apply it.",
    "cmp_log_h": "Apple Log",
    "cmp_log_p": "Flat footage with more room to grade. Pick this on iPhone 15 Pro and newer when you record in Apple Log.",
    "cmp_more": "Which one should I use?",
    "free_title": "Free Starter pack",
    "free_card_d": "{n} free LUTs",
    "free_text": "{n} free LUTs for subscribers of @blackmagicamera. Subscribe to the channel and the bot sends them right away.",
    "free_cta": "Get free Starter",
    "free_credit": "Starter looks are CC0 works of their authors and are credited in the pack.",
    "posts_title": "Fresh from the channel",
    "posts_sub": "More than {n} people already follow @blackmagicamera",
    "posts_cta": "Subscribe",
    'bio_1_live': 'Almost two years in Blackmagic Camera. I run *@blackmagicamera*, followed by {n} people right now, and shoot everything on iPhone.',
    'ch_why_title': 'Why join the channel',
    'ch_why': [['Giveaways', 'LUT giveaways run only for channel subscribers.'], ['New looks first', 'New LUTs and real frames land in the channel before anywhere else.'], ['Free Starter', 'Subscribe and the bot sends {n} free LUTs right away.']],
    'ch_offer_k': 'New in the bot',
    'ch_offer_t': 'on any pack for 48 hours',
    'ch_offer_s': 'Claim the free Starter and the price drops by itself. Once per person.',
    "live_buy": "bought in the bot",
    "live_free": "claimed in the bot",
    "live_free_lines": ["channel subscriber", "{n} LUTs as a gift", "received in the bot"],
    "live_close": "Close",
    "faq_who": "Mykhailo answers",
    "faq_hint": "Pick a question",
    "faq_title": "Questions",
    "faq": [
        ("Which apps does it work in?", "The .cube files are made for Blackmagic Camera on iPhone and Android. They also load in CapCut, VN, LumaFusion and DaVinci Resolve."),
        ("How do I get the files after buying?", "Pay by card, with Stars or with crypto. The .cube files arrive in the Telegram bot right away. You can send them again any time from /my."),
        ("Does it work on Android?", "Yes. Blackmagic Camera has an Android version and reads the same .cube files."),
        ("Can I use the LUTs in commercial work?", "Yes, in your own photos and videos, including paid client work. You can't share or resell the files."),
        ("What if a file doesn't work?", "Write to /paysupport in the bot. You get another version or a refund."),
        ("Are updates free?", "Yes. If I add looks to a pack you own, they arrive for free."),
    ],
    "foot_shop": "Shop",
    "foot_help": "Help",
    "foot_legal": "Legal",
    "foot_support": "Support in the bot",
    "foot_collab": "Collaboration",
    "foot_tag": "Cinematic LUTs for Blackmagic Camera on iPhone and Android. Color right in the frame.",
    "footer_disclaimer": "Not affiliated with Blackmagic Design. Blackmagic Camera is a trademark of its owner; the name is used only to say which app the files are made for.",
    "terms": "Terms", "privacy": "Privacy", "refund": "Refunds", "license": "License",
    "free_look": "Free",
    "inapp": "Open this page in Safari or Chrome for the smoothest checkout.",
    "back_all": "All looks",
    "not_found": "This look is not in the shop right now.",
    "guide_h": "How to install",
    "guides": "Guides",
    "updated": "Updated",
}

_cache: dict = {}


def load(lang: str) -> dict:
    """Переклад мови з luts_i18n/<lang>.json (порожньо, якщо файла немає)."""
    if lang not in _cache:
        try:
            with open(os.path.join(I18N_DIR, f"{lang}.json"), encoding="utf-8") as handle:
                _cache[lang] = json.load(handle)
        except OSError:
            _cache[lang] = {}
    return _cache[lang]


def text(lang: str) -> dict:
    """Словник інтерфейсу для мови: ключі, яких немає в перекладі, беруться з англійської."""
    return {**EN, **load(lang).get("ui", {})}


def translated() -> list[str]:
    """Мови з готовим перекладом (англійська завжди): лише їх віддаємо в hreflang і sitemap."""
    return [code for code in LUT_LANGS if code == "en" or load(code).get("ui")]
