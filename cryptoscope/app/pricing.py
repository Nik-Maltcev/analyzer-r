"""Edition-specific and multi-currency subscription pricing."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlsplit

from app.product import ProductProfile, get_product_profile

ZERO_DECIMAL_CURRENCIES: frozenset[str] = frozenset({"JPY", "HUF", "TWD"})


@dataclass(frozen=True)
class SubscriptionPricing:
    month_display: str
    year_display: str
    checkout_currency: str
    checkout_month_amount: str
    checkout_year_amount: str
    checkout_uses_display_currency: bool


# All PayPal-supported international currencies compatible with a Kazakhstan
# PayPal Business account (strict server-side price catalog).
PAYPAL_CURRENCY_PRICING: dict[str, SubscriptionPricing] = {
    "USD": SubscriptionPricing("$9.90", "$99.00", "USD", "9.90", "99.00", True),
    "EUR": SubscriptionPricing("€9.90", "€99.00", "EUR", "9.90", "99.00", True),
    "GBP": SubscriptionPricing("£7.90", "£79.00", "GBP", "7.90", "79.00", True),
    "CAD": SubscriptionPricing("CA$13.90", "CA$139.00", "CAD", "13.90", "139.00", True),
    "AUD": SubscriptionPricing("A$14.90", "A$149.00", "AUD", "14.90", "149.00", True),
    "CHF": SubscriptionPricing("CHF 8.90", "CHF 89.00", "CHF", "8.90", "89.00", True),
    "PLN": SubscriptionPricing("39.90 zł", "399.00 zł", "PLN", "39.90", "399.00", True),
    "CZK": SubscriptionPricing("229 Kč", "2 290 Kč", "CZK", "229.00", "2290.00", True),
    "SEK": SubscriptionPricing("105 kr", "1 050 kr", "SEK", "105.00", "1050.00", True),
    "NOK": SubscriptionPricing("109 kr", "1 090 kr", "NOK", "109.00", "1090.00", True),
    "DKK": SubscriptionPricing("69 kr", "690 kr", "DKK", "69.00", "690.00", True),
    "MXN": SubscriptionPricing("MX$199", "MX$1,990", "MXN", "199.00", "1990.00", True),
    "JPY": SubscriptionPricing("¥1,500", "¥15,000", "JPY", "1500", "15000", True),
    "SGD": SubscriptionPricing("S$13.50", "S$135.00", "SGD", "13.50", "135.00", True),
    "HKD": SubscriptionPricing("HK$78.00", "HK$780.00", "HKD", "78.00", "780.00", True),
    "NZD": SubscriptionPricing("NZ$16.90", "NZ$169.00", "NZD", "16.90", "169.00", True),
    "ILS": SubscriptionPricing("₪36.90", "₪369.00", "ILS", "36.90", "369.00", True),
}

# Brazil display pricing on global/Kazakhstan PayPal (BRL is domestic-only on PayPal,
# so we display local R$ and charge USD at PayPal checkout to prevent CURRENCY_NOT_SUPPORTED).
GLOBAL_PT_BR_PRICING = SubscriptionPricing(
    month_display="R$ 51,44",
    year_display="R$ 514,42",
    checkout_currency="USD",
    checkout_month_amount="9.90",
    checkout_year_amount="99.00",
    checkout_uses_display_currency=False,
)

PRICING_BY_VARIANT = {
    "global": SubscriptionPricing(
        month_display="990 ₽",
        year_display="7 900 ₽",
        checkout_currency="RUB",
        checkout_month_amount="990.00",
        checkout_year_amount="7900.00",
        checkout_uses_display_currency=True,
    ),
    "br": SubscriptionPricing(
        month_display="R$ 51,44",
        year_display="R$ 514,42",
        checkout_currency="BRL",
        checkout_month_amount="51.44",
        checkout_year_amount="514.42",
        checkout_uses_display_currency=True,
    ),
    "id": SubscriptionPricing(
        month_display="Rp178.141",
        year_display="Rp1.781.406",
        checkout_currency="USD",
        checkout_month_amount="9.90",
        checkout_year_amount="99.00",
        checkout_uses_display_currency=False,
    ),
}

_ACCEPT_LANG_TO_CURRENCY: tuple[tuple[str, str], ...] = (
    ("en-gb", "GBP"),
    ("en-ca", "CAD"),
    ("fr-ca", "CAD"),
    ("en-au", "AUD"),
    ("en-nz", "NZD"),
    ("en-sg", "SGD"),
    ("zh-hk", "HKD"),
    ("de-ch", "CHF"),
    ("fr-ch", "CHF"),
    ("it-ch", "CHF"),
    ("es-mx", "MXN"),
    ("de", "EUR"),
    ("fr", "EUR"),
    ("es", "EUR"),
    ("it", "EUR"),
    ("nl", "EUR"),
    ("fi", "EUR"),
    ("el", "EUR"),
    ("pt-pt", "EUR"),
    ("pl", "PLN"),
    ("cs", "CZK"),
    ("sv", "SEK"),
    ("nb", "NOK"),
    ("nn", "NOK"),
    ("no", "NOK"),
    ("da", "DKK"),
    ("ja", "JPY"),
    ("he", "ILS"),
    ("iw", "ILS"),
)


def _currency_from_accept_language(header: str) -> str | None:
    if not header:
        return None
    parts = [p.split(";", 1)[0].strip().lower() for p in header.split(",") if p.strip()]
    for tag in parts:
        for prefix, code in _ACCEPT_LANG_TO_CURRENCY:
            if tag == prefix or tag.startswith(prefix + "-"):
                return code
    return None


def resolve_checkout_currency(request, locale: str | None = None) -> str:
    """Resolve PayPal checkout currency from ?currency=, cookie, referer locale, or Accept-Language."""
    if request is not None:
        q = (request.query_params.get("currency") or "").strip().upper()
        if q in PAYPAL_CURRENCY_PRICING:
            return q
        ck = (request.cookies.get("meanx_currency") or "").strip().upper()
        if ck in PAYPAL_CURRENCY_PRICING:
            return ck
        ref = request.headers.get("referer") or ""
        if ref:
            path = urlsplit(ref).path.lower()
            if path.startswith(("/de/", "/fr/", "/es/")) or path in ("/de", "/fr", "/es"):
                return "EUR"
        acc = _currency_from_accept_language(request.headers.get("accept-language") or "")
        if acc:
            return acc
    if locale and locale.lower() in {"de", "fr", "es"}:
        return "EUR"
    return "USD"


def list_paypal_currencies() -> list[dict[str, str]]:
    """Return serializable catalog of PayPal currencies for the checkout modal selector."""
    return [
        {
            "code": code,
            "monthDisplay": p.month_display,
            "yearDisplay": p.year_display,
            "monthAmount": p.checkout_month_amount,
            "yearAmount": p.checkout_year_amount,
        }
        for code, p in PAYPAL_CURRENCY_PRICING.items()
    ]


def get_subscription_pricing(
    profile: ProductProfile | None = None,
    locale: str | None = None,
    currency: str | None = None,
) -> SubscriptionPricing:
    profile = profile or get_product_profile()
    cur = (currency or "").strip().upper()
    if profile.variant == "global":
        if locale and locale.lower() == "ru" and not cur:
            return PRICING_BY_VARIANT["global"]
        if cur in PAYPAL_CURRENCY_PRICING:
            return PAYPAL_CURRENCY_PRICING[cur]
        if locale and locale.lower() == "pt-br":
            return GLOBAL_PT_BR_PRICING
        if locale and locale.lower() != "ru":
            return PAYPAL_CURRENCY_PRICING["USD"]
    return PRICING_BY_VARIANT.get(
        profile.variant,
        PRICING_BY_VARIANT["global"],
    )
