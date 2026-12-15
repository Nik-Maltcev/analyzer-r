"""Daily Microsoft Clarity + MEANX user growth email digest via Resend."""

from __future__ import annotations

import html
import json
import os
import sqlite3
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

CLARITY_API_URL = "https://www.clarity.ms/export-data/api/v1/project-live-insights"
RESEND_API_URL = "https://api.resend.com/emails"


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def _fetch_clarity(token: str, dimension1: str, num_of_days: int = 1) -> list[dict]:
    qs = urllib.parse.urlencode({"numOfDays": str(num_of_days), "dimension1": dimension1})
    req = urllib.request.Request(
        f"{CLARITY_API_URL}?{qs}",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "MEANX-Analytics/1.0",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return data if isinstance(data, list) else []


def _extract_metric(payload: list[dict], metric_name: str) -> list[dict]:
    for item in payload:
        if item.get("metricName") == metric_name:
            info = item.get("information")
            if isinstance(info, list):
                return info
    return []


def _to_int(val) -> int:
    try:
        return int(float(str(val).replace(",", "")))
    except Exception:
        return 0


def _summarize_traffic(payload: list[dict], dim_key: str) -> tuple[dict, list[tuple[str, int, int]]]:
    rows = _extract_metric(payload, "Traffic")
    total_sessions = 0
    total_users = 0
    bot_sessions = 0
    breakdown: list[tuple[str, int, int]] = []
    for row in rows:
        label = str(row.get(dim_key) or row.get("ReferrerUrl") or row.get("Country") or row.get("Device") or "Direct / Unknown").strip()
        if not label or label.lower() == "null":
            label = "Direct / Unknown"
        sessions = _to_int(row.get("totalSessionCount"))
        bots = _to_int(row.get("totalBotSessionCount"))
        users = _to_int(row.get("distinctUserCount"))
        total_sessions += sessions
        bot_sessions += bots
        total_users += users
        breakdown.append((label, sessions, users))
    breakdown.sort(key=lambda x: (-x[1], -x[2], x[0]))

    # Dead / Rage clicks if present
    dead_clicks = sum(_to_int(r.get("subTotal")) for r in _extract_metric(payload, "DeadClickCount"))
    rage_clicks = sum(_to_int(r.get("subTotal")) for r in _extract_metric(payload, "RageClickCount"))

    summary = {
        "total_sessions": total_sessions,
        "bot_sessions": bot_sessions,
        "distinct_users": total_users,
        "dead_clicks": dead_clicks,
        "rage_clicks": rage_clicks,
    }
    return summary, breakdown


def _query_db_users(db_path: str) -> dict:
    out = {
        "total_users": 0,
        "new_24h": 0,
        "new_7d": 0,
        "active_trials": 0,
        "paid_subs": 0,
        "recent_emails": [],
    }
    if not Path(db_path).exists():
        return out
    conn = sqlite3.connect(db_path, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        out["total_users"] = cur.execute("SELECT COUNT(*) FROM auth_users").fetchone()[0]
        out["new_24h"] = cur.execute(
            "SELECT COUNT(*) FROM auth_users WHERE created_at >= datetime('now', '-24 hours')"
        ).fetchone()[0]
        out["new_7d"] = cur.execute(
            "SELECT COUNT(*) FROM auth_users WHERE created_at >= datetime('now', '-7 days')"
        ).fetchone()[0]
        out["active_trials"] = cur.execute(
            "SELECT COUNT(*) FROM auth_users WHERE trial_ends_at > datetime('now')"
        ).fetchone()[0]
        try:
            out["paid_subs"] = cur.execute(
                "SELECT COUNT(*) FROM user_subscriptions WHERE status = 'active' AND ends_at > datetime('now')"
            ).fetchone()[0]
        except Exception:
            out["paid_subs"] = cur.execute("SELECT COUNT(*) FROM user_subscriptions").fetchone()[0]
        rows = cur.execute(
            "SELECT email, created_at FROM auth_users WHERE created_at >= datetime('now', '-24 hours') ORDER BY created_at DESC LIMIT 20"
        ).fetchall()
        out["recent_emails"] = [(str(r["email"]), str(r["created_at"])) for r in rows]
    finally:
        conn.close()
    return out


def _render_table(title: str, rows: list[tuple[str, int, int]], limit: int = 12) -> str:
    if not rows:
        return f"<h3 style='margin:20px 0 8px;font-size:15px;color:#0f172a'>{html.escape(title)}</h3><p style='color:#64748b;font-size:13px'>Нет данных за последние 24ч.</p>"
    trs = []
    for label, sessions, users in rows[:limit]:
        short = label if len(label) <= 70 else label[:67] + "..."
        trs.append(
            "<tr>"
            f"<td style='padding:6px 10px;border-bottom:1px solid #e2e8f0;font-size:13px'>{html.escape(short)}</td>"
            f"<td style='padding:6px 10px;border-bottom:1px solid #e2e8f0;font-size:13px;text-align:right;font-weight:600'>{sessions}</td>"
            f"<td style='padding:6px 10px;border-bottom:1px solid #e2e8f0;font-size:13px;text-align:right'>{users}</td>"
            "</tr>"
        )
    return (
        f"<h3 style='margin:20px 0 8px;font-size:15px;color:#0f172a'>{html.escape(title)}</h3>"
        "<table style='width:100%;border-collapse:collapse;background:#ffffff;border:1px solid #e2e8f0;border-radius:6px'>"
        "<thead><tr style='background:#f8fafc'>"
        "<th style='padding:8px 10px;text-align:left;font-size:12px;color:#475569'>Источник / Группа</th>"
        "<th style='padding:8px 10px;text-align:right;font-size:12px;color:#475569'>Сессии</th>"
        "<th style='padding:8px 10px;text-align:right;font-size:12px;color:#475569'>Юзеры</th>"
        "</tr></thead>"
        f"<tbody>{''.join(trs)}</tbody></table>"
    )


def build_and_send_report() -> None:
    _load_env_file(Path("/srv/meanx/.env"))
    _load_env_file(Path(".env"))

    clarity_token = os.getenv("CLARITY_API_TOKEN", "").strip()
    resend_key = os.getenv("RESEND_API_KEY", "").strip()
    from_email = os.getenv("RESEND_FROM_EMAIL", "auth@meanx.pro").strip()
    to_email = os.getenv("CLARITY_REPORT_EMAIL", "nikmaltcev98@gmail.com").strip()
    db_path = os.getenv("MEANX_HOST_DB_PATH") or (
        "/srv/meanx-data/market.db" if Path("/srv/meanx-data/market.db").exists() else os.getenv("DB_PATH", "/data/market.db")
    )

    if not resend_key:
        raise RuntimeError("RESEND_API_KEY is not configured")

    today = datetime.now(UTC).strftime("%Y-%m-%d")
    users = _query_db_users(db_path)

    clarity_error = None
    ref_summary = {"total_sessions": 0, "bot_sessions": 0, "distinct_users": 0, "dead_clicks": 0, "rage_clicks": 0}
    ref_rows: list[tuple[str, int, int]] = []
    country_rows: list[tuple[str, int, int]] = []
    device_rows: list[tuple[str, int, int]] = []

    if clarity_token:
        try:
            ref_payload = _fetch_clarity(clarity_token, "ReferrerUrl", num_of_days=1)
            ref_summary, ref_rows = _summarize_traffic(ref_payload, "ReferrerUrl")
            country_payload = _fetch_clarity(clarity_token, "Country", num_of_days=1)
            _, country_rows = _summarize_traffic(country_payload, "Country")
            device_payload = _fetch_clarity(clarity_token, "Device", num_of_days=1)
            _, device_rows = _summarize_traffic(device_payload, "Device")
        except Exception as exc:
            clarity_error = str(exc)
    else:
        clarity_error = "CLARITY_API_TOKEN is not configured"

    recent_html = ""
    if users["recent_emails"]:
        items = "".join(
            f"<li style='font-size:13px;margin:2px 0'><code>{html.escape(e)}</code> ({html.escape(dt)})</li>"
            for e, dt in users["recent_emails"]
        )
        recent_html = f"<h3 style='margin:20px 0 8px;font-size:15px;color:#0f172a'>Новые регистрации за 24ч</h3><ul style='margin:0;padding-left:18px'>{items}</ul>"

    clarity_note = (
        f"<p style='background:#fef2f2;color:#b91c1c;padding:10px 12px;border-radius:6px;font-size:13px'>Clarity API warning: {html.escape(clarity_error)}</p>"
        if clarity_error
        else ""
    )

    html_body = f"""
    <div style="font-family:Arial,sans-serif;max-width:640px;margin:0 auto;padding:24px;color:#0f172a;background:#f8fafc">
      <div style="background:#0f172a;color:#ffffff;padding:18px 22px;border-radius:10px 10px 0 0">
        <div style="font-size:11px;letter-spacing:1px;text-transform:uppercase;color:#34d399">MEANX Daily Analytics</div>
        <h1 style="margin:6px 0 0;font-size:20px">Отчёт за 24 часа · {today}</h1>
      </div>
      <div style="background:#ffffff;padding:22px;border:1px solid #e2e8f0;border-top:none;border-radius:0 0 10px 10px">
        {clarity_note}
        <table style="width:100%;border-collapse:separate;border-spacing:8px;margin:0 -8px 12px">
          <tr>
            <td style="background:#f1f5f9;padding:12px;border-radius:8px;text-align:center">
              <div style="font-size:11px;color:#64748b">Визиты (Clarity 24ч)</div>
              <div style="font-size:22px;font-weight:700;color:#0f172a">{ref_summary['total_sessions']}</div>
              <div style="font-size:11px;color:#64748b">уник.: {ref_summary['distinct_users']} · боты: {ref_summary['bot_sessions']}</div>
            </td>
            <td style="background:#ecfdf5;padding:12px;border-radius:8px;text-align:center">
              <div style="font-size:11px;color:#047857">Новые реги (24ч)</div>
              <div style="font-size:22px;font-weight:700;color:#065f46">+{users['new_24h']}</div>
              <div style="font-size:11px;color:#047857">за 7д: +{users['new_7d']} · всего: {users['total_users']}</div>
            </td>
            <td style="background:#f1f5f9;padding:12px;border-radius:8px;text-align:center">
              <div style="font-size:11px;color:#64748b">UX-сигналы</div>
              <div style="font-size:18px;font-weight:700;color:#0f172a">{ref_summary['dead_clicks']} / {ref_summary['rage_clicks']}</div>
              <div style="font-size:11px;color:#64748b">Dead / Rage clicks</div>
            </td>
          </tr>
        </table>
        <p style="font-size:13px;color:#475569;margin:0 0 14px">
          Активных триалов: <b>{users['active_trials']}</b> · Платных подписок: <b>{users['paid_subs']}</b>
        </p>
        {recent_html}
        {_render_table('Откуда пришли (Referrer, 24ч)', ref_rows, limit=12)}
        {_render_table('Страны (24ч)', country_rows, limit=10)}
        {_render_table('Устройства (24ч)', device_rows, limit=5)}
        <p style="margin:24px 0 0;font-size:12px;color:#94a3b8">
          Открыть <a href="https://clarity.microsoft.com/projects/view/zrjljzxsql/dashboard" style="color:#2563eb">Microsoft Clarity Dashboard</a>
        </p>
      </div>
    </div>
    """

    subject = (
        f"MEANX {today}: {ref_summary['total_sessions']} визитов, "
        f"+{users['new_24h']} новых юзеров (всего {users['total_users']})"
    )

    payload = {
        "from": f"MEANX Analytics <{from_email}>" if "<" not in from_email else from_email,
        "to": [to_email],
        "subject": subject,
        "html": html_body,
    }
    headers = {
        "Authorization": f"Bearer {resend_key}",
        "Content-Type": "application/json",
        "User-Agent": "MEANX-Analytics/1.0",
    }
    req = urllib.request.Request(
        RESEND_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        print("SENT:", resp.status, resp.read().decode("utf-8"))


if __name__ == "__main__":
    build_and_send_report()
