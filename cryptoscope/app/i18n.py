"""Small server-side localization layer for rendered HTML."""

from __future__ import annotations

from html import escape
from html.parser import HTMLParser
import re

from fastapi import Request

from app.product import BASE_PRODUCT_NAME, ProductProfile, get_product_profile
from app.translations import TRANSLATIONS

LOCALE_COOKIE_NAME = "cryptoscope_locale"
TRANSLATABLE_ATTRIBUTES = {
    "title",
    "placeholder",
    "aria-label",
    "alt",
    "content",
}
TRANSLATION_PATTERNS = {
    locale: re.compile(
        "|".join(
            re.escape(source)
            for source in sorted(phrases, key=len, reverse=True)
        )
    )
    for locale, phrases in TRANSLATIONS.items()
}


BOT_USER_AGENT_TOKENS = (
    "bot",
    "crawler",
    "spider",
    "slurp",
    "yandex",
    "google",
    "bing",
    "duckduck",
    "baiduspider",
    "gptbot",
    "oai-searchbot",
    "chatgpt-user",
    "claudebot",
    "perplexitybot",
    "applebot",
    "ahrefs",
    "semrush",
    "facebookexternalhit",
    "telegrambot",
    "whatsapp",
    "curl/",
    "python-urllib",
    "httpx",
    "wget",
)


def is_crawler_request(request: Request) -> bool:
    ua = (request.headers.get("user-agent") or "").lower()
    if not ua:
        return True
    return any(tok in ua for tok in BOT_USER_AGENT_TOKENS)


def detect_browser_locale(
    request: Request,
    profile: ProductProfile | None = None,
) -> str | None:
    profile = profile or get_product_profile()
    header = (request.headers.get("accept-language") or "").strip()
    if not header or is_crawler_request(request):
        return None

    supported_map = {loc.lower(): loc for loc in profile.supported_locales}
    parsed: list[tuple[float, int, str]] = []
    for idx, part in enumerate(header.split(",")):
        piece = part.strip()
        if not piece:
            continue
        segs = [s.strip() for s in piece.split(";")]
        lang_tag = segs[0].lower()
        q = 1.0
        for seg in segs[1:]:
            if seg.startswith("q="):
                try:
                    q = float(seg[2:])
                except ValueError:
                    q = 0.0
        parsed.append((q, -idx, lang_tag))

    parsed.sort(reverse=True)
    for _, _, tag in parsed:
        if tag in supported_map:
            return supported_map[tag]
        base = tag.split("-", 1)[0]
        if base == "pt" and "pt-br" in supported_map:
            return supported_map["pt-br"]
        if base in supported_map:
            return supported_map[base]

    # Browser sent Accept-Language with a non-RU language (e.g. pl, nl, it, ja) -> default to EN
    if "en" in supported_map:
        return supported_map["en"]
    return None


def request_locale(
    request: Request,
    profile: ProductProfile | None = None,
) -> str:
    profile = profile or get_product_profile()
    requested = request.query_params.get("lang") or request.cookies.get(
        LOCALE_COOKIE_NAME
    )
    if requested in profile.supported_locales:
        return requested
    detected = detect_browser_locale(request, profile)
    if detected in profile.supported_locales:
        return detected
    return profile.locale


# Russian source phrases are used as stable message IDs while the legacy
# templates are progressively migrated to explicit translation keys.
def translate_text(text: str, locale: str, profile: ProductProfile) -> str:
    if locale == "ru":
        return text
    phrases = TRANSLATIONS.get(locale, {})
    pattern = TRANSLATION_PATTERNS.get(locale)
    translated = (
        pattern.sub(lambda match: phrases[match.group(0)], text)
        if pattern
        else text
    )
    if (
        profile.name != BASE_PRODUCT_NAME
        and BASE_PRODUCT_NAME in translated
        and profile.name not in translated
    ):
        translated = translated.replace(BASE_PRODUCT_NAME, profile.name)
    return translated


class _LocalizedHTMLParser(HTMLParser):
    def __init__(self, locale: str, profile: ProductProfile):
        super().__init__(convert_charrefs=False)
        self.locale = locale
        self.profile = profile
        self.output: list[str] = []
        self.raw_text_depth = 0

    def handle_decl(self, decl):
        self.output.append(f"<!{decl}>")

    def handle_comment(self, data):
        self.output.append(f"<!--{data}-->")

    def handle_starttag(self, tag, attrs):
        rendered_attrs = []
        for name, value in attrs:
            if value is None:
                rendered_attrs.append(name)
                continue
            if name in TRANSLATABLE_ATTRIBUTES:
                value = translate_text(value, self.locale, self.profile)
            rendered_attrs.append(f'{name}="{escape(value, quote=True)}"')
        suffix = f" {' '.join(rendered_attrs)}" if rendered_attrs else ""
        self.output.append(f"<{tag}{suffix}>")
        if tag in {"script", "style"}:
            self.raw_text_depth += 1

    def handle_startendtag(self, tag, attrs):
        rendered_attrs = []
        for name, value in attrs:
            if value is None:
                rendered_attrs.append(name)
                continue
            if name in TRANSLATABLE_ATTRIBUTES:
                value = translate_text(value, self.locale, self.profile)
            rendered_attrs.append(f'{name}="{escape(value, quote=True)}"')
        suffix = f" {' '.join(rendered_attrs)}" if rendered_attrs else ""
        self.output.append(f"<{tag}{suffix}/>")

    def handle_endtag(self, tag):
        self.output.append(f"</{tag}>")
        if tag in {"script", "style"} and self.raw_text_depth:
            self.raw_text_depth -= 1

    def handle_data(self, data):
        if self.raw_text_depth:
            self.output.append(data)
        else:
            self.output.append(
                translate_text(data, self.locale, self.profile)
            )

    def handle_entityref(self, name):
        self.output.append(f"&{name};")

    def handle_charref(self, name):
        self.output.append(f"&#{name};")

    def handle_pi(self, data):
        self.output.append(f"<?{data}>")

    def handle_unknown_decl(self, data):
        self.output.append(f"<![{data}]>")


def localize_html(
    html: str,
    locale: str,
    profile: ProductProfile,
) -> str:
    if locale == "ru" and profile.name == BASE_PRODUCT_NAME:
        return html
    parser = _LocalizedHTMLParser(locale, profile)
    parser.feed(html)
    parser.close()
    return "".join(parser.output)
