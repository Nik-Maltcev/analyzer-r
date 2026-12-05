"""Programmatic SEO clustering, metadata generation, and SQLite builder."""

from __future__ import annotations

import collections
import csv
import json
import math
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.data.tickers import CRYPTO_TICKERS, RU_TICKERS, STOCK_TICKERS

CATEGORY_MAP: dict[str, tuple[str, str]] = {
    "Криптовалюты": ("crypto", "Криптовалюты"),
    "Акции РФ (Мосбиржа)": ("ru", "Акции РФ (Мосбиржа)"),
    "Акции США и мира": ("stocks", "Акции США и мира"),
    "Трейдинг / Скринеры / Корреляция": ("trading", "Трейдинг и скринеры"),
    "Фондовый рынок и аналитика (Общее)": ("market", "Фондовый рынок"),
}

CATEGORY_META: dict[str, dict[str, str]] = {
    "crypto": {
        "label": "Криптовалюты",
        "db_market": "crypto",
        "title": "Криптовалюты: котировки, прогнозы и парные сигналы — MEANX",
        "description": "Аналитика криптовалют, котировки, корреляции и сигналы парного трейдинга по Z-score в терминале MEANX.",
    },
    "ru": {
        "label": "Акции РФ (Мосбиржа)",
        "db_market": "ru",
        "title": "Акции РФ (Мосбиржа): котировки, дивиденды и парный трейдинг — MEANX",
        "description": "Котировки акций Мосбиржи, дивидендная аналитика, корреляции и статистический арбитраж в MEANX.",
    },
    "stocks": {
        "label": "Акции США и мира",
        "db_market": "stocks",
        "title": "Акции США и ETF: аналитика, котировки и парный трейдинг — MEANX",
        "description": "Котировки и аналитика акций США и ETF, корреляции пар и сигналы возврата к среднему в MEANX.",
    },
    "trading": {
        "label": "Трейдинг и скринеры",
        "db_market": "crypto",
        "title": "Трейдинг, скринеры, корреляция и парный трейдинг — MEANX",
        "description": "Руководства по парному трейдингу, коинтеграции, Z-score, техническому анализу и скринерам рынка.",
    },
    "market": {
        "label": "Фондовый рынок",
        "db_market": "ru",
        "title": "Фондовый рынок и аналитика активов — MEANX",
        "description": "Справочник инвестора и трейдера: разбор терминов, фундаментальный и статистический анализ рынков.",
    },
}

INTENT_MAP: dict[str, tuple[str, str]] = {
    "Страница актива / Котировки и стоимость": ("quotes", "Котировки и стоимость"),
    "Дивидендная аналитика и прогноз": ("dividends", "Дивиденды и выплаты"),
    "Прогноз / Рост или падение": ("forecast", "Прогноз и сценарии"),
    "Технический анализ и график": ("tech", "Технический анализ и график"),
    "Подтверждение идеи (Стоит ли покупать)": ("buy", "Стоит ли покупать"),
    "Скринер / Корреляция / Парный трейдинг": ("screener", "Скринер и парный трейдинг"),
    "Фундаментальный анализ и оценка": ("fundamental", "Фундаментальный анализ"),
    "Аналитический обзор актива": ("overview", "Аналитический обзор"),
}

COMPETITOR_NOISE_PATTERNS = [
    r"\bдигаш\w*",
    r"\bdigash\b",
    r"\bbybit\b",
    r"\bбай\s*бит\w*",
    r"\bbinance\b",
    r"\bбинанс\w*",
    r"\bokx\b",
    r"\bbingx\b",
    r"\btradingview\b",
    r"\bтрейдинг\s*вью\b",
    r"\bsmart[\s-]?lab\b",
    r"\bсмартлаб\w*",
    r"\binvesting\.com\b",
    r"\bcoinmarketcap\b",
    r"\bcoingecko\b",
    r"\bfinrange\b",
    r"\bbeststocks\b",
    r"\bforklog\b",
    r"\bbeincrypto\b",
    r"\bбкс\b",
    r"\bфинам\b",
    r"\bальфа\s*инвест\w*",
    r"\bтинькофф\s*инвест\w*",
    r"\bсбер\s*инвест\w*",
    r"\bвтб\s*мои\s*инвест\w*",
    r"\bгазпромбанк\s*инвест\w*",
]
COMPETITOR_NOISE_RE = re.compile("|".join(COMPETITOR_NOISE_PATTERNS), re.IGNORECASE)
TICKER_PAREN_RE = re.compile(r"\(([A-Z0-9._-]+)\)")

STOPWORDS_RU = {
    "в", "во", "на", "и", "с", "со", "по", "для", "от", "до", "из", "к", "ко", "о", "об",
    "за", "при", "как", "что", "это", "где", "когда", "почему", "сколько", "какой", "какие",
    "какая", "ли", "или", "не", "у", "про", "над", "под", "без", "через", "после", "перед",
    "между", "все", "всё", "онлайн", "сегодня", "сейчас", "год", "года", "году", "2023",
    "2024", "2025", "2026", "2027", "рублях", "руб", "долларах", "usd", "рф", "россии",
    "российских", "бесплатно", "простыми", "словами", "стоит", "можно", "нужно", "лучшие",
    "лучших", "список", "топ", "самые", "рейтинг", "таблица", "сайте", "сайт", "официальный",
}

TRANSLIT_MAP = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu",
    "я": "ya",
}

SEO_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS seo_pages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    slug            TEXT NOT NULL,
    category        TEXT NOT NULL,
    category_label  TEXT NOT NULL,
    intent_slug     TEXT NOT NULL,
    intent_label    TEXT NOT NULL,
    asset_name      TEXT,
    ticker          TEXT,
    db_ticker       TEXT,
    db_market       TEXT,
    h1              TEXT NOT NULL,
    title           TEXT NOT NULL,
    meta_desc       TEXT NOT NULL,
    primary_keyword TEXT NOT NULL,
    keywords_json   TEXT NOT NULL,
    faq_json        TEXT NOT NULL,
    keyword_count   INTEGER NOT NULL,
    total_wordstat  INTEGER NOT NULL,
    max_wordstat    INTEGER NOT NULL,
    priority_score  REAL NOT NULL,
    publish_wave    INTEGER NOT NULL,
    updated_at      TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (category, slug)
);
CREATE INDEX IF NOT EXISTS idx_seo_pages_wave
    ON seo_pages(publish_wave, priority_score DESC);
CREATE INDEX IF NOT EXISTS idx_seo_pages_cat_wave
    ON seo_pages(category, publish_wave, priority_score DESC);
CREATE INDEX IF NOT EXISTS idx_seo_pages_ticker
    ON seo_pages(db_ticker);
"""


def _build_ticker_lookup() -> dict[str, tuple[str, str]]:
    """Map bare ticker symbol -> (db_ticker, db_market)."""
    lookup: dict[str, tuple[str, str]] = {}
    for sym in CRYPTO_TICKERS:
        base = sym.split("/")[0].upper()
        lookup[base] = (sym, "crypto")
    for sym in RU_TICKERS:
        lookup[sym.upper()] = (sym, "ru")
    for sym in STOCK_TICKERS:
        lookup[sym.upper()] = (sym, "stocks")
    return lookup


TICKER_LOOKUP = _build_ticker_lookup()


def slugify_ru(text: str, max_len: int = 72) -> str:
    """Convert Russian/English text to a clean URL-safe ASCII slug."""
    out = []
    for ch in text.lower():
        if ch in TRANSLIT_MAP:
            out.append(TRANSLIT_MAP[ch])
        elif ch.isascii() and (ch.isalnum() or ch in ("-", "_")):
            out.append(ch)
        else:
            out.append("-")
    slug = re.sub(r"-+", "-", "".join(out)).strip("-")
    if len(slug) > max_len:
        slug = slug[:max_len].rstrip("-")
    return slug or "page"


def stem_ru(word: str) -> str:
    """Lightweight Russian suffix stemmer for clustering similar queries."""
    if len(word) <= 3:
        return word
    for suffix in (
        "ами", "ями", "ому", "ему", "ого", "его", "ими", "ыми",
        "ции", "ция", "ний", "ния", "ов", "ев", "ей", "ам", "ям",
        "ах", "ях", "ом", "ем", "ой", "ую", "юю", "ий", "ый",
        "ая", "яя", "ое", "ее", "ие", "ые", "ть", "ся",
        "а", "я", "ы", "и", "у", "ю", "е", "о",
    ):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def topic_signature(query: str) -> str:
    """Build a canonical 2-stem signature to merge close synonyms/word-order variants."""
    tokens = re.findall(r"[a-zа-яё0-9]+", query.lower())
    clean = [stem_ru(t) for t in tokens if t not in STOPWORDS_RU and len(t) >= 2]
    if not clean:
        clean = tokens[:2]
    top_stems = sorted(set(clean), key=lambda x: (-len(x), x))[:2]
    return " ".join(sorted(top_stems))


def _safe_int(val: Any) -> int:
    try:
        return int(float(val or 0))
    except (TypeError, ValueError):
        return 0


def _capitalize_phrase(text: str) -> str:
    text = text.strip()
    if not text:
        return text
    return text[0].upper() + text[1:]


def _resolve_db_ticker(asset_name: str | None, category: str) -> tuple[str | None, str | None, str | None]:
    """Return (raw_ticker, db_ticker, db_market) for an asset string like 'Bitcoin (BTC)'."""
    if not asset_name or asset_name == "Общий рынок / Мульти-актив":
        return None, None, None
    m = TICKER_PAREN_RE.search(asset_name)
    if not m:
        return None, None, None
    raw = m.group(1).upper()
    if category == "crypto" and f"{raw}/USD" in CRYPTO_TICKERS:
        return raw, f"{raw}/USD", "crypto"
    if category == "ru" and raw in RU_TICKERS:
        return raw, raw, "ru"
    if category == "stocks" and raw in STOCK_TICKERS:
        return raw, raw, "stocks"
    if raw in TICKER_LOOKUP:
        db_ticker, db_market = TICKER_LOOKUP[raw]
        return raw, db_ticker, db_market
    return raw, None, None


def _build_copy(
    *,
    category: str,
    category_label: str,
    intent_slug: str,
    intent_label: str,
    asset_name: str | None,
    ticker: str | None,
    db_ticker: str | None,
    primary_kw: str,
    keywords: list[dict[str, Any]],
) -> tuple[str, str, str, list[dict[str, str]]]:
    """Generate H1, SEO title, meta description, and structured FAQ."""
    pk_cap = _capitalize_phrase(primary_kw)

    if asset_name and ticker:
        intent_h1 = {
            "quotes": f"{asset_name}: котировки, цена и парный анализ",
            "dividends": f"{asset_name}: дивиденды, доходность и рыночная динамика",
            "forecast": f"{asset_name}: прогноз, волатильность и статистические сигналы",
            "tech": f"{asset_name}: технический анализ, график и Z-score спредов",
            "buy": f"{asset_name}: стоит ли покупать — оценка риска и корреляций",
            "screener": f"{asset_name}: скринер корреляций и парный трейдинг",
            "fundamental": f"{asset_name}: фундаментальный обзор и рыночные метрики",
            "overview": f"{asset_name}: аналитический обзор актива",
        }.get(intent_slug, f"{asset_name}: {intent_label.lower()}")
        h1 = intent_h1
        title = f"{h1} | MEANX"
        live_part = (
            f"Актуальная цена {ticker}, коинтегрированные пары, Z-score и исторический бэктест."
            if db_ticker
            else f"Аналитика по активу {asset_name}, ключевые факторы и сравнение с рынком."
        )
        meta_desc = f"{h1}. {live_part} Разбор запросов и сигналы в терминале MEANX."
    else:
        h1 = pk_cap
        title = f"{pk_cap} — {intent_label.lower()} | MEANX"
        meta_desc = (
            f"{pk_cap}: практический разбор по теме «{category_label}». "
            f"Метрики, корреляции, ответы на частые вопросы и инструменты MEANX."
        )

    # Trim title/description to SEO-safe lengths
    if len(title) > 78:
        title = title[:75].rstrip() + "..."
    if len(meta_desc) > 165:
        meta_desc = meta_desc[:162].rstrip() + "..."

    # Build 3-5 useful FAQ items grounded in real cluster queries
    faqs: list[dict[str, str]] = []
    seen_q: set[str] = set()

    question_starters = ("как ", "что ", "где ", "когда ", "почему ", "сколько ", "стоит ", "какие ", "какой ")
    question_kws = [
        k["q"] for k in keywords
        if any(k["q"].lower().startswith(p) for p in question_starters)
    ]

    for q_text in question_kws[:3]:
        q_norm = q_text.strip().lower()
        if q_norm in seen_q:
            continue
        seen_q.add(q_norm)
        q_formatted = _capitalize_phrase(q_text.rstrip("?")) + "?"
        if asset_name and db_ticker:
            ans = (
                f"Для оценки запроса «{q_text}» по {asset_name} в терминале MEANX используются "
                f"актуальные котировки ({db_ticker}), расчёт скользящего Z-score (окно 120 дней), "
                f"проверка коинтеграции с коррелированными бумагами и out-of-sample бэктест с учётом комиссий."
            )
        elif asset_name:
            ans = (
                f"При анализе «{q_text}» по активу {asset_name} важно учитывать не только текущую цену, "
                f"но и волатильность сектора «{category_label}», корреляцию с лидерами рынка и режим риска."
            )
        else:
            ans = (
                f"По теме «{q_text}» в разделе «{category_label}» MEANX помогает перейти от субъективных "
                f"прогнозов к статистическим метрикам: корреляции, коинтеграции, Z-score отклонениям "
                f"и оценке периода полураспада спреда (halflife)."
            )
        faqs.append({"q": q_formatted, "a": ans})

    # Always include at least 2 structured FAQs
    if len(faqs) < 2:
        if asset_name and db_ticker:
            faqs.append({
                "q": f"Как использовать {asset_name} в парном трейдинге?",
                "a": (
                    f"В MEANX для {db_ticker} автоматически проверяется коинтеграция (тест Энгла–Грейнджера, "
                    f"p-value ≤ 0.01) со всеми активами рынка. Сигнал формируется при отклонении спреда |Z| ≥ 2 "
                    f"с контролем стабильности на окнах 60/120/252 дней."
                ),
            })
        else:
            faqs.append({
                "q": f"Как применять «{pk_cap}» на практике?",
                "a": (
                    f"Используйте скринер и сигналы MEANX в категории «{category_label}»: "
                    f"отслеживайте аномальные расхождения коррелированных активов, проверяйте "
                    f"исторический win-rate и оценивайте риск до входа в позицию."
                ),
            })

    faqs.append({
        "q": "Как часто обновляются данные и сигналы в MEANX?",
        "a": (
            "Дневные котировки и матрица коинтегрированных пар пересчитываются автоматически каждый день, "
            "а спотовые цены криптовалют обновляются в реальном времени 24/7."
        ),
    })

    return h1, title, meta_desc, faqs[:5]


@dataclass
class ClusterStats:
    total_input_rows: int
    filtered_noise_rows: int
    total_pages: int
    live_data_pages: int
    waves_count: int
    by_category: dict[str, int]


def build_seo_database(
    csv_path: str | Path,
    db_path: str | Path,
    *,
    wave_size: int = 500,
    min_singleton_wordstat: int = 10,
    max_keywords_per_page: int = 40,
) -> ClusterStats:
    """Cluster semantic core CSV and write structured programmatic SEO pages to SQLite."""
    csv_path = Path(csv_path)
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    total_input = len(rows)
    noise_count = 0

    asset_groups: dict[tuple[str, str, str], list[dict[str, str]]] = collections.defaultdict(list)
    multi_groups: dict[tuple[str, str, str], list[dict[str, str]]] = collections.defaultdict(list)

    for r in rows:
        q = (r.get("Запрос (Ключевая фраза)") or "").strip()
        if not q or COMPETITOR_NOISE_RE.search(q):
            noise_count += 1
            continue

        ws_base = _safe_int(r.get("Wordstat (Базовая)"))
        ws_exact = _safe_int(r.get("!Wordstat (Точная)"))
        if ws_base == 0 and ws_exact == 0:
            noise_count += 1
            continue

        market_raw = (r.get("Рынок / Категория") or "").strip()
        intent_raw = (r.get("Тип страницы / Интент") or "").strip()
        asset_raw = (r.get("Актив / Тикер") or "").strip()

        cat_slug, _ = CATEGORY_MAP.get(market_raw, ("market", "Фондовый рынок"))
        intent_slug, _ = INTENT_MAP.get(intent_raw, ("overview", "Аналитический обзор"))

        if asset_raw and asset_raw != "Общий рынок / Мульти-актив":
            _, _, resolved_market = _resolve_db_ticker(asset_raw, cat_slug)
            if resolved_market in CATEGORY_META:
                cat_slug = resolved_market
            asset_groups[(cat_slug, asset_raw, intent_slug)].append(r)
        else:
            sig = topic_signature(q)
            multi_groups[(cat_slug, intent_slug, sig)].append(r)

    pages: list[dict[str, Any]] = []
    used_slugs: set[tuple[str, str]] = set()

    def _unique_slug(category: str, base_slug: str) -> str:
        cand = base_slug
        idx = 2
        while (category, cand) in used_slugs:
            cand = f"{base_slug}-{idx}"
            idx += 1
        used_slugs.add((category, cand))
        return cand

    def _add_cluster(
        *,
        cat_slug: str,
        intent_slug: str,
        asset_name: str | None,
        cluster_rows: list[dict[str, str]],
    ) -> None:
        # Deduplicate keywords inside cluster, sorted by exact Wordstat desc
        dedup: dict[str, dict[str, Any]] = {}
        for r in cluster_rows:
            q = (r.get("Запрос (Ключевая фраза)") or "").strip()
            q_low = q.lower()
            ws = _safe_int(r.get("!Wordstat (Точная)"))
            base = _safe_int(r.get("Wordstat (Базовая)"))
            if q_low not in dedup or ws > dedup[q_low]["ws"]:
                dedup[q_low] = {"q": q, "ws": ws, "base": base}

        kw_list = sorted(dedup.values(), key=lambda x: (-x["ws"], -x["base"], len(x["q"])))
        if not kw_list:
            return

        primary_kw = kw_list[0]["q"]
        total_ws = sum(k["ws"] for k in kw_list)
        max_ws = kw_list[0]["ws"]
        kw_count = len(kw_list)

        cat_label = CATEGORY_META[cat_slug]["label"]
        intent_label = dict(INTENT_MAP.values()).get(intent_slug, "Обзор")
        raw_ticker, db_ticker, db_market = _resolve_db_ticker(asset_name, cat_slug)

        if asset_name and raw_ticker:
            base_slug = slugify_ru(f"{raw_ticker.lower()}-{intent_slug}")
        else:
            base_slug = slugify_ru(primary_kw)

        slug = _unique_slug(cat_slug, base_slug)
        h1, title, meta_desc, faqs = _build_copy(
            category=cat_slug,
            category_label=cat_label,
            intent_slug=intent_slug,
            intent_label=intent_label,
            asset_name=asset_name,
            ticker=raw_ticker,
            db_ticker=db_ticker,
            primary_kw=primary_kw,
            keywords=kw_list[:max_keywords_per_page],
        )

        # Priority score: favor live DB assets + trading/screener core + search demand
        priority = math.log1p(total_ws) * 10.0 + math.log1p(kw_count) * 4.0
        if db_ticker:
            priority += 80.0
        if cat_slug == "trading" or intent_slug == "screener":
            priority += 50.0
        if asset_name:
            priority += 20.0

        pages.append({
            "slug": slug,
            "category": cat_slug,
            "category_label": cat_label,
            "intent_slug": intent_slug,
            "intent_label": intent_label,
            "asset_name": asset_name,
            "ticker": raw_ticker,
            "db_ticker": db_ticker,
            "db_market": db_market,
            "h1": h1,
            "title": title,
            "meta_desc": meta_desc,
            "primary_keyword": primary_kw,
            "keywords_json": json.dumps(kw_list[:max_keywords_per_page], ensure_ascii=False),
            "faq_json": json.dumps(faqs, ensure_ascii=False),
            "keyword_count": kw_count,
            "total_wordstat": total_ws,
            "max_wordstat": max_ws,
            "priority_score": round(priority, 3),
        })

    for (cat_slug, asset_raw, intent_slug), grp in asset_groups.items():
        _add_cluster(
            cat_slug=cat_slug,
            intent_slug=intent_slug,
            asset_name=asset_raw,
            cluster_rows=grp,
        )

    for (cat_slug, intent_slug, _sig), grp in multi_groups.items():
        max_ws = max(_safe_int(r.get("!Wordstat (Точная)")) for r in grp)
        if len(grp) < 2 and max_ws < min_singleton_wordstat:
            continue
        _add_cluster(
            cat_slug=cat_slug,
            intent_slug=intent_slug,
            asset_name=None,
            cluster_rows=grp,
        )

    # Sort globally by priority_score descending and assign publish waves
    pages.sort(key=lambda p: (-p["priority_score"], -p["total_wordstat"], p["slug"]))
    for idx, page in enumerate(pages):
        page["publish_wave"] = (idx // max(1, wave_size)) + 1

    # Write atomically into a fresh SQLite DB
    tmp_path = db_path.with_suffix(".db.tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    conn = sqlite3.connect(str(tmp_path))
    try:
        conn.executescript(SEO_SCHEMA_SQL)
        conn.executemany(
            """
            INSERT INTO seo_pages (
                slug, category, category_label, intent_slug, intent_label,
                asset_name, ticker, db_ticker, db_market,
                h1, title, meta_desc, primary_keyword,
                keywords_json, faq_json, keyword_count,
                total_wordstat, max_wordstat, priority_score, publish_wave
            ) VALUES (
                :slug, :category, :category_label, :intent_slug, :intent_label,
                :asset_name, :ticker, :db_ticker, :db_market,
                :h1, :title, :meta_desc, :primary_keyword,
                :keywords_json, :faq_json, :keyword_count,
                :total_wordstat, :max_wordstat, :priority_score, :publish_wave
            )
            """,
            pages,
        )
        conn.commit()
    finally:
        conn.close()

    tmp_path.replace(db_path)

    by_cat = dict(collections.Counter(p["category"] for p in pages))
    live_count = sum(1 for p in pages if p["db_ticker"])
    waves = max((p["publish_wave"] for p in pages), default=0)
    return ClusterStats(
        total_input_rows=total_input,
        filtered_noise_rows=noise_count,
        total_pages=len(pages),
        live_data_pages=live_count,
        waves_count=waves,
        by_category=by_cat,
    )
