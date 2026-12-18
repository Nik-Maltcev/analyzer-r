"""MEANX FastAPI application entry point."""

import asyncio
import os
import sys
import time
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.access import get_access_state, is_admin_user
from app.api.auth import router as auth_router
from app.api.charts import router as charts_router
from app.api.crypto_picks import router as crypto_picks_router
from app.api.data_view import router as data_router
from app.api.favorites import router as favorites_router
from app.api.forward_confirmation import router as forward_confirmation_router
from app.api.health import router as health_router
from app.api.locale import router as locale_router
from app.api.long_term import router as long_term_router
from app.api.market_regime import router as market_regime_router
from app.api.live_momentum import router as live_momentum_router
from app.api.payments import router as payments_router
from app.api.portfolio import router as portfolio_router
from app.api.public_content import router as public_content_router
from app.api.public_extension import router as public_extension_router
from app.api.scanners import router as scanners_router
from app.api.seo import router as seo_router
from app.api.seo_intl import router as seo_intl_router
from app.api.short_term import router as short_term_router
from app.api.signals import router as signals_router
from app.api.ui_routes import router as ui_router
from app.auth import get_current_user
from app.config import get_settings
from app.db.database import db_status, fetch_pairs, get_connection, init_db, set_db_path
from app.product import (
    BASE_PRODUCT_NAME,
    get_product_profile,
    get_user_enabled_markets,
    normalize_market,
)
from app.ui.templates import templates

# Ensure cryptoscope is on path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

settings = get_settings()
set_db_path(settings.db_path)

START_TIME = time.time()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db(settings.db_path)
    print(f"{get_product_profile(settings).name} starting on {settings.host}:{settings.port}")
    print(f"DB path: {settings.db_path}")

    # Keep MEXC public spot prices warm for user-triggered refreshes.
    ws_task = None
    short_term_task = None
    try:
        from app.data.mexc_market import connect_mexc_market
        ws_task = asyncio.create_task(connect_mexc_market())
        print("[MEXC] Public spot price poller started in background")
    except ImportError:
        print("[MEXC] Live prices unavailable")

    if (
        os.getenv("SHORT_TERM_LAB_ENABLED", "true").lower() == "true"
        and os.getenv("APP_VARIANT", "global") not in {"br", "id"}
    ):
        async def monitor_short_term_lab():
            from app.core.short_term_lab import refresh_short_term_lab

            await asyncio.sleep(30)
            # A deploy must stay cheap and responsive. Full three-year research
            # remains available through the explicit "refresh calculation" action.
            full_backtest_due = (
                os.getenv("SHORT_TERM_FULL_BACKTEST_ON_STARTUP", "false").lower()
                == "true"
            )
            while True:
                try:
                    print("[Short-Term Lab] refresh starting...", flush=True)
                    result = await refresh_short_term_lab(
                        settings.db_path,
                        include_backtest=full_backtest_due,
                    )
                    print(f"[Short-Term Lab] refresh done: {result.get('status')}", flush=True)
                    full_backtest_due = False
                except Exception as exc:
                    import traceback
                    print(f"[Short-Term Lab] refresh CRASHED: {exc!r}", flush=True)
                    traceback.print_exc()
                await asyncio.sleep(15 * 60)

        short_term_task = asyncio.create_task(monitor_short_term_lab())
        print("[Short-Term Lab] 15-minute monitor started")

    yield
    # Shutdown
    print(f"{get_product_profile(settings).name} shutting down")
    if ws_task:
        ws_task.cancel()
        with suppress(asyncio.CancelledError):
            await ws_task
    if short_term_task:
        short_term_task.cancel()
        with suppress(asyncio.CancelledError):
            await short_term_task


app = FastAPI(
    title=BASE_PRODUCT_NAME,
    description="Crypto/stock/forex pairs trading analysis terminal",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )
    forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",", 1)[0].strip().lower()
    if forwarded_proto == "https" or request.url.scheme == "https":
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains",
        )
    return response


@app.middleware("http")
async def enforce_subscription_access(request: Request, call_next):
    path = request.url.path
    protected = (
        path.startswith("/tab/")
        or (
            path.startswith("/api/")
            and not path.startswith((
                "/api/auth/",
                "/api/locale",
                "/api/payments/",
                "/api/public/",
            ))
        )
    )
    if not protected:
        return await call_next(request)

    user = getattr(request.state, "current_user", None)
    if user is None:
        user = await get_current_user(request)
    access = await get_access_state(user)
    if access.has_access:
        return await call_next(request)

    if path.startswith("/tab/"):
        return templates.TemplateResponse(
            request,
            "components/access_gate.html",
            {
                "request": request,
                "access": access.as_dict(),
            },
        )

    status_code = 401 if access.status == "unauthenticated" else 402
    return JSONResponse(
        status_code=status_code,
        content={
            "detail": (
                "Authentication required"
                if status_code == 401
                else "Subscription required"
            ),
            "access": access.as_dict(),
        },
    )


@app.middleware("http")
async def enforce_product_markets(request: Request, call_next):
    if request.url.path.startswith("/static/"):
        return await call_next(request)

    profile = get_product_profile()
    user = await get_current_user(request)
    from app.i18n import request_locale
    req_loc = request_locale(request, profile)
    enabled_markets = get_user_enabled_markets(
        profile,
        is_admin=is_admin_user(user),
        locale=req_loc,
    )
    request.state.current_user = user
    request.state.enabled_markets = enabled_markets

    market = request.query_params.get("market")
    if (
        market
        and request.url.path.startswith(("/api/", "/tab/"))
        and market not in enabled_markets
    ):
        return JSONResponse(
            status_code=404,
            content={"detail": "Market is not available"},
        )
    return await call_next(request)


# Static files
app.mount("/static", StaticFiles(directory="app/static"), name="static")

app.include_router(health_router)
app.include_router(auth_router, prefix="/api")
app.include_router(signals_router, prefix="/api")
app.include_router(portfolio_router, prefix="/api")
app.include_router(scanners_router, prefix="/api")
app.include_router(favorites_router, prefix="/api")
app.include_router(data_router, prefix="/api")
app.include_router(charts_router, prefix="/api")
app.include_router(locale_router, prefix="/api")
app.include_router(public_extension_router, prefix="/api")
app.include_router(public_content_router, prefix="/api")
app.include_router(payments_router)
app.include_router(ui_router)
app.include_router(crypto_picks_router)
app.include_router(market_regime_router)
app.include_router(short_term_router)
app.include_router(long_term_router)
app.include_router(forward_confirmation_router)
app.include_router(live_momentum_router)
app.include_router(seo_router)


@app.exception_handler(StarletteHTTPException)
async def custom_http_exception_handler(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404 and not request.url.path.startswith(("/api/", "/tab/")):
        accept = request.headers.get("accept", "")
        if "text/html" in accept or "*/*" in accept or not accept:
            return templates.TemplateResponse(
                request,
                "seo/404.html",
                {"request": request},
                status_code=404,
            )
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


async def _get_dashboard_context(market: str = "crypto"):
    try:
        async with get_connection() as conn:
            pairs = await fetch_pairs(conn, market, 0.5)
            st = await db_status(conn)
    except Exception:
        return {"n_active": 0, "n_total": 0, "best_signal": None,
                "volatility": "Низкая", "last_analysis": None}

    if pairs.empty:
        return {"n_active": 0, "n_total": 0, "best_signal": None,
                "volatility": "Низкая", "last_analysis": None}

    active = pairs[pairs["signal_type"] != "wait"]
    n_active = len(active)
    regime = pairs.iloc[0].get("market_regime") or "normal"
    volatility = {
        "stress": "Стрессовая",
        "elevated": "Повышенная",
        "normal": "Обычная",
    }.get(regime, "Обычная")

    best = None
    if not active.empty:
        br = active.iloc[0]
        best = {"pair": f"{br['ticker_a']}/{br['ticker_b']}",
                "z_now": round(float(br.get("z_now", 0) or 0), 2),
                "strength": br.get("strength", "Нет")}

    return {
        "n_active": n_active,
        "n_total": len(pairs),
        "best_signal": best,
        "volatility": volatility,
        "last_analysis": st.get("last_analysis"),
        "db_tickers": st.get("n_tickers", 0),
        "db_rows": st.get("n_rows", 0),
    }


@app.get("/", response_class=HTMLResponse)
async def landing(request: Request):
    """Public product landing page with bot-safe browser locale redirect."""
    from fastapi.responses import RedirectResponse
    from app.i18n import LOCALE_COOKIE_NAME, detect_browser_locale

    profile = get_product_profile()
    explicit = request.query_params.get("lang") or request.cookies.get(LOCALE_COOKIE_NAME)
    if not explicit:
        detected = detect_browser_locale(request, profile)
        if detected and detected != "ru":
            slug = "pt-br" if detected.lower() == "pt-br" else detected.lower()
            if slug in ("en", "de", "fr", "es", "pt-br"):
                return RedirectResponse(
                    url=f"/{slug}/",
                    status_code=302,
                    headers={"Vary": "Accept-Language"},
                )

    response = templates.TemplateResponse(request, "landing.html", {
        "request": request,
    })
    if request.query_params.get("lang") in profile.supported_locales:
        is_https = (
            request.headers.get("x-forwarded-proto", "").split(",", 1)[0].strip().lower() == "https"
            or request.url.scheme == "https"
        )
        response.set_cookie(
            key=LOCALE_COOKIE_NAME,
            value=request.query_params["lang"],
            max_age=365 * 24 * 60 * 60,
            secure=is_https,
            samesite="lax",
            path="/",
        )
    return response


@app.get("/privacy/extension", response_class=HTMLResponse)
async def extension_privacy(request: Request):
    """Public localized privacy policy for regional browser extensions."""
    return templates.TemplateResponse(request, "extension_privacy.html", {
        "request": request,
        "profile": get_product_profile(),
    })


@app.get("/app", response_class=HTMLResponse)
async def app_page(
    request: Request,
    market: str | None = Query(None),
):
    """Full app page."""
    user = getattr(request.state, "current_user", None)
    if user is None:
        user = await get_current_user(request)
    enabled_markets = getattr(
        request.state,
        "enabled_markets",
        get_product_profile().enabled_markets,
    )
    market = normalize_market(market, enabled_markets=enabled_markets)
    access = await get_access_state(user)
    dash = (
        await _get_dashboard_context(market)
        if access.has_access
        else {
            "n_active": 0,
            "n_total": 0,
            "best_signal": None,
            "volatility": "—",
            "last_analysis": None,
        }
    )
    response = templates.TemplateResponse(request, "index.html", {
        "request": request,
        "settings": settings,
        "market": market,
        "access": access.as_dict(),
        **dash,
    })
    requested_lang = request.query_params.get("lang")
    if requested_lang and requested_lang in get_product_profile().supported_locales:
        from app.i18n import LOCALE_COOKIE_NAME
        is_https = (
            request.headers.get("x-forwarded-proto", "").split(",", 1)[0].strip().lower() == "https"
            or request.url.scheme == "https"
        )
        response.set_cookie(
            key=LOCALE_COOKIE_NAME,
            value=requested_lang,
            max_age=365 * 24 * 60 * 60,
            secure=is_https,
            samesite="lax",
            path="/",
        )
    return response


@app.get("/ru/privacy-policy", response_class=HTMLResponse)
@app.get("/ru/privacy", response_class=HTMLResponse)
async def privacy_policy_ru_page(request: Request):
    html_content = """<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Политика конфиденциальности — MEANX</title>
  <style>
    body{margin:0;background:#0a0f14;color:#e5e7eb;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;line-height:1.65}
    .wrap{max-width:760px;margin:0 auto;padding:48px 20px}
    h1{font-size:28px;color:#fff;margin:0 0 8px}
    h2{font-size:18px;color:#34d399;margin:28px 0 8px}
    p,li{color:#cbd5e1;font-size:15px}
    a{color:#34d399;text-decoration:none}
    .meta{color:#64748b;font-size:13px;margin-bottom:28px}
  </style>
</head>
<body>
  <div class="wrap">
    <p><a href="/">← На главную MEANX</a></p>
    <h1>Политика конфиденциальности</h1>
    <div class="meta">Обновлено: декабрь 2026 · meanx.pro</div>
    <p>MEANX предоставляет сервис количественной рыночной аналитики, скринеры коинтеграции и статистические расчёты. Мы собираем только минимальный объём данных, необходимый для работы аккаунта и улучшения интерфейса.</p>
    <h2>1. Какие данные мы собираем</h2>
    <ul>
      <li><strong>Email аккаунта:</strong> передаётся при входе через Magic Link или Google OAuth для идентификации пользователя, предоставления 3-дневного пробного периода и сохранения избранных пар.</li>
      <li><strong>Статус оплаты:</strong> платежи обрабатываются платёжными провайдерами PayAnyWay и PayPal. MEANX не получает и не хранит данные банковских карт.</li>
      <li><strong>Аналитика интерфейса:</strong> мы используем Microsoft Clarity для анализа удобства интерфейса (клики, глубина прокрутки, навигация) с автоматическим маскированием чувствительных полей.</li>
    </ul>
    <h2>2. Как используются данные</h2>
    <p>Email используется исключительно для входа в сервис, управления доступом по подписке и важных технических уведомлений. Мы не продаём и не передаём персональные данные рекламным сетям.</p>
    <h2>3. Хранение и удаление данных</h2>
    <p>Вы можете в любой момент запросить экспорт или удаление данных вашего аккаунта, написав на <a href="mailto:auth@meanx.pro">auth@meanx.pro</a>.</p>
    <h2>4. Отказ от ответственности</h2>
    <p>Все метрики, Z-score, тесты коинтеграции и бэктесты в MEANX носят исключительно статистический и информационно-исследовательский характер и не являются индивидуальной инвестиционной рекомендацией (ИИР).</p>
  </div>
</body>
</html>"""
    return HTMLResponse(content=html_content)


@app.get("/en/privacy", response_class=HTMLResponse)
@app.get("/en/privacy-policy", response_class=HTMLResponse)
@app.get("/de/privacy", response_class=HTMLResponse)
@app.get("/fr/privacy", response_class=HTMLResponse)
@app.get("/es/privacy", response_class=HTMLResponse)
@app.get("/pt-br/privacy", response_class=HTMLResponse)
@app.get("/privacy-policy", response_class=HTMLResponse)
@app.get("/terms", response_class=HTMLResponse)
@app.get("/privacy", response_class=HTMLResponse)
async def privacy_policy_page(request: Request):
    html_content = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Privacy Policy — MEANX</title>
  <style>
    body{margin:0;background:#0a0f14;color:#e5e7eb;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;line-height:1.65}
    .wrap{max-width:760px;margin:0 auto;padding:48px 20px}
    h1{font-size:28px;color:#fff;margin:0 0 8px}
    h2{font-size:18px;color:#34d399;margin:28px 0 8px}
    p,li{color:#cbd5e1;font-size:15px}
    a{color:#34d399;text-decoration:none}
    .meta{color:#64748b;font-size:13px;margin-bottom:28px}
  </style>
</head>
<body>
  <div class="wrap">
    <p><a href="/">← Back to MEANX</a></p>
    <h1>Privacy Policy</h1>
    <div class="meta">Last updated: December 2026 · meanx.pro</div>
    <p>MEANX provides quantitative market analytics, cointegration screeners, and statistical tools. We collect only the minimum data needed to operate your account and improve the product.</p>
    <h2>1. Information We Collect</h2>
    <ul>
      <li><strong>Account email:</strong> collected when you sign in via Magic Link or Google OAuth to identify your account, manage your 3-day free trial, and save your watchlist.</li>
      <li><strong>Payment status:</strong> payments are processed by PayPal or PayAnyWay. MEANX never stores your credit card details.</li>
      <li><strong>Product analytics:</strong> we use Microsoft Clarity to understand aggregated UX behavior (clicks, scroll depth, navigation) with automatic masking of sensitive inputs.</li>
    </ul>
    <h2>2. How We Use Your Information</h2>
    <p>We use your email solely for authentication, subscription access management, and essential service notices. We do not sell or share your personal data with third-party advertisers.</p>
    <h2>3. Data Retention &amp; Deletion</h2>
    <p>You may request export or deletion of your account data at any time by contacting <a href="mailto:auth@meanx.pro">auth@meanx.pro</a>.</p>
    <h2>4. Disclaimer</h2>
    <p>All metrics, Z-scores, cointegration tests, and backtests on MEANX are for statistical and educational research only and do not constitute financial or investment advice.</p>
  </div>
</body>
</html>"""
    return HTMLResponse(content=html_content)


# Register wildcard /{locale} international SEO router LAST so /app, /, /news, /blog match first.
app.include_router(seo_intl_router)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.host, port=settings.port)
