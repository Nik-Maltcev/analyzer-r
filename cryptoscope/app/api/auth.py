"""Passwordless authentication through one-time links sent by Resend."""

from datetime import UTC, datetime, timedelta
from contextvars import ContextVar
from email.utils import parseaddr
from html import escape
import os
import re
import secrets
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from app.auth import (
    SESSION_COOKIE_NAME,
    AuthUser,
    auth_is_configured,
    get_current_user,
    google_oauth_is_configured,
    hash_auth_token,
    require_current_user,
)
from app.config import get_settings
from app.db.database import get_connection
from app.i18n import request_locale, translate_text
from app.product import get_product_profile

router = APIRouter(prefix="/auth", tags=["auth"])
GOOGLE_OAUTH_COOKIE_NAME = "meanx_google_oauth"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
EMAIL_CONTEXT: ContextVar[tuple[str, str] | None] = ContextVar(
    "email_context",
    default=None,
)
EMAIL_COPY = {
    "ru": {
        "subject": "Вход в {product}",
        "title": "Вход в {product}",
        "intro": "Нажмите кнопку, чтобы войти. Ссылка действует {ttl} минут и сработает один раз.",
        "button": "Войти в {product}",
        "ignore": "Если вы не запрашивали вход, просто проигнорируйте письмо.",
        "open": "Откройте одноразовую ссылку",
        "expires": "Ссылка действует {ttl} минут.",
    },
    "en": {
        "subject": "Sign in to {product}",
        "title": "Sign in to {product}",
        "intro": "Click the button to sign in. The link is valid for {ttl} minutes and can be used once.",
        "button": "Sign in to {product}",
        "ignore": "If you did not request this link, you can ignore this email.",
        "open": "Open your one-time sign-in link",
        "expires": "The link is valid for {ttl} minutes.",
    },
    "pt-BR": {
        "subject": "Entrar no {product}",
        "title": "Entrar no {product}",
        "intro": "Clique no botão para entrar. O link é válido por {ttl} minutos e funciona uma única vez.",
        "button": "Entrar no {product}",
        "ignore": "Se você não solicitou este acesso, ignore este e-mail.",
        "open": "Abra seu link de acesso de uso único",
        "expires": "O link é válido por {ttl} minutos.",
    },
    "de": {
        "subject": "Anmelden bei {product}",
        "title": "Anmelden bei {product}",
        "intro": "Klicken Sie auf die Schaltfläche, um sich anzumelden. Der Link ist {ttl} Minuten gültig und einmalig verwendbar.",
        "button": "Bei {product} anmelden",
        "ignore": "Falls Sie diesen Link nicht angefordert haben, können Sie diese E-Mail ignorieren.",
        "open": "Öffnen Sie Ihren einmaligen Anmeldelink",
        "expires": "Der Link ist {ttl} Minuten gültig.",
    },
    "fr": {
        "subject": "Connexion à {product}",
        "title": "Connexion à {product}",
        "intro": "Cliquez sur le bouton pour vous connecter. Le lien est valable {ttl} minutes et utilisable une seule fois.",
        "button": "Se connecter à {product}",
        "ignore": "Si vous n'avez pas demandé ce lien, vous pouvez ignorer cet e-mail.",
        "open": "Ouvrez votre lien de connexion à usage unique",
        "expires": "Le lien est valable {ttl} minutes.",
    },
    "es": {
        "subject": "Iniciar sesión en {product}",
        "title": "Iniciar sesión en {product}",
        "intro": "Haz clic en el botón para iniciar sesión. El enlace es válido durante {ttl} minutos y de un solo uso.",
        "button": "Entrar a {product}",
        "ignore": "Si no solicitaste este acceso, puedes ignorar este correo.",
        "open": "Abre tu enlace de acceso de un solo uso",
        "expires": "El enlace es válido durante {ttl} minutos.",
    },
    "id": {
        "subject": "Masuk ke {product}",
        "title": "Masuk ke {product}",
        "intro": "Klik tombol untuk masuk. Tautan berlaku selama {ttl} menit dan hanya dapat digunakan sekali.",
        "button": "Masuk ke {product}",
        "ignore": "Jika Anda tidak meminta akses ini, abaikan email ini.",
        "open": "Buka tautan masuk sekali pakai",
        "expires": "Tautan berlaku selama {ttl} menit.",
    },
}


class MagicLinkPayload(BaseModel):
    email: str
    next_path: str | None = None


def _normalize_email(value: str, locale: str = "ru") -> str:
    email = parseaddr(value.strip())[1].strip().lower()
    if len(email) > 254 or not EMAIL_PATTERN.fullmatch(email):
        profile = get_product_profile()
        raise HTTPException(
            status_code=422,
            detail=translate_text(
                "Проверьте адрес электронной почты",
                locale,
                profile,
            ),
        )
    return email


def _utc_sql(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


def _request_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        # Use the rightmost IP appended by our trusted reverse proxy (Caddy)
        return forwarded.rsplit(",", 1)[-1].strip()[:128]
    return (request.client.host if request.client else "unknown")[:128]


def _safe_redirect_path(value: str | None) -> str:
    if not value or not value.startswith("/") or value.startswith("//"):
        return "/"
    if "\\" in value or any(ord(c) < 32 for c in value):
        return "/"
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc:
        return "/"
    query = urlencode([
        (key, item)
        for key, item in parse_qsl(parsed.query, keep_blank_values=True)
        if key != "auth"
    ])
    return urlunsplit(("", "", parsed.path or "/", query, parsed.fragment))


def _with_auth_result(path: str, result: str) -> str:
    parsed = urlsplit(path)
    query = parse_qsl(parsed.query, keep_blank_values=True)
    query.append(("auth", result))
    return urlunsplit((
        "",
        "",
        parsed.path or "/",
        urlencode(query),
        parsed.fragment,
    ))


def _base_url(request: Request) -> str:
    settings = get_settings()
    if settings.app_base_url:
        return settings.app_base_url.rstrip("/")
    railway_domain = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "").strip()
    if railway_domain:
        return f"https://{railway_domain}".rstrip("/")
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("x-forwarded-host", request.headers.get("host", ""))
    return f"{scheme}://{host}".rstrip("/")


def _cookie_is_secure(request: Request) -> bool:
    settings = get_settings()
    forwarded_proto = request.headers.get("x-forwarded-proto", "")
    return (
        forwarded_proto.split(",", 1)[0].strip().lower() == "https"
        or request.url.scheme == "https"
        or settings.app_base_url.lower().startswith("https://")
        or bool(os.environ.get("RAILWAY_PUBLIC_DOMAIN"))
    )


async def send_magic_link_email(email: str, magic_link: str, request_id: str) -> None:
    settings = get_settings()
    if not settings.resend_api_key:
        raise RuntimeError("RESEND_API_KEY is not configured")

    safe_link = escape(magic_link, quote=True)
    profile = get_product_profile(settings)
    locale, product_name = EMAIL_CONTEXT.get() or (
        profile.locale,
        profile.name,
    )
    copy = EMAIL_COPY.get(locale, EMAIL_COPY["en"])
    safe_product_name = escape(product_name)
    ttl = settings.magic_link_ttl_minutes
    sender = settings.resend_from_email.replace("CryptoScope", product_name)
    payload = {
        "from": sender,
        "to": [email],
        "subject": copy["subject"].format(product=product_name),
        "html": (
            '<div style="font-family:Arial,sans-serif;max-width:520px;margin:auto;'
            'padding:32px;color:#172033">'
            '<h1 style="font-size:22px;margin:0 0 16px">'
            f'{copy["title"].format(product=safe_product_name)}</h1>'
            '<p style="line-height:1.55;margin:0 0 24px">'
            f'{copy["intro"].format(ttl=ttl)}'
            "</p>"
            f'<a href="{safe_link}" style="display:inline-block;padding:12px 20px;'
            'background:#2563eb;color:#fff;text-decoration:none;border-radius:6px;'
            f'font-weight:600">{copy["button"].format(product=safe_product_name)}</a>'
            '<p style="font-size:12px;color:#667085;line-height:1.5;margin:24px 0 0">'
            f'{copy["ignore"]}</p>'
            "</div>"
        ),
        "text": (
            f'{copy["title"].format(product=product_name)}\n\n'
            f'{copy["open"]}: {magic_link}\n\n'
            f'{copy["expires"].format(ttl=ttl)}'
        ),
    }
    headers = {
        "Authorization": f"Bearer {settings.resend_api_key}",
        "Content-Type": "application/json",
        "Idempotency-Key": request_id,
        "User-Agent": "MEANX/1.0",
    }
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(
            "https://api.resend.com/emails",
            headers=headers,
            json=payload,
        )
        response.raise_for_status()


@router.post("/magic-link")
async def request_magic_link(payload: MagicLinkPayload, request: Request):
    settings = get_settings()
    profile = get_product_profile(settings)
    locale = request_locale(request, profile)
    if not settings.resend_api_key:
        raise HTTPException(
            status_code=503,
            detail=translate_text(
                "Отправка писем пока не настроена",
                locale,
                profile,
            ),
        )

    email = _normalize_email(payload.email, locale)
    request_ip = _request_ip(request)
    now = datetime.now(UTC)
    token = secrets.token_urlsafe(32)
    token_hash = hash_auth_token(token)
    expires_at = now + timedelta(minutes=settings.magic_link_ttl_minutes)
    redirect_path = _safe_redirect_path(payload.next_path)

    async with get_connection() as conn:
        cursor = await conn.execute(
            """
            SELECT
                SUM(CASE WHEN email = ? THEN 1 ELSE 0 END) AS email_requests,
                SUM(CASE WHEN request_ip = ? THEN 1 ELSE 0 END) AS ip_requests
            FROM auth_magic_links
            WHERE created_at >= datetime('now', '-15 minutes')
            """,
            (email, request_ip),
        )
        rate_row = await cursor.fetchone()
        email_requests = int(rate_row["email_requests"] or 0)
        ip_requests = int(rate_row["ip_requests"] or 0)
        if email_requests >= 5 or ip_requests >= 20:
            raise HTTPException(
                status_code=429,
                detail=translate_text(
                    "Слишком много запросов. Попробуйте через 15 минут",
                    locale,
                    profile,
                ),
            )

        await conn.execute(
            """
            INSERT INTO auth_magic_links (
                token_hash, email, expires_at, request_ip, redirect_path
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                token_hash,
                email,
                _utc_sql(expires_at),
                request_ip,
                redirect_path,
            ),
        )
        await conn.commit()

    magic_link = f"{_base_url(request)}/api/auth/verify?token={quote(token)}"
    request_id = f"magic-link-{token_hash[:32]}"
    email_context_token = EMAIL_CONTEXT.set((locale, profile.name))
    try:
        await send_magic_link_email(email, magic_link, request_id)
    except (httpx.HTTPError, RuntimeError) as exc:
        async with get_connection() as conn:
            await conn.execute(
                "DELETE FROM auth_magic_links WHERE token_hash = ?",
                (token_hash,),
            )
            await conn.commit()
        raise HTTPException(
            status_code=502,
            detail=translate_text(
                "Не удалось отправить письмо. Попробуйте ещё раз",
                locale,
                profile,
            ),
        ) from exc
    finally:
        EMAIL_CONTEXT.reset(email_context_token)

    return {
        "ok": True,
        "message": translate_text(
            "Ссылка для входа отправлена на почту",
            locale,
            profile,
        ),
        "expires_in_minutes": settings.magic_link_ttl_minutes,
    }


async def _upsert_user_and_create_session(
    conn,
    email: str,
    settings,
) -> str:
    now = datetime.now(UTC)
    cursor = await conn.execute(
        "SELECT id FROM auth_users WHERE email = ? LIMIT 1",
        (email,),
    )
    user_row = await cursor.fetchone()
    user_id = str(user_row["id"]) if user_row else str(uuid4())
    if user_row:
        await conn.execute(
            "UPDATE auth_users SET last_login_at = datetime('now') WHERE id = ?",
            (user_id,),
        )
    else:
        await conn.execute(
            """
            INSERT INTO auth_users (
                id, email, last_login_at, trial_started_at, trial_ends_at
            )
            VALUES (
                ?, ?, datetime('now'), datetime('now'),
                datetime('now', '+' || ? || ' days')
            )
            """,
            (user_id, email, max(1, int(settings.trial_days))),
        )

    legacy_owner = settings.auth_legacy_owner_email.strip().lower()
    if legacy_owner and email == legacy_owner:
        await conn.execute(
            """
            UPDATE favorites
            SET user_id = ?
            WHERE user_id = 'local'
            """,
            (user_id,),
        )

    session_token = secrets.token_urlsafe(32)
    session_hash = hash_auth_token(session_token)
    session_expires = now + timedelta(days=settings.auth_session_days)
    await conn.execute(
        """
        INSERT INTO auth_sessions (token_hash, user_id, expires_at)
        VALUES (?, ?, ?)
        """,
        (session_hash, user_id, _utc_sql(session_expires)),
    )
    await conn.execute(
        """
        DELETE FROM auth_sessions
        WHERE expires_at <= datetime('now')
        """
    )
    return session_token


def _session_redirect_response(
    request: Request,
    redirect_path: str,
    session_token: str,
    settings,
) -> RedirectResponse:
    response = RedirectResponse(
        url=_with_auth_result(redirect_path, "success"),
        status_code=303,
    )
    response.set_cookie(
        SESSION_COOKIE_NAME,
        session_token,
        max_age=settings.auth_session_days * 24 * 60 * 60,
        httponly=True,
        secure=_cookie_is_secure(request),
        samesite="lax",
        path="/",
    )
    return response


@router.get("/verify")
async def verify_magic_link(token: str, request: Request):
    settings = get_settings()
    token_hash = hash_auth_token(token)

    async with get_connection() as conn:
        cursor = await conn.execute(
            """
            SELECT email, redirect_path
            FROM auth_magic_links
            WHERE token_hash = ?
              AND used_at IS NULL
              AND expires_at > datetime('now')
            LIMIT 1
            """,
            (token_hash,),
        )
        magic_row = await cursor.fetchone()
        if not magic_row:
            return RedirectResponse(url="/?auth=invalid", status_code=303)

        cursor = await conn.execute(
            """
            UPDATE auth_magic_links
            SET used_at = datetime('now')
            WHERE token_hash = ? AND used_at IS NULL
            """,
            (token_hash,),
        )
        if cursor.rowcount != 1:
            await conn.rollback()
            return RedirectResponse(url="/?auth=invalid", status_code=303)

        email = str(magic_row["email"])
        redirect_path = _safe_redirect_path(magic_row["redirect_path"])
        session_token = await _upsert_user_and_create_session(conn, email, settings)
        await conn.commit()

    return _session_redirect_response(request, redirect_path, session_token, settings)


@router.get("/google/start")
async def google_oauth_start(request: Request, next: str | None = None):
    settings = get_settings()
    if not google_oauth_is_configured():
        return RedirectResponse(url="/app?auth=google_unavailable", status_code=303)

    redirect_path = _safe_redirect_path(next or "/app")
    state = secrets.token_urlsafe(24)
    callback_url = f"{_base_url(request)}/api/auth/google/callback"
    params = urlencode(
        {
            "client_id": settings.google_client_id.strip(),
            "redirect_uri": callback_url,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "prompt": "select_account",
        }
    )
    response = RedirectResponse(url=f"{GOOGLE_AUTH_URL}?{params}", status_code=302)
    response.set_cookie(
        GOOGLE_OAUTH_COOKIE_NAME,
        f"{state}|{redirect_path}",
        max_age=600,
        httponly=True,
        secure=_cookie_is_secure(request),
        samesite="lax",
        path="/",
    )
    return response


@router.get("/google/callback")
async def google_oauth_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    settings = get_settings()
    raw_cookie = request.cookies.get(GOOGLE_OAUTH_COOKIE_NAME, "")
    expected_state = ""
    redirect_path = "/app"
    if "|" in raw_cookie:
        expected_state, saved_path = raw_cookie.split("|", 1)
        redirect_path = _safe_redirect_path(saved_path)

    def _error_redirect(reason: str) -> RedirectResponse:
        resp = RedirectResponse(
            url=_with_auth_result(redirect_path, reason),
            status_code=303,
        )
        resp.delete_cookie(GOOGLE_OAUTH_COOKIE_NAME, path="/")
        return resp

    if not google_oauth_is_configured():
        return _error_redirect("google_unavailable")
    if error or not code or not state or not expected_state:
        return _error_redirect("google_cancelled")
    if not secrets.compare_digest(state, expected_state):
        return _error_redirect("google_error")

    callback_url = f"{_base_url(request)}/api/auth/google/callback"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            token_resp = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": settings.google_client_id.strip(),
                    "client_secret": settings.google_client_secret.strip(),
                    "redirect_uri": callback_url,
                    "grant_type": "authorization_code",
                },
                headers={"Accept": "application/json"},
            )
            token_resp.raise_for_status()
            token_data = token_resp.json()
            access_token = str(token_data.get("access_token") or "").strip()
            if not access_token:
                return _error_redirect("google_error")

            userinfo_resp = await client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            userinfo_resp.raise_for_status()
            userinfo = userinfo_resp.json()
    except (httpx.HTTPError, ValueError):
        return _error_redirect("google_error")

    raw_email = str(userinfo.get("email") or "").strip().lower()
    email_verified = bool(userinfo.get("email_verified"))
    if not raw_email or not email_verified or not EMAIL_PATTERN.fullmatch(raw_email):
        return _error_redirect("google_error")

    async with get_connection() as conn:
        session_token = await _upsert_user_and_create_session(conn, raw_email, settings)
        await conn.commit()

    response = _session_redirect_response(request, redirect_path, session_token, settings)
    response.delete_cookie(GOOGLE_OAUTH_COOKIE_NAME, path="/")
    return response


@router.get("/me")
async def auth_me(user: AuthUser | None = Depends(get_current_user)):
    from app.access import get_access_state

    access = await get_access_state(user)
    if user is None:
        return {
            "authenticated": False,
            "auth_available": auth_is_configured(),
            "google_oauth_enabled": google_oauth_is_configured(),
            "email": None,
            "access": access.as_dict(),
        }
    return {
        "authenticated": True,
        "auth_available": True,
        "google_oauth_enabled": google_oauth_is_configured(),
        "email": user.email,
        "access": access.as_dict(),
    }


@router.post("/logout")
async def auth_logout(
    request: Request,
    user: AuthUser = Depends(require_current_user),
):
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        async with get_connection() as conn:
            await conn.execute(
                """
                DELETE FROM auth_sessions
                WHERE token_hash = ? AND user_id = ?
                """,
                (hash_auth_token(token), user.id),
            )
            await conn.commit()

    response = RedirectResponse(url="/", status_code=303)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return response
