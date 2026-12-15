"""Shared localized Jinja templates instance."""

from __future__ import annotations

import os
import sqlite3
import time

from fastapi.templating import Jinja2Templates

from app.access import is_admin_user
from app.auth import google_oauth_is_configured
from app.config import get_settings
from app.i18n import localize_html, request_locale
from app.pricing import (
    PAYPAL_CURRENCY_PRICING,
    get_subscription_pricing,
    list_paypal_currencies,
    resolve_checkout_currency,
)
from app.product import get_product_profile
from app.translations import TRANSLATIONS

_FRESHNESS_CACHE: tuple[float, dict[str, str]] | None = None


def _get_market_freshness() -> dict[str, str]:
    global _FRESHNESS_CACHE
    now = time.monotonic()
    if _FRESHNESS_CACHE and (now - _FRESHNESS_CACHE[0]) < 300.0:
        return _FRESHNESS_CACHE[1]
    out: dict[str, str] = {}
    try:
        conn = sqlite3.connect(get_settings().db_path, timeout=2.0)
        try:
            for market, max_date in conn.execute("SELECT market, MAX(date) FROM prices GROUP BY market"):
                if market and max_date:
                    out[str(market)] = str(max_date)[:10]
        finally:
            conn.close()
    except Exception:
        pass
    _FRESHNESS_CACHE = (now, out)
    return out


def product_context(request):
    profile = get_product_profile()
    locale = request_locale(request, profile)
    enabled_markets = getattr(
        request.state,
        "enabled_markets",
        profile.enabled_markets,
    )
    user = getattr(request.state, "current_user", None)
    use_paypal = (
        profile.variant in {"br", "id"}
        or (profile.variant == "global" and locale.lower() != "ru")
    )
    checkout_currency = (
        resolve_checkout_currency(request, locale)
        if use_paypal and profile.variant == "global"
        else None
    )
    return {
        "product": profile,
        "pricing": get_subscription_pricing(profile, locale=locale, currency=checkout_currency),
        "use_paypal": use_paypal,
        "paypal_currencies": list_paypal_currencies() if use_paypal else [],
        "locale": locale,
        "translations": TRANSLATIONS.get(locale, {}),
        "enabled_markets": enabled_markets,
        "market_freshness": _get_market_freshness(),
        "is_admin": is_admin_user(user),
        "google_oauth_enabled": google_oauth_is_configured(),
        "short_term_lab_enabled": (
            os.getenv("SHORT_TERM_LAB_ENABLED", "true").lower() == "true"
        ),
        "market_names": {
            "crypto": "Crypto",
            "stocks": "Акции/ETF",
            "ru": "RU",
            "br": "BR · B3",
            "id": "ID · IDX",
            "au": "AU · ASX",
        },
    }


class LocalizedJinja2Templates(Jinja2Templates):
    def TemplateResponse(self, *args, **kwargs):
        request = kwargs.get("request")
        if request is None and args:
            request = args[0]
        response = super().TemplateResponse(*args, **kwargs)
        if request is None or not response.body:
            return response

        template_name = kwargs.get("name") or (args[1] if len(args) > 1 else "")
        if isinstance(template_name, str) and template_name.startswith("intl/"):
            return response

        profile = get_product_profile()
        locale = request_locale(request, profile)
        charset = getattr(response, "charset", None) or "utf-8"
        original = response.body.decode(charset)
        localized = localize_html(original, locale, profile)
        if localized != original:
            response.body = localized.encode(charset)
            response.headers["content-length"] = str(len(response.body))
        q_cur = (request.query_params.get("currency") or "").strip().upper()
        if q_cur in PAYPAL_CURRENCY_PRICING:
            is_https = (
                request.headers.get("x-forwarded-proto", "").split(",", 1)[0].strip().lower() == "https"
                or request.url.scheme == "https"
            )
            response.set_cookie(
                "meanx_currency",
                q_cur,
                max_age=365 * 24 * 3600,
                path="/",
                secure=is_https,
                samesite="lax",
            )
        return response


templates = LocalizedJinja2Templates(
    directory="app/templates",
    context_processors=[product_context],
)
