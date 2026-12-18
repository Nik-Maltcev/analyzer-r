"""Repository and localized content builders for international pSEO (15.4k pages) & BOFU blog (48 articles)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import aiosqlite

from app.config import get_settings
from app.db.database import get_connection

PSEO_LOCALES: tuple[str, ...] = ("en", "de", "fr", "es")

# Native DE / FR / ES titles for all 15 Trading Calculators and 30 Quant Screeners
# (overrides EN fallback H1_Title from the Semrush matrix CSV for higher local CTR).
LOCALIZED_PSEO_TITLES: dict[str, dict[str, str]] = {
    # 15 Trading Calculators
    "average-down-calculator": {
        "de": "Aktien-Nachkaufen & Durchschnittskurs-Rechner (DCA)",
        "fr": "Calculateur de Prix Moyen d'Achat & Moyenne à la Baisse (DCA)",
        "es": "Calculadora de Precio Promedio de Acciones (Promediar a la Baja)",
    },
    "beta-hedge-ratio": {
        "de": "Pairs-Trading Beta & Hedge-Ratio-Rechner",
        "fr": "Calculateur de Bêta & Hedge Ratio pour Pairs Trading",
        "es": "Calculadora de Beta y Hedge Ratio para Pairs Trading",
    },
    "cointegration-zscore-calculator": {
        "de": "Pairs-Trading Spread- & Z-Score-Rechner (Kointegration)",
        "fr": "Calculateur de Spread & Z-Score Pairs Trading (Cointégration)",
        "es": "Calculadora de Spread y Z-Score Pairs Trading (Cointegración)",
    },
    "kelly-criterion-calculator": {
        "de": "Kelly-Kriterium Rechner: Optimale Positionsgröße berechnen",
        "fr": "Calculateur Critère de Kelly : Taille de Position Optimale",
        "es": "Calculadora Criterio de Kelly: Tamaño Óptimo de Posición",
    },
    "leverage-hebel-calculator": {
        "de": "Hebel-Rechner (Leverage) & Liquidationspreis-Rechner",
        "fr": "Calculateur d'Effet de Levier & Prix de Liquidation",
        "es": "Calculadora de Apalancamiento y Precio de Liquidación",
    },
    "max-drawdown-recovery": {
        "de": "Max-Drawdown-Rechner & erforderliche Erholung in %",
        "fr": "Calculateur de Drawdown Max & Récupération Nécessaire (%)",
        "es": "Calculadora de Drawdown Máximo y Recuperación Necesaria (%)",
    },
    "position-size-crypto": {
        "de": "Krypto-Positionsgrößen- & Hebel-Rechner",
        "fr": "Calculateur de Taille de Position Crypto & Levier",
        "es": "Calculadora de Tamaño de Posición Cripto y Apalancamiento",
    },
    "position-size-forex": {
        "de": "Forex-Positionsgrößen- & Pip-Risiko-Rechner",
        "fr": "Calculateur de Taille de Position Forex & Risque par Pip",
        "es": "Calculadora de Tamaño de Posición Forex y Riesgo por Pip",
    },
    "position-size-futures": {
        "de": "Futures-Positionsgrößen-Rechner (Tick-Wert & Risiko)",
        "fr": "Calculateur de Taille de Position Futures (Valeur du Tick)",
        "es": "Calculadora de Tamaño de Posición Futuros (Valor del Tick)",
    },
    "position-size-stocks": {
        "de": "Aktien-Positionsgrößen-Rechner (Risiko % & Stop-Loss)",
        "fr": "Calculateur de Taille de Position Actions (Risque % & Stop-Loss)",
        "es": "Calculadora de Tamaño de Posición en Acciones (Riesgo % y Stop-Loss)",
    },
    "risk-reward-ratio": {
        "de": "Chance-Risiko-Verhältnis (CRV) & Erwartungswert-Rechner",
        "fr": "Calculateur de Ratio Risque/Rendement & Espérance Mathématique",
        "es": "Calculadora de Ratio Riesgo-Beneficio y Esperanza Matemática",
    },
    "sharpe-sortino-calculator": {
        "de": "Sharpe- & Sortino-Ratio Rechner für Trading-Strategien",
        "fr": "Calculateur de Ratio de Sharpe & Sortino pour Stratégies",
        "es": "Calculadora de Ratio Sharpe y Sortino para Estrategias",
    },
    "stock-correlation-calculator": {
        "de": "Aktien- & Portfolio-Korrelationsmatrix-Rechner",
        "fr": "Calculateur de Matrice de Corrélation Actions & Portefeuille",
        "es": "Calculadora de Matriz de Correlación de Acciones y Cartera",
    },
    "stock-profit-return-calculator": {
        "de": "Aktien-Gewinn-, Rendite- (ROI) & Drawdown-Rechner",
        "fr": "Calculateur de Profit, ROI & Drawdown sur Actions",
        "es": "Calculadora de Beneficio, ROI y Drawdown en Acciones",
    },
    "stock-sparplan-compounding": {
        "de": "Aktien-Sparplan- & Zinseszins-Rechner",
        "fr": "Calculateur d'Épargne en Actions & Intérêts Composés",
        "es": "Calculadora de Plan de Inversión en Acciones e Interés Compuesto",
    },
    # 30 Quant Screeners
    "bank-pairs-screener": {
        "de": "US- & EU-Bankaktien Pairs-Trading-Screener",
        "fr": "Screener Pairs Trading Actions Bancaires US & Europe",
        "es": "Screener de Pairs Trading de Bancos EE.UU. y Europa",
    },
    "cac-40-screener": {
        "de": "CAC-40 Aktien-Screener (Frankreich · Quant-Statistik)",
        "fr": "Screener Actions CAC 40 (France · Z-Score & Volatilité)",
        "es": "Screener de Acciones CAC 40 (Francia · Análisis Cuantitativo)",
    },
    "crypto-btc-correlation": {
        "de": "Krypto-Screener: Altcoins mit höchster & niedrigster BTC-Korrelation",
        "fr": "Screener Crypto : Altcoins les Plus & Moins Corrélés au BTC",
        "es": "Screener Cripto: Altcoins con Mayor y Menor Correlación con BTC",
    },
    "crypto-mean-reversion": {
        "de": "Krypto Mean-Reversion- & Extrem-Z-Score-Screener",
        "fr": "Screener Crypto Mean Reversion & Z-Score Extrême",
        "es": "Screener Cripto de Reversión a la Media y Z-Score Extremo",
    },
    "crypto-oversold-rsi": {
        "de": "Überverkaufte Kryptowährungen Screener (4H & Tages-RSI)",
        "fr": "Screener Cryptos Survendues (RSI 4H & Journalier)",
        "es": "Screener de Criptomonedas Sobrevendidas (RSI 4H y Diario)",
    },
    "crypto-pairs-cointegration": {
        "de": "Kointegrierte Krypto-Paare Screener (BTC/ETH/Altcoins)",
        "fr": "Screener de Paires Crypto Cointégrées (BTC/ETH/Altcoins)",
        "es": "Screener de Pares Cripto Cointegrados (BTC/ETH/Altcoins)",
    },
    "dax-40-screener": {
        "de": "DAX-40 Aktien-Screener (Deutschland · Z-Score & Statistik)",
        "fr": "Screener Actions DAX 40 (Allemagne · Analyse Quantitative)",
        "es": "Screener de Acciones DAX 40 (Alemania · Estadística Cuantitativa)",
    },
    "dividend-pullback-screener": {
        "de": "Überverkaufte Dividenden-Aristokraten Screener (Pullback)",
        "fr": "Screener d'Aristocrates du Dividende Survendus (Pullback)",
        "es": "Screener de Aristócratas del Dividendo Sobrevendidos",
    },
    "energy-pairs-screener": {
        "de": "Energie- & Ölaktien Pairs-Trading-Screener",
        "fr": "Screener Pairs Trading Actions Énergie & Pétrole",
        "es": "Screener de Pares de Acciones de Energía y Petróleo",
    },
    "etf-mean-reversion": {
        "de": "ETF Mean-Reversion- & Sektorrotations-Screener",
        "fr": "Screener ETF Mean Reversion & Rotation Sectorielle",
        "es": "Screener ETF de Reversión a la Media y Rotación Sectorial",
    },
    "euro-stoxx-50-screener": {
        "de": "Euro Stoxx 50 Quant-Screener (Korrelation & Z-Score)",
        "fr": "Screener Quantitatif Euro Stoxx 50 (Corrélation & Z-Score)",
        "es": "Screener Cuantitativo Euro Stoxx 50 (Correlación y Z-Score)",
    },
    "ftse-100-screener": {
        "de": "FTSE-100 Aktien-Screener (Großbritannien · Quant-Labor)",
        "fr": "Screener Actions FTSE 100 (Royaume-Uni · Labo Quant)",
        "es": "Screener de Acciones FTSE 100 (Reino Unido · Análisis Quant)",
    },
    "gap-down-reversion": {
        "de": "Overnight Gap-Down Mean-Reversion Aktien-Screener",
        "fr": "Screener Actions Gap Baissier & Retour à la Moyenne",
        "es": "Screener de Acciones con Gap Bajista y Reversión a la Media",
    },
    "halal-shariah-stock-screener": {
        "de": "Halal- & Scharia-konformer Quant-Aktien-Screener",
        "fr": "Screener d'Actions Quantitatif Halal & Conforme à la Charia",
        "es": "Screener Cuantitativo de Acciones Halal y Sharia",
    },
    "high-volatility-stocks": {
        "de": "Aktien mit hoher Volatilität & ATR-Screener",
        "fr": "Screener d'Actions à Forte Volatilité & ATR",
        "es": "Screener de Acciones de Alta Volatilidad y ATR",
    },
    "ibex-35-screener": {
        "de": "IBEX-35 Aktien-Screener (Spanien · Quant-Analyse)",
        "fr": "Screener Actions IBEX 35 (Espagne · Analyse Quantitative)",
        "es": "Screener de Acciones IBEX 35 (España · Z-Score y Estadística)",
    },
    "low-volatility-stocks": {
        "de": "Aktien mit niedriger Volatilität & hoher Sharpe-Ratio",
        "fr": "Screener d'Actions Faible Volatilité & Haut Ratio de Sharpe",
        "es": "Screener de Acciones de Baja Volatilidad y Alto Ratio Sharpe",
    },
    "mean-reversion-stocks": {
        "de": "Mean-Reversion Aktien-Screener (Extreme Z-Scores)",
        "fr": "Screener Actions Mean Reversion (Z-Scores Extrêmes)",
        "es": "Screener de Acciones de Reversión a la Media (Z-Score Extremo)",
    },
    "momentum-stock-screener": {
        "de": "Momentum- & Ausbruchs-Aktien-Screener (Quant-Filter)",
        "fr": "Screener d'Actions Momentum & Breakout Quantitatif",
        "es": "Screener de Acciones con Alto Momentum y Ruptura",
    },
    "nasdaq-100-screener": {
        "de": "Nasdaq-100 Quantitativer Aktien-Screener",
        "fr": "Screener Quantitatif d'Actions Nasdaq 100",
        "es": "Screener Cuantitativo de Acciones Nasdaq 100",
    },
    "overbought-rsi-stocks": {
        "de": "Am stärksten überkaufte Aktien heute (RSI > 70 Screener)",
        "fr": "Actions les Plus Surachetées Aujourd'hui (Screener RSI > 70)",
        "es": "Acciones Más Sobrecompradas Hoy (Screener RSI > 70)",
    },
    "oversold-rsi-stocks": {
        "de": "Am stärksten überverkaufte Aktien heute (RSI < 30 Screener)",
        "fr": "Actions les Plus Survendues Aujourd'hui (Screener RSI < 30)",
        "es": "Acciones Más Sobrevendidas Hoy (Screener RSI < 30)",
    },
    "pairs-trading-cointegration": {
        "de": "Kointegrierte Aktienpaare Screener (Live Z-Score)",
        "fr": "Screener de Paires d'Actions Cointégrées (Z-Score Live)",
        "es": "Screener de Pares de Acciones Cointegrados (Z-Score en Vivo)",
    },
    "penny-stock-screener": {
        "de": "Liquide Penny-Stocks Volatilitäts-Screener",
        "fr": "Screener de Volatilité Penny Stocks Liquides",
        "es": "Screener de Volatilidad de Penny Stocks Líquidas",
    },
    "pharma-pairs-screener": {
        "de": "Pharma- & Biotech-Aktien Pairs-Trading-Screener",
        "fr": "Screener Pairs Trading Actions Pharma & Biotech",
        "es": "Screener de Pairs Trading de Acciones Pharma y Biotech",
    },
    "semiconductor-pairs-screener": {
        "de": "Halbleiter-Aktien Pairs-Trading & Korrelations-Screener",
        "fr": "Screener Pairs Trading & Corrélation Semi-Conducteurs",
        "es": "Screener de Pares y Correlación de Semiconductores",
    },
    "sp500-mean-reversion": {
        "de": "S&P 500 Mean-Reversion- & Pullback-Screener",
        "fr": "Screener S&P 500 Mean Reversion & Pullback",
        "es": "Screener S&P 500 de Reversión a la Media y Pullback",
    },
    "stock-screener-free": {
        "de": "Kostenloser Quantitativer Aktien-Screener (US & EU)",
        "fr": "Screener d'Actions Quantitatif Gratuit (US & Europe)",
        "es": "Screener Cuantitativo de Acciones Gratis (EE.UU. y Europa)",
    },
    "swing-trading-screener": {
        "de": "Swing-Trading Aktien-Screener (Bollinger & Z-Score)",
        "fr": "Screener d'Actions Swing Trading (Bollinger & Z-Score)",
        "es": "Screener de Acciones para Swing Trading (Bollinger y Z-Score)",
    },
    "undervalued-growth-stocks": {
        "de": "Unterbewertete Wachstumsaktien Quant-Screener",
        "fr": "Screener Quantitatif d'Actions de Croissance Sous-Évaluées",
        "es": "Screener Cuantitativo de Acciones de Crecimiento Infravaloradas",
    },
}


def _localize_pseo_row(row: dict[str, Any]) -> dict[str, Any]:
    loc = str(row.get("locale") or "en").lower()
    if loc != "en" and row.get("url_path"):
        slug = str(row["url_path"]).rstrip("/").split("/")[-1].lower()
        localized = LOCALIZED_PSEO_TITLES.get(slug, {}).get(loc)
        if localized:
            row["h1_title"] = localized
    return row


def _db_path() -> Path:
    return Path(get_settings().intl_pseo_db_path)


async def get_pseo_page_by_path(url_path: str) -> dict[str, Any] | None:
    db_file = _db_path()
    if not db_file.exists():
        return None
    norm = "/" + url_path.strip().lstrip("/")
    async with aiosqlite.connect(str(db_file)) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute(
            "SELECT * FROM intl_pseo_pages WHERE url_path = ? LIMIT 1",
            (norm,),
        )
        row = await cur.fetchone()
        return _localize_pseo_row(dict(row)) if row else None


async def get_pseo_by_locale_and_layer(
    locale: str,
    page_layer: str,
    max_priority: int | None = None,
    limit: int = 24,
) -> list[dict[str, Any]]:
    db_file = _db_path()
    if not db_file.exists():
        return []
    max_p = get_settings().intl_pseo_max_priority if max_priority is None else max_priority
    async with aiosqlite.connect(str(db_file)) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute(
            """
            SELECT url_path, locale, page_layer, sector, entity_ticker, mode,
                   priority, priority_rank, target_keyword, h1_title, app_prefill_url,
                   db_ticker, db_market
            FROM intl_pseo_pages
            WHERE locale = ? AND page_layer = ? AND priority_rank <= ?
            ORDER BY priority_rank ASC, id ASC
            LIMIT ?
            """,
            (locale.lower(), page_layer, max_p, limit),
        )
        return [_localize_pseo_row(dict(r)) for r in await cur.fetchall()]


async def get_related_pseo(page: dict[str, Any], limit: int = 8) -> list[dict[str, Any]]:
    db_file = _db_path()
    if not db_file.exists():
        return []
    async with aiosqlite.connect(str(db_file)) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute(
            """
            SELECT url_path, locale, h1_title, page_layer, sector, priority
            FROM intl_pseo_pages
            WHERE locale = ? AND url_path != ? AND priority_rank <= ?
              AND (sector = ? OR page_layer = ?)
            ORDER BY (sector = ?) DESC, priority_rank ASC, id ASC
            LIMIT ?
            """,
            (
                page["locale"],
                page["url_path"],
                get_settings().intl_pseo_max_priority,
                page["sector"],
                page["page_layer"],
                page["sector"],
                limit,
            ),
        )
        return [_localize_pseo_row(dict(r)) for r in await cur.fetchall()]


_P2_PUBLISHED_CACHE: dict[tuple[str, int], set[str]] = {}


async def _get_published_p2_paths(locale: str, limit: int) -> set[str]:
    loc = locale.lower()
    if limit <= 0 or loc not in PSEO_LOCALES:
        return set()
    key = (loc, limit)
    cached = _P2_PUBLISHED_CACHE.get(key)
    if cached is not None:
        return cached
    db_file = _db_path()
    if not db_file.exists():
        return set()
    async with aiosqlite.connect(str(db_file)) as conn:
        cur = await conn.execute(
            """
            SELECT url_path
            FROM intl_pseo_pages
            WHERE locale = ? AND priority_rank = 3
            ORDER BY (db_ticker IS NOT NULL) DESC, id ASC
            LIMIT ?
            """,
            (loc, limit),
        )
        paths = {str(r[0]) for r in await cur.fetchall()}
    _P2_PUBLISHED_CACHE[key] = paths
    return paths


async def is_pseo_page_published(page: dict[str, Any]) -> bool:
    settings = get_settings()
    rank = int(page.get("priority_rank") or 99)
    if rank <= settings.intl_pseo_max_priority:
        return True
    if rank == 3 and settings.intl_pseo_p2_limit_per_locale > 0:
        allowed = await _get_published_p2_paths(
            str(page.get("locale") or ""),
            settings.intl_pseo_p2_limit_per_locale,
        )
        return str(page.get("url_path") or "") in allowed
    return False


async def get_pseo_sitemap_urls(
    locale: str,
    max_priority: int | None = None,
) -> list[tuple[str, str, str]]:
    """Return list of (url_path, sitemap_priority, changefreq) for published pSEO + BOFU pages."""
    db_file = _db_path()
    if not db_file.exists():
        return []
    loc = locale.lower()
    if loc == "pt-br":
        out: list[tuple[str, str, str]] = []
        async with aiosqlite.connect(str(db_file)) as conn:
            conn.row_factory = aiosqlite.Row
            cur = await conn.execute(
                "SELECT url_path FROM intl_pseo_pages WHERE locale = 'pt-br' ORDER BY id ASC"
            )
            for r in await cur.fetchall():
                out.append((r["url_path"], "0.9", "daily"))
        return out
    if loc not in PSEO_LOCALES:
        return []
    settings = get_settings()
    max_p = settings.intl_pseo_max_priority if max_priority is None else max_priority
    p2_limit = settings.intl_pseo_p2_limit_per_locale if max_priority is None else 0
    out: list[tuple[str, str, str]] = [(f"/{loc}/blog", "0.8", "weekly")]
    async with aiosqlite.connect(str(db_file)) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute(
            "SELECT url_path FROM intl_bofu_articles WHERE locale = ? ORDER BY id ASC",
            (loc,),
        )
        for r in await cur.fetchall():
            out.append((r["url_path"], "0.8", "weekly"))

        cur2 = await conn.execute(
            """
            SELECT url_path, page_layer, priority_rank
            FROM intl_pseo_pages
            WHERE locale = ? AND priority_rank <= ?
            ORDER BY priority_rank ASC, id ASC
            """,
            (loc, max_p),
        )
        for r in await cur2.fetchall():
            layer = r["page_layer"]
            if layer in ("Trading Calculator", "Quant Screener"):
                prio, freq = "0.9", "daily"
            elif r["priority_rank"] == 1:
                prio, freq = "0.8", "daily"
            else:
                prio, freq = "0.6", "weekly"
            out.append((r["url_path"], prio, freq))

        if max_p < 3 and p2_limit > 0:
            cur3 = await conn.execute(
                """
                SELECT url_path
                FROM intl_pseo_pages
                WHERE locale = ? AND priority_rank = 3
                ORDER BY (db_ticker IS NOT NULL) DESC, id ASC
                LIMIT ?
                """,
                (loc, p2_limit),
            )
            for r in await cur3.fetchall():
                out.append((r["url_path"], "0.5", "weekly"))
    return out


async def get_bofu_article_by_path(url_path: str) -> dict[str, Any] | None:
    db_file = _db_path()
    if not db_file.exists():
        return None
    norm = "/" + url_path.strip().lstrip("/")
    async with aiosqlite.connect(str(db_file)) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute(
            "SELECT * FROM intl_bofu_articles WHERE url_path = ? LIMIT 1",
            (norm,),
        )
        row = await cur.fetchone()
        return _localize_pseo_row(dict(row)) if row else None


STAGE_LABELS: dict[str, dict[str, str]] = {
    "en": {"BOFU": "Comparison", "MOFU": "Quant Study", "TOFU": "Methodology"},
    "de": {"BOFU": "Vergleich", "MOFU": "Quant-Studie", "TOFU": "Methodik"},
    "fr": {"BOFU": "Comparatif", "MOFU": "Étude Quant", "TOFU": "Méthodologie"},
    "es": {"BOFU": "Comparativa", "MOFU": "Estudio Quant", "TOFU": "Metodología"},
}


async def list_bofu_articles(locale: str) -> list[dict[str, Any]]:
    db_file = _db_path()
    if not db_file.exists():
        return []
    loc = locale.lower()
    if loc not in PSEO_LOCALES:
        return []
    async with aiosqlite.connect(str(db_file)) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute(
            "SELECT * FROM intl_bofu_articles WHERE locale = ? ORDER BY id ASC",
            (loc,),
        )
        rows = [dict(r) for r in await cur.fetchall()]
    stage_map = STAGE_LABELS.get(loc, STAGE_LABELS["en"])
    for r in rows:
        content = build_bofu_content(r, loc)
        r["title"] = content["title"]
        r["meta_desc"] = content["meta_desc"]
        r["stage_label"] = stage_map.get(str(r.get("funnel_stage") or "").upper(), stage_map["BOFU"])
    return rows


# ---------------------------------------------------------------------------
# Live screener preview (4 visible + 3 blurred paywall rows)
# ---------------------------------------------------------------------------

async def get_screener_preview_rows(page: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Fetch top 7 live statistical pairs from market.db: 4 visible + 3 blurred paywall teaser rows."""
    slug_low = page["url_path"].lower()
    want_crypto = "crypto" in slug_low or "btc" in slug_low or "altcoin" in slug_low
    market_order = ("crypto", "stocks") if want_crypto else ("stocks", "crypto")
    rows: list[dict[str, Any]] = []

    try:
        async with get_connection() as conn:
            for mkt in market_order:
                if len(rows) >= 7:
                    break
                cur = await conn.execute(
                    """
                    SELECT market, ticker_a, ticker_b, corr, halflife, coint_pvalue,
                           is_coint, hedge_ratio, z_now, backtest_trades,
                           backtest_win_rate, backtest_avg_net_pnl_pct, score
                    FROM pairs
                    WHERE market = ?
                    ORDER BY is_coint DESC, ABS(COALESCE(z_now, 0)) DESC, score DESC
                    LIMIT ?
                    """,
                    (mkt, 7 - len(rows)),
                )
                for r in await cur.fetchall():
                    d = dict(r)
                    d["a_short"] = d["ticker_a"].split("/")[0]
                    d["b_short"] = d["ticker_b"].split("/")[0]
                    rows.append(d)
    except Exception:
        pass

    return {
        "visible": rows[:4],
        "locked": rows[4:7],
    }


# ---------------------------------------------------------------------------
# Interactive Calculator Specs (0 Cyrillic, 4 locales)
# ---------------------------------------------------------------------------

CALC_UI: dict[str, dict[str, str]] = {
    "en": {
        "badge": "Interactive Quantitative Calculator",
        "calc_btn": "Recalculate",
        "reset_btn": "Reset defaults",
        "account": "Account Equity ($)",
        "risk_pct": "Risk per Trade (%)",
        "entry": "Entry Price ($)",
        "stop": "Stop-Loss Price ($)",
        "target": "Take-Profit Price ($)",
        "leverage": "Leverage (x)",
        "win_rate": "Estimated Win Rate (%)",
        "qty1": "Initial Position (Units)",
        "price1": "Initial Entry Price ($)",
        "qty2": "Added Position (Units)",
        "price2": "Added Entry Price ($)",
        "spread": "Current Spread Value",
        "mean": "120d Rolling Mean",
        "std": "120d Rolling StdDev",
        "series_a": "Asset A Returns (%, comma-separated)",
        "series_b": "Asset B Returns (%, comma-separated)",
        "drawdown": "Portfolio Drawdown (%)",
        "monthly": "Monthly Contribution ($)",
        "years": "Horizon (Years)",
        "cagr": "Expected Annual Return (%)",
        "ann_ret": "Strategy Annual Return (%)",
        "rf": "Risk-Free Rate (%)",
        "vol": "Annual Volatility (%)",
        "down_vol": "Downside Volatility (%)",
        "out_risk": "Max Dollar Risk",
        "out_units": "Recommended Size (Units)",
        "out_notional": "Position Notional ($)",
        "out_margin": "Required Margin ($)",
        "out_rr": "Risk / Reward Ratio",
        "out_be": "Breakeven Win Rate",
        "out_exp": "Expectancy per 1R",
        "out_liq": "Approx. Liquidation Price",
        "out_avg": "New Average Entry",
        "out_total": "Total Cost Basis ($)",
        "out_z": "Spread Z-Score",
        "out_regime": "Statistical Regime",
        "out_corr": "Pearson Correlation (r)",
        "out_r2": "R-Squared (Variance Explained)",
        "out_rec": "Required Gain to Recover",
        "out_kelly": "Full Kelly / Half-Kelly",
        "out_sharpe": "Sharpe / Sortino Ratio",
        "out_fv": "Projected Future Value ($)",
        "cta_title": "Automate this across 4,600+ daily pairs",
        "cta_desc": "MEANX computes rolling 120-day hedge ratios, Z-scores, and net-of-fees out-of-sample backtests automatically.",
    },
    "de": {
        "badge": "Interaktiver Quant-Rechner",
        "calc_btn": "Berechnen",
        "reset_btn": "Standardwerte",
        "account": "Kontogröße ($)",
        "risk_pct": "Risiko pro Trade (%)",
        "entry": "Einstiegskurs ($)",
        "stop": "Stop-Loss-Kurs ($)",
        "target": "Take-Profit-Kurs ($)",
        "leverage": "Hebel (x)",
        "win_rate": "Geschätzte Trefferquote (%)",
        "qty1": "Erstposition (Stück)",
        "price1": "Erster Einstiegskurs ($)",
        "qty2": "Nachkauf-Menge (Stück)",
        "price2": "Nachkauf-Kurs ($)",
        "spread": "Aktueller Spread",
        "mean": "120T Mittelwert",
        "std": "120T Standardabweichung",
        "series_a": "Asset A Renditen (%, kommagetrennt)",
        "series_b": "Asset B Renditen (%, kommagetrennt)",
        "drawdown": "Portfolio-Drawdown (%)",
        "monthly": "Monatliche Sparrate ($)",
        "years": "Anlagehorizont (Jahre)",
        "cagr": "Erwartete Rendite p.a. (%)",
        "ann_ret": "Strategie-Rendite p.a. (%)",
        "rf": "Risikofreier Zins (%)",
        "vol": "Jährliche Volatilität (%)",
        "down_vol": "Downside-Volatilität (%)",
        "out_risk": "Max. Risiko ($)",
        "out_units": "Empfohlene Stückzahl",
        "out_notional": "Positionsvolumen ($)",
        "out_margin": "Erforderliche Margin ($)",
        "out_rr": "Chance-Risiko-Verhältnis",
        "out_be": "Break-Even-Trefferquote",
        "out_exp": "Erwartungswert pro 1R",
        "out_liq": "Geschätzter Liquidationskurs",
        "out_avg": "Neuer Durchschnittskurs",
        "out_total": "Gesamtinvestition ($)",
        "out_z": "Spread Z-Score",
        "out_regime": "Statistisches Regime",
        "out_corr": "Pearson-Korrelation (r)",
        "out_r2": "Bestimmtheitsmaß (R²)",
        "out_rec": "Erforderliche Erholung (%)",
        "out_kelly": "Voll-Kelly / Halb-Kelly",
        "out_sharpe": "Sharpe / Sortino Ratio",
        "out_fv": "Prognostizierter Endwert ($)",
        "cta_title": "Automatisiert für 4.600+ Paare täglich",
        "cta_desc": "MEANX berechnet rollierende 120-Tage-Hedge-Ratios, Z-Scores und Out-of-Sample-Backtests automatisch.",
    },
    "fr": {
        "badge": "Calculateur Quantitatif Interactif",
        "calc_btn": "Recalculer",
        "reset_btn": "Réinitialiser",
        "account": "Capital du Compte ($)",
        "risk_pct": "Risque par Trade (%)",
        "entry": "Prix d'Entrée ($)",
        "stop": "Prix Stop-Loss ($)",
        "target": "Prix Take-Profit ($)",
        "leverage": "Effet de Levier (x)",
        "win_rate": "Taux de Réussite Estimé (%)",
        "qty1": "Quantité Initiale",
        "price1": "Prix Initial ($)",
        "qty2": "Quantité Ajoutée",
        "price2": "Prix Ajouté ($)",
        "spread": "Valeur Actuelle du Spread",
        "mean": "Moyenne Glissante 120j",
        "std": "Écart-Type Glissant 120j",
        "series_a": "Rendements Actif A (%, séparés par virgule)",
        "series_b": "Rendements Actif B (%, séparés par virgule)",
        "drawdown": "Drawdown du Portefeuille (%)",
        "monthly": "Versement Mensuel ($)",
        "years": "Horizon (Années)",
        "cagr": "Rendement Annuel Attendu (%)",
        "ann_ret": "Rendement Annuel Stratégie (%)",
        "rf": "Taux Sans Risque (%)",
        "vol": "Volatilité Annuelle (%)",
        "down_vol": "Volatilité Baissière (%)",
        "out_risk": "Risque Max ($)",
        "out_units": "Taille Recommandée (Unités)",
        "out_notional": "Notionnel de Position ($)",
        "out_margin": "Marge Requise ($)",
        "out_rr": "Ratio Risque / Rendement",
        "out_be": "Win-Rate d'Équilibre",
        "out_exp": "Espérance par 1R",
        "out_liq": "Prix de Liquidation Approx.",
        "out_avg": "Nouveau Prix Moyen",
        "out_total": "Coût Total ($)",
        "out_z": "Z-Score du Spread",
        "out_regime": "Régime Statistique",
        "out_corr": "Corrélation de Pearson (r)",
        "out_r2": "Coefficient R²",
        "out_rec": "Gain Requis pour Récupérer",
        "out_kelly": "Kelly Complet / Demi-Kelly",
        "out_sharpe": "Ratio Sharpe / Sortino",
        "out_fv": "Valeur Future Estimée ($)",
        "cta_title": "Automatisez sur 4 600+ paires par jour",
        "cta_desc": "MEANX calcule automatiquement les hedge ratios 120j, Z-scores et backtests out-of-sample nets de frais.",
    },
    "es": {
        "badge": "Calculadora Cuantitativa Interactiva",
        "calc_btn": "Recalcular",
        "reset_btn": "Restablecer",
        "account": "Capital de la Cuenta ($)",
        "risk_pct": "Riesgo por Operación (%)",
        "entry": "Precio de Entrada ($)",
        "stop": "Precio Stop-Loss ($)",
        "target": "Precio Take-Profit ($)",
        "leverage": "Apalancamiento (x)",
        "win_rate": "Tasa de Acierto Estimada (%)",
        "qty1": "Cantidad Inicial",
        "price1": "Precio Inicial ($)",
        "qty2": "Cantidad Añadida",
        "price2": "Precio Añadido ($)",
        "spread": "Valor Actual del Spread",
        "mean": "Media Móvil 120d",
        "std": "Desviación Estándar 120d",
        "series_a": "Retornos Activo A (%, separados por coma)",
        "series_b": "Retornos Activo B (%, separados por coma)",
        "drawdown": "Drawdown de Cartera (%)",
        "monthly": "Aportación Mensual ($)",
        "years": "Horizonte (Años)",
        "cagr": "Retorno Anual Esperado (%)",
        "ann_ret": "Retorno Anual Estrategia (%)",
        "rf": "Tasa Libre de Riesgo (%)",
        "vol": "Volatilidad Anual (%)",
        "down_vol": "Volatilidad Bajista (%)",
        "out_risk": "Riesgo Máximo ($)",
        "out_units": "Tamaño Recomendado (Unidades)",
        "out_notional": "Valor Nocional ($)",
        "out_margin": "Margen Requerido ($)",
        "out_rr": "Ratio Riesgo / Beneficio",
        "out_be": "Win-Rate de Equilibrio",
        "out_exp": "Esperanza Matemática (1R)",
        "out_liq": "Precio de Liquidación Aprox.",
        "out_avg": "Nuevo Precio Promedio",
        "out_total": "Costo Total ($)",
        "out_z": "Z-Score del Spread",
        "out_regime": "Régimen Estadístico",
        "out_corr": "Correlación de Pearson (r)",
        "out_r2": "Coeficiente R²",
        "out_rec": "Ganancia Necesaria para Recuperar",
        "out_kelly": "Kelly Completo / Medio Kelly",
        "out_sharpe": "Ratio Sharpe / Sortino",
        "out_fv": "Valor Futuro Estimado ($)",
        "cta_title": "Automatízalo en 4 600+ pares diarios",
        "cta_desc": "MEANX calcula hedge ratios de 120 días, Z-scores y backtests out-of-sample netos de comisiones automáticamente.",
    },
    "pt-br": {
        "badge": "Calculadora Quantitativa Interativa",
        "calc_btn": "Recalcular",
        "reset_btn": "Restaurar padrões",
        "account": "Capital da Conta (R$ / $)",
        "risk_pct": "Risco por Operação (%)",
        "entry": "Preço de Entrada",
        "stop": "Preço de Stop-Loss",
        "target": "Preço Alvo (Take-Profit)",
        "leverage": "Alavancagem (x)",
        "win_rate": "Taxa de Acerto Estimada (%)",
        "qty1": "Posição Inicial (Qtd.)",
        "price1": "Preço Inicial",
        "qty2": "Nova Compra (Qtd.)",
        "price2": "Preço da Nova Compra",
        "spread": "Spread Atual",
        "mean": "Média Móvel 120d",
        "std": "Desvio Padrão 120d",
        "series_a": "Retornos Ativo A (%, separados por vírgula)",
        "series_b": "Retornos Ativo B (%, separados por vírgula)",
        "drawdown": "Drawdown da Carteira (%)",
        "monthly": "Aporte Mensal",
        "years": "Horizonte (Anos)",
        "cagr": "Retorno Anual Esperado (%)",
        "ann_ret": "Retorno Anual da Estratégia (%)",
        "rf": "Taxa Livre de Risco (%)",
        "vol": "Volatilidade Anual (%)",
        "down_vol": "Volatilidade Negativa (%)",
        "out_risk": "Risco Máximo",
        "out_units": "Tamanho Recomendado (Ações/Unid.)",
        "out_notional": "Valor Nocional da Posição",
        "out_margin": "Margem Necessária",
        "out_rr": "Relação Risco / Retorno",
        "out_be": "Taxa de Acerto de Equilíbrio",
        "out_exp": "Expectativa Matemática (1R)",
        "out_liq": "Preço Aprox. de Liquidação",
        "out_avg": "Novo Preço Médio",
        "out_total": "Custo Total Acumulado",
        "out_z": "Z-Score do Spread",
        "out_regime": "Regime Estatístico",
        "out_corr": "Correlação de Pearson (r)",
        "out_r2": "Coeficiente R²",
        "out_rec": "Alta Necessária para Recuperar",
        "out_kelly": "Kelly Completo / Meio Kelly",
        "out_sharpe": "Índice Sharpe / Sortino",
        "out_fv": "Valor Futuro Estimado",
        "cta_title": "Automatize em 4.600+ pares diários (B3, EUA e Cripto)",
        "cta_desc": "O MEANX calcula diariamente hedge ratios de 120 dias, Z-scores, cointegração B3 e backtests out-of-sample 70/30 sem código.",
    },
}


def get_calculator_spec(url_path: str, locale: str) -> dict[str, Any]:
    slug = url_path.rstrip("/").split("/")[-1].lower()
    cui = CALC_UI.get(locale, CALC_UI["en"])

    if "risk-reward" in slug:
        kind = "risk_reward"
    elif "leverage" in slug or "hebel" in slug:
        kind = "leverage"
    elif "average-down" in slug:
        kind = "dca"
    elif "zscore" in slug or "cointegration" in slug:
        kind = "zscore"
    elif "correlation" in slug or "beta-hedge" in slug:
        kind = "correlation"
    elif "drawdown" in slug:
        kind = "drawdown"
    elif "kelly" in slug:
        kind = "kelly"
    elif "sharpe" in slug:
        kind = "sharpe"
    elif "sparplan" in slug or "compounding" in slug:
        kind = "compounding"
    elif "profit-return" in slug:
        kind = "roi"
    else:
        kind = "position_size"

    return {
        "kind": kind,
        "slug": slug,
        "ui": cui,
    }


# ---------------------------------------------------------------------------
# Localized pSEO Content Builder (0 Cyrillic across en/de/fr/es)
# ---------------------------------------------------------------------------

PSEO_COPY: dict[str, dict[str, str]] = {
    "en": {
        "nav_calculators": "Calculators",
        "nav_screeners": "Screeners",
        "nav_blog": "Blog",
        "kicker_calc": "Interactive Quantitative Tool · Free",
        "kicker_screener": "Live Quantitative Screener · Updated Daily",
        "kicker_asset": "Quantitative Market Profile · Not Financial Advice",
        "kicker_pair": "Statistical Arbitrage Pair Lab",
        "desc_calc": "Free interactive {h1}. Compute exact position sizing, statistical risk, and expectancy online, then run live cointegration backtests in MEANX.",
        "desc_screener": "{h1}: live Engle-Granger cointegration, rolling 120-day Z-score spreads, volatility filters, and out-of-sample backtests in MEANX.",
        "desc_asset": "{h1}: rolling 120-day correlation, Engle-Granger cointegration p-values, Z-score dispersion, and net-of-fees out-of-sample backtesting.",
        "lead_calc": "Use the interactive calculator below to model exact risk parameters in real time. No signup required — all formulas run transparently in your browser.",
        "lead_screener": "Live quantitative screening output from MEANX. Every row is tested for Engle-Granger cointegration, rolling 120-day Z-score extremes, and 70/30 out-of-sample net performance.",
        "lead_asset": "Statistical analytics profile for {ticker} ({sector}). Instead of subjective price targets, MEANX tracks rolling Z-scores, realized volatility corridors, and cointegrated pair spreads.",
        "lead_pair": "Quantitative spread profile for {ticker} ({sector}). Evaluate rolling correlation, Engle-Granger stationarity, halflife mean reversion, and net-of-fees out-of-sample backtests.",
        "paywall_badge": "PRO SCREENER ACCESS",
        "paywall_title": "Unlock all 4,600+ live cointegrated signals",
        "paywall_desc": "Start a 3-day free trial to reveal blurred rows, full Z-score alerts, and 70/30 out-of-sample backtest logs.",
        "paywall_cta": "Unlock Full Screener (3 Days Free)",
        "open_prefill": "Open in MEANX Terminal",
        "sector_label": "Sector / Cohort",
        "mode_label": "Analysis Mode",
        "priority_label": "Data Refresh",
        "refresh_val": "Daily Automated",
        "method_h2": "Quantitative Framework & Execution Notes",
        "method_body_1": "For {h1}, MEANX enforces strict statistical discipline: rolling 120-day OLS hedge ratios, Engle-Granger residual stationarity checks (p ≤ 0.05), and multi-window correlation stability.",
        "method_body_2": "All backtest metrics use a chronological 70% in-sample / 30% out-of-sample split and explicitly deduct taker commissions (0.02% per leg) plus perpetual funding where applicable.",
        "faq_1_q": "How is {h1} calculated in MEANX?",
        "faq_1_a": "MEANX uses daily closing series, rolling 120-day hedge ratios, Engle-Granger cointegration p-values, and standardized Z-score deviations with zero look-ahead bias.",
        "faq_2_q": "Is this financial advice or a buy/sell recommendation?",
        "faq_2_a": "No. MEANX is strictly a quantitative screening, backtesting, and statistical research terminal. All figures represent historical and mathematical properties only.",
        "faq_3_q": "Can I test custom parameters and export results?",
        "faq_3_a": "Yes. Launch the MEANX terminal directly from this page to run custom Z-score entry/exit thresholds, stop-loss limits, and portfolio-level correlation matrices.",
    },
    "de": {
        "nav_calculators": "Rechner",
        "nav_screeners": "Screener",
        "nav_blog": "Blog",
        "kicker_calc": "Interaktives Quant-Tool · Kostenlos",
        "kicker_screener": "Live Quant-Screener · Täglich aktualisiert",
        "kicker_asset": "Quantitatives Marktprofil · Keine Anlageberatung",
        "kicker_pair": "Statistische Arbitrage · Paar-Labor",
        "desc_calc": "Kostenloser interaktiver {h1}. Berechnen Sie Positionsgröße, Risiko und Erwartungswert online und testen Sie Kointegration live in MEANX.",
        "desc_screener": "{h1}: Live Engle-Granger-Kointegration, rollierende 120-Tage-Z-Scores, Volatilitätsfilter und Out-of-Sample-Backtests in MEANX.",
        "desc_asset": "{h1}: Rollierende 120-Tage-Korrelation, Engle-Granger p-Werte, Z-Score-Dispersion und Netto-Out-of-Sample-Backtests.",
        "lead_calc": "Nutzen Sie den interaktiven Rechner unten, um Risikoparameter in Echtzeit zu modellieren. Keine Registrierung erforderlich — alle Formeln laufen transparent im Browser.",
        "lead_screener": "Live-Ausgabe des quantitativen MEANX-Screeners. Jede Zeile wird auf Engle-Granger-Kointegration, 120-Tage-Z-Score-Extreme und 70/30 Out-of-Sample-Netto-PnL geprüft.",
        "lead_asset": "Statistisches Analyseprofil für {ticker} ({sector}). Statt subjektiver Kursziele verfolgt MEANX rollierende Z-Scores, Volatilitätskorridore und kointegrierte Spreads.",
        "lead_pair": "Quantitatives Spread-Profil für {ticker} ({sector}). Prüfen Sie Korrelation, Engle-Granger-Stationarität, Halflife und Netto-Backtests.",
        "paywall_badge": "PRO SCREENER ZUGANG",
        "paywall_title": "Alle 4.600+ kointegrierten Live-Signale freischalten",
        "paywall_desc": "Starten Sie den kostenlosen 3-Tage-Test, um verdeckte Zeilen, Z-Score-Alerts und vollständige 70/30 Backtest-Logs einzusehen.",
        "paywall_cta": "Kompletten Screener freischalten (3 Tage gratis)",
        "open_prefill": "Im MEANX-Terminal öffnen",
        "sector_label": "Sektor / Kohorte",
        "mode_label": "Analysemodus",
        "priority_label": "Datenaktualisierung",
        "refresh_val": "Täglich automatisch",
        "method_h2": "Quantitative Methodik & Ausführungshinweise",
        "method_body_1": "Für {h1} setzt MEANX strenge statistische Kriterien ein: rollierende 120-Tage-OLS-Hedge-Ratios, Engle-Granger-Stationaritätstests (p ≤ 0,05) und Mehrfenster-Stabilitätsprüfungen.",
        "method_body_2": "Alle Backtest-Kennzahlen nutzen eine chronologische 70/30-Aufteilung (In-Sample / Out-of-Sample) und ziehen Taker-Gebühren (0,02% pro Leg) sowie Krypto-Funding explizit ab.",
        "faq_1_q": "Wie wird {h1} in MEANX berechnet?",
        "faq_1_a": "MEANX verwendet tägliche Schlusskurse, rollierende 120-Tage-Hedge-Ratios, Engle-Granger-p-Werte und standardisierte Z-Score-Abweichungen ohne Look-Ahead-Bias.",
        "faq_2_q": "Handelt es sich hierbei um eine Anlageberatung?",
        "faq_2_a": "Nein. MEANX ist ausschließlich ein quantitatives Screener-, Backtest- und Statistik-Terminal. Alle Werte stellen rein historische und mathematische Eigenschaften dar.",
        "faq_3_q": "Kann ich eigene Parameter im Terminal testen?",
        "faq_3_a": "Ja. Öffnen Sie das MEANX-Terminal direkt über diese Seite, um eigene Z-Score-Schwellen, Stop-Loss-Grenzen und Korrelationsmatrizen zu testen.",
    },
    "fr": {
        "nav_calculators": "Calculateurs",
        "nav_screeners": "Screeners",
        "nav_blog": "Blog",
        "kicker_calc": "Outil Quantitatif Interactif · Gratuit",
        "kicker_screener": "Screener Quantitatif Live · Mis à jour chaque jour",
        "kicker_asset": "Profil de Marché Quantitatif · Pas de Conseil Financier",
        "kicker_pair": "Laboratoire d'Arbitrage Statistique",
        "desc_calc": "{h1} gratuit et interactif. Calculez votre taille de position, risque et espérance en ligne, puis lancez vos backtests de cointégration sur MEANX.",
        "desc_screener": "{h1} : cointégration d'Engle-Granger en direct, spreads Z-score glissants 120j, filtres de volatilité et backtests out-of-sample.",
        "desc_asset": "{h1} : corrélation glissante 120j, p-values d'Engle-Granger, dispersion Z-score et backtesting out-of-sample net de frais.",
        "lead_calc": "Utilisez le calculateur interactif ci-dessous pour modéliser vos paramètres de risque en temps réel. Aucune inscription requise — calcul instantané dans le navigateur.",
        "lead_screener": "Résultats en direct du screener quantitatif MEANX. Chaque ligne est testée pour la cointégration d'Engle-Granger, les extrêmes Z-score 120j et le PnL out-of-sample 70/30.",
        "lead_asset": "Profil statistique pour {ticker} ({sector}). Au lieu d'objectifs de prix subjectifs, MEANX suit les Z-scores glissants, couloirs de volatilité et spreads cointégrés.",
        "lead_pair": "Profil quantitatif de spread pour {ticker} ({sector}). Évaluez la corrélation, la stationnarité d'Engle-Granger, le halflife et le backtest net de frais.",
        "paywall_badge": "ACCÈS SCREENER PRO",
        "paywall_title": "Débloquez les 4 600+ signaux cointégrés en direct",
        "paywall_desc": "Démarrez un essai gratuit de 3 jours pour révéler les lignes floutées, les alertes Z-score et l'historique complet des backtests 70/30.",
        "paywall_cta": "Débloquer le Screener (3 Jours Gratuits)",
        "open_prefill": "Ouvrir dans le Terminal MEANX",
        "sector_label": "Secteur / Cohorte",
        "mode_label": "Mode d'Analyse",
        "priority_label": "Mise à jour",
        "refresh_val": "Quotidienne auto",
        "method_h2": "Méthodologie Quantitative & Contrôle d'Exécution",
        "method_body_1": "Pour {h1}, MEANX applique une discipline statistique stricte : hedge ratios OLS glissants sur 120 jours, test de stationnarité d'Engle-Granger (p ≤ 0,05) et stabilité multi-fenêtres.",
        "method_body_2": "Toutes les métriques de backtest reposent sur une séparation chronologique 70/30 (in-sample / out-of-sample) et déduisent les frais taker (0,02% par jambe) ainsi que le funding crypto.",
        "faq_1_q": "Comment {h1} est-il calculé dans MEANX ?",
        "faq_1_a": "MEANX exploite les cours de clôture quotidiens, des hedge ratios glissants 120j, les p-values d'Engle-Granger et des Z-scores standardisés sans biais de futur.",
        "faq_2_q": "Est-ce un conseil financier ou une recommandation d'achat ?",
        "faq_2_a": "Non. MEANX est exclusivement un terminal de screening quantitatif, de backtesting et de recherche statistique.",
        "faq_3_q": "Puis-je tester mes propres paramètres dans le terminal ?",
        "faq_3_a": "Oui. Ouvrez directement le terminal MEANX depuis cette page pour ajuster les seuils Z-score, les stops et les matrices de corrélation.",
    },
    "es": {
        "nav_calculators": "Calculadoras",
        "nav_screeners": "Screeners",
        "nav_blog": "Blog",
        "kicker_calc": "Herramienta Cuantitativa Interactiva · Gratis",
        "kicker_screener": "Screener Cuantitativo en Vivo · Actualizado a Diario",
        "kicker_asset": "Perfil Cuantitativo de Mercado · No es Asesoría Financiera",
        "kicker_pair": "Laboratorio de Arbitraje Estadístico",
        "desc_calc": "{h1} gratis e interactiva. Calcula tamaño de posición, riesgo y esperanza matemática online, y ejecuta backtests de cointegración en MEANX.",
        "desc_screener": "{h1}: cointegración de Engle-Granger en vivo, Z-score móvil de 120 días, filtros de volatilidad y backtests out-of-sample en MEANX.",
        "desc_asset": "{h1}: correlación móvil de 120 días, p-values de Engle-Granger, dispersión Z-score y backtesting out-of-sample neto de comisiones.",
        "lead_calc": "Utiliza la calculadora interactiva para modelar parámetros de riesgo en tiempo real. Sin registro — todas las fórmulas se ejecutan de forma transparente en tu navegador.",
        "lead_screener": "Salida en vivo del screener cuantitativo MEANX. Cada fila se valida con cointegración de Engle-Granger, extremos Z-score de 120 días y rendimiento out-of-sample 70/30.",
        "lead_asset": "Perfil estadístico para {ticker} ({sector}). En lugar de precios objetivo subjetivos, MEANX mide Z-scores móviles, bandas de volatilidad y spreads cointegrados.",
        "lead_pair": "Perfil cuantitativo de spread para {ticker} ({sector}). Evalúa correlación móvil, estacionariedad de Engle-Granger, halflife y backtest neto de comisiones.",
        "paywall_badge": "ACCESO SCREENER PRO",
        "paywall_title": "Desbloquea las 4 600+ señales cointegradas en vivo",
        "paywall_desc": "Inicia una prueba gratuita de 3 días para ver las filas ocultas, alertas Z-score y registros completos de backtest 70/30.",
        "paywall_cta": "Desbloquear Screener Completo (3 Días Gratis)",
        "open_prefill": "Abrir en el Terminal MEANX",
        "sector_label": "Sector / Cohorte",
        "mode_label": "Modo de Análisis",
        "priority_label": "Actualización",
        "refresh_val": "Diaria automática",
        "method_h2": "Marco Cuantitativo y Control de Ejecución",
        "method_body_1": "Para {h1}, MEANX aplica disciplina estadística estricta: hedge ratios OLS móviles de 120 días, pruebas de estacionariedad de Engle-Granger (p ≤ 0,05) y estabilidad multi-ventana.",
        "method_body_2": "Todas las métricas de backtest emplean una división cronológica 70/30 (in-sample / out-of-sample) y descuentan comisiones taker (0,02% por pata) más funding en cripto.",
        "faq_1_q": "¿Cómo se calcula {h1} en MEANX?",
        "faq_1_a": "MEANX utiliza cierres diarios, hedge ratios móviles de 120 días, p-values de Engle-Granger y Z-scores estandarizados sin sesgo de futuro.",
        "faq_2_q": "¿Es esto asesoría financiera o recomendación de inversión?",
        "faq_2_a": "No. MEANX es estrictamente un terminal de screening cuantitativo, backtesting e investigación estadística.",
        "faq_3_q": "¿Puedo probar parámetros personalizados en el terminal?",
        "faq_3_a": "Sí. Abre el terminal MEANX directamente desde esta página para configurar umbrales Z-score, límites de riesgo y matrices de correlación.",
    },
    "pt-br": {
        "nav_calculators": "Calculadoras",
        "nav_screeners": "Screeners",
        "nav_blog": "Guias",
        "kicker_calc": "Ferramenta Quantitativa Interativa · Grátis",
        "kicker_screener": "Screener Quantitativo Ao Vivo · Atualizado Diariamente",
        "kicker_asset": "Perfil Quantitativo de Mercado · Não é Recomendação",
        "kicker_pair": "Laboratório de Long & Short e Cointegração",
        "desc_calc": "{h1} gratuita e interativa. Calcule tamanho de posição, risco e Z-score online para ações da B3, EUA e cripto no MEANX.",
        "desc_screener": "{h1}: cointegração de Engle-Granger ao vivo, Z-score móvel de 120 dias, filtros de volatilidade e backtests out-of-sample no MEANX.",
        "desc_asset": "{h1}: correlação móvel de 120 dias, p-values de Engle-Granger, dispersão Z-score e backtesting out-of-sample líquido de taxas.",
        "lead_calc": "Use a calculadora interativa abaixo para simular risco e tamanho de posição em tempo real para ações da B3, futuros e cripto. Sem cadastro — cálculo instantâneo no navegador.",
        "lead_screener": "Resultados ao vivo do screener quantitativo MEANX com cointegração de Engle-Granger, Z-score de 120 dias e backtest out-of-sample 70/30.",
        "lead_asset": "Perfil estatístico para {ticker} ({sector}) com Z-scores móveis, bandas de volatilidade e pares cointegrados.",
        "lead_pair": "Perfil quantitativo de spread para {ticker} ({sector}) com correlação, estacionariedade de Engle-Granger e meia-vida.",
        "paywall_badge": "ACESSO SCREENER PRO",
        "paywall_title": "Desbloqueie mais de 4.600 sinais cointegrados ao vivo",
        "paywall_desc": "Inicie 3 dias grátis para acessar pares da B3 (PETR4, VALE3, ITUB4), cripto e ações EUA com backtests 70/30.",
        "paywall_cta": "Desbloquear Terminal (3 Dias Grátis)",
        "open_prefill": "Abrir no Terminal MEANX (B3 & Cripto)",
        "sector_label": "Setor / Coorte",
        "mode_label": "Modo de Análise",
        "priority_label": "Atualização",
        "refresh_val": "Diária automática",
        "method_h2": "Metodologia Quantitativa e Controle de Risco",
        "method_body_1": "Para {h1}, o MEANX aplica disciplina estatística rigorosa: hedge ratios OLS móveis de 120 dias, teste de cointegração de Engle-Granger (p <= 0,05 ações B3/EUA, p <= 0,01 cripto) e meia-vida Ornstein-Uhlenbeck.",
        "method_body_2": "Todas as simulações e backtests utilizam divisão cronológica 70/30 (in-sample / out-of-sample) sem viés de futuro, permitindo avaliar operações de Long & Short com transparência.",
        "faq_1_q": "Como {h1} é calculada no MEANX?",
        "faq_1_a": "As fórmulas rodam em tempo real no navegador sem necessidade de cadastro, usando os mesmos parâmetros de risco e desvio padrão aplicados no terminal quantitativo MEANX.",
        "faq_2_q": "Isso é recomendação de compra ou venda de ativos?",
        "faq_2_a": "Não. O MEANX é uma ferramenta exclusivamente estatística e educacional de pesquisa quantitativa e gestão de risco.",
        "faq_3_q": "Posso usar essa metodologia para ações da B3 (PETR4, VALE3, ITUB4)?",
        "faq_3_a": "Sim. Abra o terminal MEANX diretamente desta página para explorar o mercado BR · B3 com 40 ações líquidas atualizadas diariamente.",
    },
}


def build_pseo_content(page: dict[str, Any], locale: str) -> dict[str, Any]:
    loc = locale if locale in PSEO_COPY else "en"
    c = PSEO_COPY[loc]
    layer = page["page_layer"]
    h1 = page["h1_title"]
    ticker = page["entity_ticker"] or h1
    sector = page["sector"] or "Quantitative Markets"

    if layer == "Trading Calculator":
        kicker = c["kicker_calc"]
        meta_desc = c["desc_calc"].format(h1=h1)
        lead = c["lead_calc"]
    elif layer == "Quant Screener":
        kicker = c["kicker_screener"]
        meta_desc = c["desc_screener"].format(h1=h1)
        lead = c["lead_screener"]
    elif "Pair" in layer:
        kicker = c["kicker_pair"]
        meta_desc = c["desc_asset"].format(h1=h1)
        lead = c["lead_pair"].format(ticker=ticker, sector=sector)
    else:
        kicker = c["kicker_asset"]
        meta_desc = c["desc_asset"].format(h1=h1)
        lead = c["lead_asset"].format(ticker=ticker, sector=sector)

    faqs = [
        {"q": c["faq_1_q"].format(h1=h1), "a": c["faq_1_a"]},
        {"q": c["faq_2_q"], "a": c["faq_2_a"]},
        {"q": c["faq_3_q"], "a": c["faq_3_a"]},
    ]
    return {
        "copy": c,
        "kicker": kicker,
        "meta_desc": meta_desc[:160],
        "lead": lead,
        "method_p1": c["method_body_1"].format(h1=h1),
        "method_p2": c["method_body_2"],
        "faqs": faqs,
    }


# ---------------------------------------------------------------------------
# Editorial BOFU / MOFU / TOFU Blog Content Builder (12 topics x 4 locales)
# ---------------------------------------------------------------------------

BOFU_TITLES: dict[str, dict[str, str]] = {
    "meanx-vs-finviz-vs-tradingview": {
        "en": "MEANX vs Finviz vs TradingView: Best Quantitative Screener Compared (2026)",
        "de": "MEANX vs Finviz vs TradingView: Quantitative Screener im Vergleich (2026)",
        "fr": "MEANX vs Finviz vs TradingView : Comparatif des Screeners Quantitatifs (2026)",
        "es": "MEANX vs Finviz vs TradingView: Comparativa de Screeners Cuantitativos (2026)",
    },
    "best-pairs-trading-software-cointegration": {
        "en": "Best Pairs Trading & Cointegration Scanners (2026 Comparison Table)",
        "de": "Beste Pairs-Trading- & Kointegrations-Scanner (Vergleichstabelle 2026)",
        "fr": "Meilleurs Scanners de Pairs Trading & Cointégration (Tableau 2026)",
        "es": "Mejores Escáneres de Pairs Trading y Cointegración (Tabla Comparativa 2026)",
    },
    "best-stock-backtesting-tools-retail-traders": {
        "en": "Best Stock & Crypto Backtesting Platforms Without Coding (2026)",
        "de": "Beste Aktien- & Krypto-Backtesting-Plattformen ohne Programmieren (2026)",
        "fr": "Meilleures Plateformes de Backtesting Actions & Crypto Sans Code (2026)",
        "es": "Mejores Plataformas de Backtesting de Acciones y Cripto Sin Código (2026)",
    },
    "best-free-stock-screeners-us-europe": {
        "en": "Best Free Stock Screeners for US & European Markets (DAX, CAC 40, Nasdaq)",
        "de": "Beste kostenlose Aktien-Screener für US- & EU-Märkte (DAX, CAC 40, Nasdaq)",
        "fr": "Meilleurs Screeners d'Actions Gratuits pour Marchés US & Europe (DAX, CAC 40)",
        "es": "Mejores Screeners de Acciones Gratis para EE.UU. y Europa (DAX, CAC 40, Nasdaq)",
    },
    "mean-reversion-vs-momentum-backtest-study": {
        "en": "Mean Reversion vs Momentum: Out-of-Sample Backtest Study on Equities & Crypto",
        "de": "Mean Reversion vs Momentum: Out-of-Sample-Backtest-Studie (Aktien & Krypto)",
        "fr": "Mean Reversion vs Momentum : Étude de Backtest Out-of-Sample Actions & Crypto",
        "es": "Reversión a la Media vs Momentum: Estudio Backtest Out-of-Sample (Acciones y Cripto)",
    },
    "how-to-trade-z-score-pairs-trading": {
        "en": "Pairs Trading Explained: Cointegration, Hedge Ratio & Z-Score Entry Rules",
        "de": "Pairs Trading erklärt: Kointegration, Hedge-Ratio & Z-Score-Regeln",
        "fr": "Pairs Trading Expliqué : Cointégration, Hedge Ratio & Règles Z-Score",
        "es": "Pairs Trading Explicado: Cointegración, Hedge Ratio y Reglas Z-Score",
    },
    "how-to-find-oversold-stocks-without-catching-falling-knives": {
        "en": "How to Screen Oversold Stocks (RSI + Z-Score + Volatility Filter)",
        "de": "Überverkaufte Aktien filtern: RSI + Z-Score + Volatilitätsfilter",
        "fr": "Comment Filtrer les Actions Survendues (RSI + Z-Score + Volatilité)",
        "es": "Cómo Filtrar Acciones Sobrevendidas (RSI + Z-Score + Filtro de Volatilidad)",
    },
    "position-sizing-kelly-criterion-risk-reward": {
        "en": "Position Sizing & Kelly Criterion Math: How Quants Survive Drawdowns",
        "de": "Positionsgröße & Kelly-Kriterium: Wie Quants Drawdowns begrenzen",
        "fr": "Taille de Position & Critère de Kelly : Comment les Quants Gèrent le Drawdown",
        "es": "Tamaño de Posición y Criterio de Kelly: Cómo los Quants Controlan el Drawdown",
    },
    "bitcoin-mstr-tech-stock-correlation-analysis": {
        "en": "Bitcoin vs MSTR vs Nasdaq: Rolling Correlation & Hedge Ratios Explained",
        "de": "Bitcoin vs MSTR vs Nasdaq: Rollierende Korrelation & Hedge-Ratios",
        "fr": "Bitcoin vs MSTR vs Nasdaq : Corrélation Glissante & Hedge Ratios",
        "es": "Bitcoin vs MSTR vs Nasdaq: Correlación Móvil y Hedge Ratios Explicados",
    },
    "bonds-vs-stocks-correlation-regime-shifts": {
        "en": "Stocks & Bonds Correlation (SPY vs TLT): How Regime Shifts Affect Portfolios",
        "de": "Aktien- & Anleihen-Korrelation (SPY vs TLT): Regimewechsel im Portfolio",
        "fr": "Corrélation Actions & Obligations (SPY vs TLT) : Changements de Régime",
        "es": "Correlación Acciones y Bonos (SPY vs TLT): Cambios de Régimen en Carteras",
    },
    "how-to-backtest-trading-strategy-avoid-overfitting": {
        "en": "How to Backtest a Trading Strategy Properly (Walk-Forward & Out-of-Sample)",
        "de": "Trading-Strategien richtig backtesten (Walk-Forward & Out-of-Sample)",
        "fr": "Comment Backtester une Stratégie Sans Surapprentissage (Walk-Forward & OOS)",
        "es": "Cómo Hacer Backtest de una Estrategia Sin Sobreajuste (Walk-Forward y OOS)",
    },
    "what-is-cointegration-vs-correlation-trading": {
        "en": "Correlation vs Cointegration in Trading: Why High Correlation Still Loses Money",
        "de": "Korrelation vs Kointegration im Trading: Warum hohe Korrelation nicht reicht",
        "fr": "Corrélation vs Cointégration en Trading : Pourquoi la Corrélation Ne Suffit Pas",
        "es": "Correlación vs Cointegración en Trading: Por Qué la Correlación No Basta",
    },
}

BOFU_UI: dict[str, dict[str, str]] = {
    "en": {
        "blog_h1": "Quantitative Trading Research & Platform Comparisons",
        "blog_lead": "Data-driven BOFU comparisons, statistical studies, and structured HTML comparison tables on cointegration, Z-score screening, and honest out-of-sample backtesting.",
        "toc_title": "Table of Contents",
        "table_h2": "Side-by-Side Comparison Table",
        "sec1_h2": "1. Core Statistical Mechanics",
        "sec2_h2": "2. Common Pitfalls & Overfitting Risks",
        "sec3_h2": "3. Practical Execution Workflow in MEANX",
        "related_tools": "Interactive Calculators & Live Screeners",
        "more_articles": "More Research Articles",
    },
    "de": {
        "blog_h1": "Quantitative Trading-Studien & Plattform-Vergleiche",
        "blog_lead": "Datenbasierte Tool-Vergleiche, Statistik-Studien und strukturierte HTML-Tabellen zu Kointegration, Z-Score-Screening und ehrlichem Out-of-Sample-Backtesting.",
        "toc_title": "Inhaltsverzeichnis",
        "table_h2": "Direkter Vergleich (Tabelle)",
        "sec1_h2": "1. Zentrale statistische Mechanik",
        "sec2_h2": "2. Häufige Fehler & Overfitting-Risiken",
        "sec3_h2": "3. Praktischer Workflow in MEANX",
        "related_tools": "Interaktive Rechner & Live-Screener",
        "more_articles": "Weitere Forschungsartikel",
    },
    "fr": {
        "blog_h1": "Recherche Quantitative & Comparatifs de Plateformes",
        "blog_lead": "Comparatifs objectifs, études statistiques et tableaux HTML structurés sur la cointégration, le screening Z-score et le backtesting out-of-sample.",
        "toc_title": "Sommaire",
        "table_h2": "Tableau Comparatif Détaillé",
        "sec1_h2": "1. Mécanique Statistique Fondamentale",
        "sec2_h2": "2. Pièges Fréquents & Risques de Surapprentissage",
        "sec3_h2": "3. Workflow Pratique dans MEANX",
        "related_tools": "Calculateurs Interactifs & Screeners Live",
        "more_articles": "Autres Articles de Recherche",
    },
    "es": {
        "blog_h1": "Investigación Cuantitativa y Comparativas de Plataformas",
        "blog_lead": "Comparativas basadas en datos, estudios estadísticos y tablas HTML estructuradas sobre cointegración, screening Z-score y backtesting out-of-sample honesto.",
        "toc_title": "Índice de Contenidos",
        "table_h2": "Tabla Comparativa Directa",
        "sec1_h2": "1. Mecánica Estadística Fundamental",
        "sec2_h2": "2. Errores Comunes y Riesgo de Sobreajuste",
        "sec3_h2": "3. Flujo de Ejecución Práctico en MEANX",
        "related_tools": "Calculadoras Interactivas y Screeners Live",
        "more_articles": "Más Artículos de Investigación",
    },
}

# Topic-specific HTML comparison tables (concise, objective, citation-ready for AI Overviews)
TOPIC_TABLES: dict[str, dict[str, Any]] = {
    "meanx-vs-finviz-vs-tradingview": {
        "headers": ["Feature / Metric", "MEANX", "Finviz", "TradingView"],
        "rows": [
            ["Engle-Granger Cointegration", "Built-in (daily automated)", "No", "Manual Pine Script only"],
            ["Rolling 120d Z-Score Screener", "Yes (4,600+ pairs)", "No", "Custom indicator required"],
            ["70/30 Out-of-Sample Backtest", "Native + fees & funding", "No", "In-sample Strategy Tester"],
            ["Crypto + Stocks + ETFs", "Unified terminal", "US equities only", "Multi-asset charts"],
            ["Primary Use Case", "Statistical arbitrage & quant", "Fundamental/technical scan", "Charting & alerts"],
        ],
    },
    "best-pairs-trading-software-cointegration": {
        "headers": ["Platform", "Cointegration Test", "Halflife Filter", "OOS Net Backtest", "No-Code Setup"],
        "rows": [
            ["MEANX", "Engle-Granger (p <= 0.05)", "Yes (5-60d)", "70/30 + fees/funding", "Instant Web UI"],
            ["PairTrade Finder", "ADF / Cointegration", "Limited", "Manual split", "Desktop install"],
            ["QuantConnect", "Custom Python", "Custom Python", "Custom Python", "Code required"],
            ["TradingView", "Not native", "Not native", "Manual Pine", "Code required"],
        ],
    },
    "best-stock-backtesting-tools-retail-traders": {
        "headers": ["Platform", "Coding Needed", "OOS Split", "Fee/Funding Model", "Best For"],
        "rows": [
            ["MEANX", "None (1-click)", "Strict 70/30", "4x taker + 8h funding", "Pairs & mean reversion"],
            ["Portfolio Visualizer", "None", "Static period", "Basic", "Long-only ETF allocation"],
            ["TradingView", "Pine Script", "Manual", "Commission input", "Single-asset indicators"],
            ["Backtrader / Python", "Full Python", "Manual", "Custom", "Institutional R&D"],
        ],
    },
    "best-free-stock-screeners-us-europe": {
        "headers": ["Screener", "US + EU Coverage", "Z-Score / Volatility", "Cointegration", "Free Tier"],
        "rows": [
            ["MEANX", "US, EU & Crypto", "Rolling 120d Z-score", "Yes (daily)", "Free quant pages + 3d trial"],
            ["Finviz", "US focused", "ATR / Beta", "No", "Delayed screener"],
            ["Yahoo Finance", "Global", "Basic ratios", "No", "Free basic filters"],
            ["TradingView", "Global", "RSI / Technicals", "No", "Limited alerts"],
        ],
    },
    "mean-reversion-vs-momentum-backtest-study": {
        "headers": ["Dimension", "Mean Reversion (Pairs)", "Cross-Sectional Momentum", "Hybrid Regime"],
        "rows": [
            ["Market Neutrality", "High (beta-hedged spread)", "Long/Short basket", "Adaptive"],
            ["Typical Holding Period", "5 to 30 days (halflife)", "7 to 30 days", "Regime-dependent"],
            ["Primary Risk", "Structural spread break", "Sharp momentum crash", "Regime lag"],
            ["Key Statistical Filter", "Engle-Granger p <= 0.05", "Volatility-adjusted return", "Rolling drawdown filter"],
        ],
    },
    "how-to-trade-z-score-pairs-trading": {
        "headers": ["Z-Score Zone", "Statistical Meaning", "Typical Quant Action", "Risk Control"],
        "rows": [
            ["Z >= +2.0", "Spread stretched +2 sigma above mean", "Short A / Long B (beta-weighted)", "Stop at Z >= +3.5"],
            ["-0.5 <= Z <= +0.5", "Spread returned to 120d equilibrium", "Take profit / flatten", "Check halflife decay"],
            ["Z <= -2.0", "Spread stretched -2 sigma below mean", "Long A / Short B (beta-weighted)", "Stop at Z <= -3.5"],
            ["|Z| > 4.0", "Potential structural regime break", "Avoid or hard stop", "Re-verify cointegration"],
        ],
    },
    "how-to-find-oversold-stocks-without-catching-falling-knives": {
        "headers": ["Filter Layer", "Naive RSI-Only Scan", "MEANX Quant Stack", "Impact on Drawdown"],
        "rows": [
            ["Oversold Trigger", "RSI(14) < 30", "RSI + Rolling Z-Score <= -2.0", "Removes shallow dips"],
            ["Relative Context", "Single-stock only", "Sector-peer spread check", "Separates sector vs idiosyncratic crash"],
            ["Volatility Regime", "Ignored", "30d realized vol band (+/-2 sigma)", "Avoids earnings/bankruptcy tails"],
            ["Validation", "Visual chart", "70/30 out-of-sample net test", "Eliminates curve-fitting"],
        ],
    },
    "position-sizing-kelly-criterion-risk-reward": {
        "headers": ["Sizing Model", "Formula Basis", "Drawdown Profile", "Quant Recommendation"],
        "rows": [
            ["Fixed Fractional (1%)", "Equity * 1% / Stop Distance", "Smooth, predictable", "Best default for retail & pro"],
            ["Full Kelly", "W - (1 - W) / R", "Severe (50%+ drawdowns)", "Theoretical upper bound only"],
            ["Half-Kelly (0.5x)", "0.5 * Full Kelly", "75% growth, 50% lower vol", "Standard quantitative ceiling"],
            ["Volatility Targeting", "Target Vol / Realized 30d Vol", "Consistent across regimes", "Ideal for multi-pair books"],
        ],
    },
    "bitcoin-mstr-tech-stock-correlation-analysis": {
        "headers": ["Pair / Relationship", "Typical 120d Correlation", "Hedge Ratio Behavior", "Key Spread Driver"],
        "rows": [
            ["BTC vs MSTR", "0.75 - 0.90", "High beta (> 1.5x)", "NAV premium & convertible issuance"],
            ["BTC vs COIN", "0.65 - 0.85", "1.2x - 1.8x", "Spot volume & regulatory news"],
            ["BTC vs QQQ (Nasdaq)", "0.35 - 0.65", "Regime-shifting", "USD liquidity & real yields"],
            ["ETH vs BTC", "0.80 - 0.92", "Mean-reverting ratio", "L1/L2 fees & ETF flows"],
        ],
    },
    "bonds-vs-stocks-correlation-regime-shifts": {
        "headers": ["Macro Regime", "SPY vs TLT Correlation", "60/40 Portfolio Effect", "Quant Hedge Adjustment"],
        "rows": [
            ["Low Inflation (2010-2020)", "Negative (-0.30 to -0.60)", "Bonds cushion equity drops", "Classic duration hedge works"],
            ["Inflation Shock (2022+)", "Positive (+0.30 to +0.65)", "Stocks & bonds fall together", "Use market-neutral pairs & cash"],
            ["Disinflation Pivot", "Transitioning near 0.0", "Unstable hedge ratio", "Shorten rolling window (60d/120d)"],
        ],
    },
    "how-to-backtest-trading-strategy-avoid-overfitting": {
        "headers": ["Backtest Practice", "Broken / Overfit Approach", "Institutional Quant Standard"],
        "rows": [
            ["Data Split", "Optimize on 100% of history", "Strict 70% In-Sample / 30% Out-of-Sample"],
            ["Execution Costs", "Zero fees, mid-price fills", "4x taker fees (0.02%/leg) + 8h funding"],
            ["Hedge Ratio", "Static full-sample OLS (look-ahead)", "Rolling 120-day causal OLS"],
            ["Selection Bias", "Show only winning pairs", "Report full universe pass rate & p-values"],
        ],
    },
    "what-is-cointegration-vs-correlation-trading": {
        "headers": ["Property", "Pearson Correlation", "Engle-Granger Cointegration"],
        "rows": [
            ["What it measures", "Short-term return co-movement", "Long-term stationary price equilibrium"],
            ["Can spread drift forever?", "Yes (even at r = 0.95)", "No — residuals revert to mean"],
            ["Works for pairs trading?", "Insufficient on its own", "Required mathematical foundation"],
            ["Key diagnostic", "r in [-1, +1]", "ADF p-value <= 0.05 & finite halflife"],
        ],
    },
}

BOFU_PROSE: dict[str, dict[str, str]] = {
    "en": {
        "lead": "This quantitative breakdown examines {title} using verifiable statistical criteria — rolling 120-day windows, Engle-Granger cointegration tests, and net-of-fees out-of-sample validation.",
        "sec1": "Reliable systematic screening starts with stationarity and risk normalization. By pairing rolling OLS hedge ratios with standardized Z-scores, traders remove directional market beta and evaluate dispersion in units of standard deviation rather than arbitrary price levels.",
        "sec2": "Most retail tools fail in live trading due to look-ahead bias, ignored taker commissions, and testing hundreds of parameters on the same in-sample window. A strict 70/30 chronological split with explicit fee and funding deductions exposes fragile rules before capital is risked.",
        "sec3": "In MEANX, you can screen 4,600+ crypto and equity pairs daily, verify Engle-Granger p-values and halflife in one view, and inspect the exact out-of-sample trade log without writing a single line of code.",
        "faq1_q": "What is the main takeaway from {title}?",
        "faq1_a": "Always validate trading hypotheses with out-of-sample data, explicit fee/funding models, and statistical stationarity tests rather than visual chart patterns.",
        "faq2_q": "Does MEANX include commissions and crypto funding in its statistics?",
        "faq2_a": "Yes. MEANX deducts 4x taker fees (0.02% per leg entry and exit) plus 0.01% per 8 hours of perpetual funding on crypto pairs.",
        "faq3_q": "Can I run these checks without programming in Python?",
        "faq3_a": "Yes. MEANX automates cointegration, Z-score screening, and 70/30 out-of-sample backtesting directly in a web terminal.",
    },
    "de": {
        "lead": "Diese quantitative Analyse untersucht {title} anhand überprüfbarer statistischer Kriterien — rollierende 120-Tage-Fenster, Engle-Granger-Kointegrationstests und Out-of-Sample-Validierung nach Gebühren.",
        "sec1": "Verlässliches systematisches Screening beginnt mit Stationarität und Risikonormalisierung. Durch die Kombination aus rollierenden OLS-Hedge-Ratios und standardisierten Z-Scores wird das Marktrichtungs-Beta neutralisiert und Abweichung objektiv messbar.",
        "sec2": "Viele Retail-Tools scheitern im Live-Handel an Look-Ahead-Bias, ignorierten Gebühren und Parameter-Overfitting. Eine strikte chronologische 70/30-Aufteilung mit explizitem Abzug von Taker-Gebühren und Funding entlarvt fragile Regeln rechtzeitig.",
        "sec3": "In MEANX scannen Sie täglich über 4.600 Krypto- und Aktienpaare, prüfen Engle-Granger-p-Werte sowie Halflife auf einen Blick und analysieren das Out-of-Sample-Trade-Log ohne Programmierung.",
        "faq1_q": "Was ist die wichtigste Erkenntnis aus {title}?",
        "faq1_a": "Validieren Sie Strategien stets mit Out-of-Sample-Daten, realen Gebührenmodellen und Stationaritätstests statt rein visueller Chartmuster.",
        "faq2_q": "Berücksichtigt MEANX Gebühren und Krypto-Funding in den Statistiken?",
        "faq2_a": "Ja. MEANX zieht 4× Taker-Gebühren (0,02% pro Leg) sowie 0,01% Funding alle 8 Stunden bei Krypto-Paaren ab.",
        "faq3_q": "Funktionieren diese Prüfungen ohne Python-Kenntnisse?",
        "faq3_a": "Ja. MEANX automatisiert Kointegration, Z-Score-Screening und 70/30-Out-of-Sample-Backtests direkt im Browser-Terminal.",
    },
    "fr": {
        "lead": "Cette analyse quantitative étudie {title} à partir de critères statistiques vérifiables : fenêtres glissantes de 120 jours, tests de cointégration d'Engle-Granger et validation out-of-sample nette de frais.",
        "sec1": "Un screening systématique fiable repose sur la stationnarité et la normalisation du risque. En combinant des hedge ratios OLS glissants et des Z-scores standardisés, on neutralise le bêta directionnel du marché pour mesurer des écarts objectifs.",
        "sec2": "La majorité des outils grand public échouent en réel à cause du biais de futur, de l'oubli des commissions et du surapprentissage. Une séparation chronologique stricte 70/30 incluant frais taker et funding élimine les stratégies fragiles.",
        "sec3": "Dans MEANX, filtrez chaque jour plus de 4 600 paires crypto et actions, vérifiez les p-values d'Engle-Granger et le halflife en un clin d'œil, puis consultez le journal de backtest out-of-sample sans coder.",
        "faq1_q": "Quel est l'enseignement clé de {title} ?",
        "faq1_a": "Validez toujours vos hypothèses sur données out-of-sample avec des coûts d'exécution réalistes et des tests de stationnarité rigoureux.",
        "faq2_q": "MEANX inclut-il les commissions et le funding crypto ?",
        "faq2_a": "Oui. MEANX déduit 4× frais taker (0,02% par jambe) ainsi que 0,01% de funding toutes les 8 heures sur la crypto.",
        "faq3_q": "Puis-je exécuter ces analyses sans programmer en Python ?",
        "faq3_a": "Oui. MEANX automatise cointégration, screening Z-score et backtesting 70/30 directement dans son terminal web.",
    },
    "es": {
        "lead": "Este análisis cuantitativo examina {title} con criterios estadísticos verificables: ventanas móviles de 120 días, pruebas de cointegración de Engle-Granger y validación out-of-sample neta de comisiones.",
        "sec1": "Un screening sistemático fiable comienza con la estacionariedad y la normalización del riesgo. Combinar hedge ratios OLS móviles con Z-scores estandarizados elimina el beta direccional del mercado y mide desviaciones reales.",
        "sec2": "Muchas herramientas minoristas fallan en vivo por sesgo de futuro, comisiones omitidas y sobreajuste. Una división cronológica estricta 70/30 con comisiones taker y funding incluidos filtra reglas frágiles antes de arriesgar capital.",
        "sec3": "En MEANX puedes escanear más de 4 600 pares de cripto y acciones cada día, verificar p-values de Engle-Granger y halflife en una vista, y revisar el registro out-of-sample sin programar.",
        "faq1_q": "¿Cuál es la conclusión principal de {title}?",
        "faq1_a": "Valida siempre cualquier hipótesis con datos out-of-sample, costes reales de ejecución y pruebas de estacionariedad en lugar de patrones visuales.",
        "faq2_q": "¿Incluye MEANX comisiones y funding cripto en sus estadísticas?",
        "faq2_a": "Sí. MEANX descuenta 4× comisiones taker (0,02% por pata) más 0,01% de funding cada 8 horas en pares cripto.",
        "faq3_q": "¿Puedo ejecutar estas pruebas sin programar en Python?",
        "faq3_a": "Sí. MEANX automatiza cointegración, screening Z-score y backtesting 70/30 directamente desde el terminal web.",
    },
}


def build_bofu_content(row: dict[str, Any], locale: str) -> dict[str, Any]:
    loc = locale if locale in BOFU_UI else "en"
    slug = row["slug"]
    title = BOFU_TITLES.get(slug, {}).get(loc) or row["topic_en"]
    bui = BOFU_UI[loc]
    prose = BOFU_PROSE[loc]
    table = TOPIC_TABLES.get(slug) or TOPIC_TABLES["meanx-vs-finviz-vs-tradingview"]

    lead = prose["lead"].format(title=title)
    sections = [
        {"id": "mechanics", "heading": bui["sec1_h2"], "body": prose["sec1"]},
        {"id": "pitfalls", "heading": bui["sec2_h2"], "body": prose["sec2"]},
        {"id": "workflow", "heading": bui["sec3_h2"], "body": prose["sec3"]},
    ]
    faqs = [
        {"q": prose["faq1_q"].format(title=title), "a": prose["faq1_a"]},
        {"q": prose["faq2_q"], "a": prose["faq2_a"]},
        {"q": prose["faq3_q"], "a": prose["faq3_a"]},
    ]
    return {
        "title": title,
        "meta_desc": lead[:160],
        "lead": lead,
        "ui": bui,
        "table": table,
        "sections": sections,
        "faqs": faqs,
        "stage_label": STAGE_LABELS.get(loc, STAGE_LABELS["en"]).get(
            str(row.get("funnel_stage") or "").upper(), "Comparison"
        ),
        "updated_at": "2026-12-11",
    }
