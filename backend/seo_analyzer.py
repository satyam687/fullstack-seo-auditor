"""Core SEO analysis engine with live URL fetching, SSRF protection, and HTML auditing."""

from __future__ import annotations

import ipaddress
import json
import math
import re
import socket
import time
from collections import Counter
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup, Comment

from .config import (
    ALLOW_PRIVATE_URLS,
    FETCH_MAX_BYTES,
    FETCH_TIMEOUT_SECONDS,
    USER_AGENT,
)

# ---------------------------------------------------------------------------
# Sample HTML pages for instant offline demos and test seeding
# ---------------------------------------------------------------------------

SAMPLE_PAGES: dict[str, dict[str, str]] = {
    "optimized": {
        "label": "Optimized Landing Page (High Score)",
        "url": "https://northstarstudio.example/",
        "keyword": "custom seo tool",
        "html": """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Custom SEO Tool for Agencies &amp; WordPress Teams | Northstar</title>
  <meta name="description" content="Audit pages, track target keywords, inspect schema markup, and sync SEO health with WordPress using our fast, API-first custom SEO tool built for teams.">
  <meta name="robots" content="index, follow">
  <link rel="canonical" href="https://northstarstudio.example/">
  <meta property="og:title" content="Custom SEO Tool for Agencies &amp; WordPress Teams">
  <meta property="og:description" content="Full-stack technical SEO audits, keyword tracking, and WordPress REST API sync in one reliable platform.">
  <meta property="og:type" content="website">
  <meta property="og:url" content="https://northstarstudio.example/">
  <meta property="og:image" content="https://northstarstudio.example/assets/og-cover.png">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="Custom SEO Tool | Northstar">
  <meta name="twitter:description" content="Run deep on-page and technical SEO audits with live API integrations.">
  <link rel="stylesheet" href="/assets/app.css">
  <script defer src="/assets/app.js"></script>
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "SoftwareApplication",
    "name": "Northstar Custom SEO Tool",
    "applicationCategory": "BusinessApplication",
    "operatingSystem": "Web",
    "url": "https://northstarstudio.example/"
  }
  </script>
</head>
<body>
  <header>
    <nav aria-label="Primary">
      <a href="/">Home</a>
      <a href="/features">Features</a>
      <a href="/seo-guide">SEO Guide</a>
      <a href="/integrations">Integrations</a>
    </nav>
  </header>
  <main>
    <h1>Custom SEO Tool Built for Reliable Growth</h1>
    <p>A modern custom SEO tool gives full-stack teams, marketing agencies, and WordPress site owners clear visibility into search performance. Instead of juggling disconnected spreadsheets, you can audit every landing page, inspect structured data, monitor target keywords, and resolve technical blockers before rankings drop.</p>
    <img src="/assets/dashboard.png" alt="Custom SEO tool dashboard showing technical audit score" width="1200" height="720" loading="lazy">

    <h2>Technical SEO Audits That Surface Real Fixes</h2>
    <p>Every crawl checks meta tags, canonical consistency, heading hierarchy, robots directives, HTTPS security headers, and page weight. Developers receive exact HTML and JSON-LD snippets so remediation takes minutes instead of guesswork.</p>
    <p>Internal links distribute authority across key product pages. Read our <a href="/seo-guide">technical SEO guide</a> or connect directly through our <a href="/integrations">WordPress and PHP API integration</a>.</p>

    <h3>Structured Data and Social Readiness</h3>
    <p>Search engines rely on valid JSON-LD markup to understand software products, articles, FAQs, and local businesses. Our validator confirms required schema context and checks Open Graph and Twitter Card completeness for crisp link previews across social channels.</p>

    <h2>Keyword Tracking and Reporting</h2>
    <p>Track commercial, informational, and transactional keywords side by side with target URLs, rank movement, search volume, and difficulty scores. Export audit reports to HTML, CSV, or JSON for stakeholders and client handoffs.</p>
    <img src="/assets/keywords.png" alt="Keyword rank tracking table with volume and difficulty" width="1080" height="620" loading="lazy">

    <h3>API-First WordPress and PHP Workflows</h3>
    <p>Because the custom SEO tool exposes a versioned REST API, WordPress editors can score drafts inside the post editor while PHP web applications push automated health checks on every release. Check the <a href="https://developers.google.com/search/docs" rel="noopener">Google Search Central docs</a> for current crawling standards and follow <a href="https://schema.org/" rel="noopener">Schema.org vocabulary</a> for rich results.</p>

    <h2>Frequently Asked Questions</h2>
    <p> teams use this platform to standardize SEO QA across dozens of client domains. Regular audits prevent broken canonicals, missing meta descriptions, duplicate headings, and unoptimized media assets from hurting organic traffic.</p>
  </main>
</body>
</html>""",
    },
    "moderate": {
        "label": "Blog Guide (Moderate Issues)",
        "url": "https://northstarstudio.example/seo-guide",
        "keyword": "custom seo tool",
        "html": """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>SEO Guide</title>
  <meta name="description" content="Learn how to audit your site.">
  <meta property="og:title" content="SEO Guide">
  <script src="/assets/legacy.js"></script>
</head>
<body>
  <h1>Complete Technical SEO Checklist</h1>
  <p>Running periodic audits helps engineering and marketing teams catch crawl issues early. A custom seo tool simplifies checks for titles, descriptions, links, and structured data across WordPress and custom PHP sites.</p>
  <h3>Skipping Directly to H3</h3>
  <p>Always verify canonical URLs, XML sitemaps, and robots rules so search engines index your primary landing pages cleanly.</p>
  <img src="/assets/checklist.png" alt="SEO checklist diagram">
  <img src="/assets/banner.png">
  <p>See our <a href="/">homepage</a> or <a href="">empty link example</a> for details. Learn more at <a href="https://developers.google.com/search">Google Search</a>.</p>
</body>
</html>""",
    },
    "needs_work": {
        "label": "Unoptimized Page (Critical Issues)",
        "url": "http://harborcoffee.example/shop",
        "keyword": "specialty coffee beans",
        "html": """<html>
<head>
  <script src="/vendor/jquery.js"></script>
  <script src="/vendor/slider.js"></script>
  <meta name="robots" content="noindex, nofollow">
</head>
<body>
  <h1>Shop</h1>
  <h1>Featured Roasts</h1>
  <p>Buy great coffee here! Fresh bags roasted weekly.</p>
  <img src="/img/bag1.jpg">
  <img src="/img/bag2.jpg">
  <a href="/cart">Cart</a>
  <a href="#"></a>
</body>
</html>""",
    },
}

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "your", "are", "you",
    "have", "will", "into", "about", "more", "than", "also", "when", "they",
    "their", "what", "which", "been", "were", "can", "all", "our", "not", "but",
    "its", "use", "using", "across", "every", "into", "over", "each", "how",
}


# ---------------------------------------------------------------------------
# SSRF-safe URL validation & fetching
# ---------------------------------------------------------------------------

class UnsafeUrlError(ValueError):
    """Raised when a URL fails scheme or SSRF safety validation."""


def validate_public_url(raw_url: str, allow_private: bool = ALLOW_PRIVATE_URLS) -> str:
    """Validate URL syntax, scheme, and resolved IP addresses against SSRF."""
    url = raw_url.strip()
    if not url:
        raise UnsafeUrlError("URL cannot be empty.")
    if not re.match(r"^https?://", url, re.IGNORECASE):
        url = f"https://{url}"

    parsed = urlparse(url)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise UnsafeUrlError("Only http:// and https:// URLs are allowed.")
    if not parsed.hostname:
        raise UnsafeUrlError("URL must include a valid hostname.")

    hostname = parsed.hostname.lower()
    if not allow_private:
        if hostname in {"localhost", "localhost.localdomain"} or hostname.endswith(".local"):
            raise UnsafeUrlError("Local/private hostnames are blocked for security.")
        try:
            literal_ip = ipaddress.ip_address(hostname)
            _assert_public_ip(literal_ip)
        except ValueError:
            # Hostname is a domain name; resolve DNS and check every IP
            try:
                infos = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
                for info in infos:
                    ip_str = info[4][0]
                    _assert_public_ip(ipaddress.ip_address(ip_str))
            except socket.gaierror as exc:
                raise UnsafeUrlError(f"Could not resolve hostname '{hostname}': {exc}") from exc

    return url


def _assert_public_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        raise UnsafeUrlError(f"Blocked non-public IP address: {ip_obj}")


def fetch_url_data(url: str) -> dict[str, Any]:
    """Safely fetch a live page along with timing, headers, robots.txt, and sitemap hints."""
    safe_url = validate_public_url(url)
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    start = time.perf_counter()
    resp = requests.get(
        safe_url,
        headers=headers,
        timeout=FETCH_TIMEOUT_SECONDS,
        stream=True,
        allow_redirects=True,
    )
    elapsed_ms = round((time.perf_counter() - start) * 1000, 1)

    # Validate final URL after redirects too
    if resp.url and resp.url != safe_url:
        validate_public_url(resp.url)

    content_chunks: list[bytes] = []
    total = 0
    for chunk in resp.iter_content(chunk_size=16384):
        if chunk:
            total += len(chunk)
            if total > FETCH_MAX_BYTES:
                break
            content_chunks.append(chunk)
    raw_bytes = b"".join(content_chunks)
    encoding = resp.encoding or resp.apparent_encoding or "utf-8"
    html = raw_bytes.decode(encoding, errors="replace")

    resp_headers = {k.lower(): v for k, v in resp.headers.items()}
    parsed = urlparse(resp.url or safe_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"

    robots_info = _probe_robots_and_sitemap(origin, headers)

    return {
        "url": resp.url or safe_url,
        "status_code": resp.status_code,
        "response_time_ms": elapsed_ms,
        "html": html,
        "headers": resp_headers,
        "byte_size": len(raw_bytes),
        "robots": robots_info,
    }


def _probe_robots_and_sitemap(origin: str, headers: dict[str, str]) -> dict[str, Any]:
    info: dict[str, Any] = {
        "robots_found": False,
        "robots_url": f"{origin}/robots.txt",
        "sitemap_found": False,
        "sitemap_url": f"{origin}/sitemap.xml",
        "sitemaps_declared": [],
    }
    try:
        r = requests.get(info["robots_url"], headers=headers, timeout=5)
        if r.status_code == 200 and "text" in r.headers.get("Content-Type", "").lower():
            info["robots_found"] = True
            for line in r.text.splitlines():
                if line.lower().startswith("sitemap:"):
                    sm = line.split(":", 1)[1].strip()
                    if sm:
                        info["sitemaps_declared"].append(sm)
    except requests.RequestException:
        pass

    candidate_sitemap = info["sitemaps_declared"][0] if info["sitemaps_declared"] else info["sitemap_url"]
    try:
        s = requests.head(candidate_sitemap, headers=headers, timeout=5, allow_redirects=True)
        if s.status_code == 200:
            info["sitemap_found"] = True
            info["sitemap_url"] = candidate_sitemap
    except requests.RequestException:
        pass
    return info


# ---------------------------------------------------------------------------
# Helpers: text / readability / scoring
# ---------------------------------------------------------------------------

def _count_syllables(word: str) -> int:
    word = re.sub(r"[^a-z]", "", word.lower())
    if not word:
        return 0
    if len(word) <= 3:
        return 1
    word = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", word)
    word = re.sub(r"^y", "", word)
    vowels = re.findall(r"[aeiouy]{1,2}", word)
    return max(1, len(vowels))


def _compute_readability(text: str) -> dict[str, Any]:
    words = re.findall(r"[A-Za-z0-9'-]+", text)
    word_count = len(words)
    sentences = [s.strip() for s in re.split(r"[.!?]+", text) if len(s.strip().split()) >= 2]
    sentence_count = max(1, len(sentences))
    syllables = sum(_count_syllables(w) for w in words)

    avg_sentence_len = round(word_count / sentence_count, 1) if word_count else 0.0
    if word_count >= 20:
        flesch = 206.835 - 1.015 * (word_count / sentence_count) - 84.6 * (syllables / word_count)
        flesch = max(0.0, min(100.0, round(flesch, 1)))
    else:
        flesch = 0.0

    if flesch >= 70:
        grade_label = "Easy to read"
    elif flesch >= 50:
        grade_label = "Standard web copy"
    elif flesch > 0:
        grade_label = "Complex / dense"
    else:
        grade_label = "Insufficient text"

    return {
        "word_count": word_count,
        "sentence_count": len(sentences),
        "avg_sentence_length": avg_sentence_len,
        "reading_time_min": max(1, math.ceil(word_count / 225)) if word_count else 0,
        "flesch_score": flesch,
        "readability_label": grade_label,
    }


def _extract_top_terms(text: str, limit: int = 8) -> list[dict[str, Any]]:
    tokens = [
        t.lower()
        for t in re.findall(r"[A-Za-z]{3,}", text)
        if t.lower() not in STOPWORDS
    ]
    total = max(1, len(tokens))
    return [
        {"term": word, "count": count, "density_pct": round((count / total) * 100, 2)}
        for word, count in Counter(tokens).most_common(limit)
    ]


def _score_bucket(issues: list[dict[str, Any]], category: str) -> int:
    score = 100
    for issue in issues:
        if issue["category"] != category:
            continue
        if issue["severity"] == "critical":
            score -= 22
        elif issue["severity"] == "warning":
            score -= 10
        elif issue["severity"] == "info":
            score -= 3
    return max(0, min(100, score))


# ---------------------------------------------------------------------------
# Main analyzer entry point
# ---------------------------------------------------------------------------

def analyze_html(
    html: str,
    url: str = "https://example.com/",
    target_keyword: str = "",
    source_type: str = "html",
    http_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Perform a comprehensive on-page, technical, content, schema, and performance SEO audit."""
    http_meta = http_meta or {}
    parsed_url = urlparse(url)
    base_host = (parsed_url.netloc or "").lower()
    is_https = parsed_url.scheme.lower() == "https"

    soup = BeautifulSoup(html or "", "lxml")
    raw_bytes = len((html or "").encode("utf-8"))
    dom_node_count = len(soup.find_all(True))

    # Extract visible text without scripts/styles/comments
    text_soup = BeautifulSoup(html or "", "lxml")
    for tag in text_soup(["script", "style", "noscript", "svg", "template"]):
        tag.decompose()
    for comment in text_soup.find_all(string=lambda s: isinstance(s, Comment)):
        comment.extract()
    visible_text = re.sub(r"\s+", " ", text_soup.get_text(" ", strip=True)).strip()
    visible_lower = visible_text.lower()

    issues: list[dict[str, Any]] = []

    def add_issue(
        severity: str,
        category: str,
        code: str,
        title: str,
        message: str,
        recommendation: str = "",
        snippet: str = "",
    ) -> None:
        issues.append(
            {
                "severity": severity,
                "category": category,
                "code": code,
                "title": title,
                "message": message,
                "recommendation": recommendation,
                "snippet": snippet,
            }
        )

    # ---------------- Meta & Head Signals ----------------
    title_tag = soup.find("title")
    title_text = title_tag.get_text(" ", strip=True) if title_tag else ""
    title_len = len(title_text)

    meta_desc_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    meta_desc = (meta_desc_tag.get("content") or "").strip() if meta_desc_tag else ""
    meta_desc_len = len(meta_desc)

    meta_robots_tag = soup.find("meta", attrs={"name": re.compile(r"^robots$", re.I)})
    meta_robots = (meta_robots_tag.get("content") or "").strip().lower() if meta_robots_tag else ""

    canonical_tag = soup.find("link", attrs={"rel": lambda v: v and "canonical" in [x.lower() for x in (v if isinstance(v, list) else [v])]})
    canonical_url = (canonical_tag.get("href") or "").strip() if canonical_tag else ""

    viewport_tag = soup.find("meta", attrs={"name": re.compile(r"^viewport$", re.I)})
    charset_tag = soup.find("meta", attrs={"charset": True}) or soup.find(
        "meta", attrs={"http-equiv": re.compile(r"^content-type$", re.I)}
    )
    html_tag = soup.find("html")
    lang_attr = (html_tag.get("lang") or "").strip() if html_tag else ""

    kw = target_keyword.strip().lower()

    # Title checks
    if not title_text:
        add_issue(
            "critical", "on_page", "MISSING_TITLE",
            "Missing <title> tag",
            "This page has no HTML title tag, hurting click-through rate and rankings.",
            "Add a unique, keyword-focused title between 30 and 60 characters.",
            "<title>Primary Keyword – Value Proposition | Brand</title>",
        )
    elif title_len < 30:
        add_issue(
            "warning", "on_page", "SHORT_TITLE",
            "Title tag is too short",
            f"Title length is {title_len} characters (recommended 30–60).",
            "Expand the title with descriptive modifiers or your brand name.",
            f"<title>{title_text} – Complete Guide | Brand</title>",
        )
    elif title_len > 60:
        add_issue(
            "warning", "on_page", "LONG_TITLE",
            "Title tag may truncate in SERPs",
            f"Title length is {title_len} characters (recommended 30–60).",
            "Trim redundant words so key terms stay visible in Google results.",
        )
    else:
        add_issue(
            "passed", "on_page", "TITLE_OK",
            "Title tag length is optimal",
            f"Title is {title_len} characters, right inside the 30–60 target range.",
        )

    # Meta description checks
    if not meta_desc:
        add_issue(
            "critical", "on_page", "MISSING_META_DESC",
            "Missing meta description",
            "Search engines will auto-generate a snippet instead of your preferred pitch.",
            "Add a compelling 120–160 character meta description with a clear call to action.",
            '<meta name="description" content="Summarize the page benefit clearly in 120–160 characters.">',
        )
    elif meta_desc_len < 120:
        add_issue(
            "warning", "on_page", "SHORT_META_DESC",
            "Meta description is short",
            f"Description is {meta_desc_len} characters (recommended 120–160).",
            "Add concrete value points and your target keyword to improve CTR.",
        )
    elif meta_desc_len > 160:
        add_issue(
            "warning", "on_page", "LONG_META_DESC",
            "Meta description may truncate",
            f"Description is {meta_desc_len} characters (recommended 120–160).",
            "Shorten to under 160 characters while preserving the key message.",
        )
    else:
        add_issue(
            "passed", "on_page", "META_DESC_OK",
            "Meta description length is optimal",
            f"Meta description is {meta_desc_len} characters (120–160 ideal).",
        )

    # Headings analysis
    headings: list[dict[str, Any]] = []
    heading_counts: dict[str, int] = {f"h{i}": 0 for i in range(1, 7)}
    skipped_hierarchy = False
    prev_level = 0
    for h_tag in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
        lvl = int(h_tag.name[1])
        txt = h_tag.get_text(" ", strip=True)
        headings.append({"level": lvl, "tag": h_tag.name.upper(), "text": txt[:140]})
        heading_counts[h_tag.name] += 1
        if prev_level and lvl > prev_level + 1:
            skipped_hierarchy = True
        prev_level = lvl

    h1_texts = [h["text"] for h in headings if h["level"] == 1]
    if len(h1_texts) == 0:
        add_issue(
            "critical", "on_page", "MISSING_H1",
            "Missing H1 heading",
            "Every indexable page should have a single descriptive H1 heading.",
            "Add an H1 at the top of the main content matching the page intent.",
            "<h1>Main Page Topic Including Focus Keyword</h1>",
        )
    elif len(h1_texts) > 1:
        add_issue(
            "warning", "on_page", "MULTIPLE_H1",
            f"Multiple H1 headings detected ({len(h1_texts)})",
            "Best practice is one primary H1 heading with H2/H3 for subsections.",
            "Demote secondary H1 tags to H2 tags to clarify document structure.",
        )
    else:
        add_issue(
            "passed", "on_page", "H1_OK",
            "Single H1 heading found",
            f'Primary H1: "{h1_texts[0]}"',
        )

    if skipped_hierarchy:
        add_issue(
            "warning", "on_page", "HEADING_SKIP",
            "Skipped heading hierarchy level",
            "Headings jump levels (e.g., H1 directly to H3), reducing accessibility and semantic clarity.",
            "Nest headings sequentially (H1 → H2 → H3).",
        )

    # Keyword placement & density
    readability = _compute_readability(visible_text)
    word_count = readability["word_count"]
    kw_report: dict[str, Any] = {"keyword": target_keyword.strip()}
    if kw:
        kw_count = len(re.findall(re.escape(kw), visible_lower))
        kw_words = max(1, len(kw.split()))
        density = round((kw_count * kw_words / max(1, word_count)) * 100, 2) if word_count else 0.0
        first_100 = " ".join(visible_lower.split()[:100])
        kw_report.update(
            {
                "count": kw_count,
                "density_pct": density,
                "in_title": kw in title_text.lower(),
                "in_meta_description": kw in meta_desc.lower(),
                "in_h1": any(kw in t.lower() for t in h1_texts),
                "in_first_100_words": kw in first_100,
                "in_url": kw.replace(" ", "-") in url.lower() or kw.replace(" ", "") in url.lower(),
            }
        )
        if not kw_report["in_title"]:
            add_issue(
                "warning", "on_page", "KW_NOT_IN_TITLE",
                "Target keyword missing from title",
                f'"{target_keyword}" does not appear in the <title> tag.',
                "Place the target keyword near the beginning of the title tag.",
            )
        if not kw_report["in_h1"]:
            add_issue(
                "warning", "on_page", "KW_NOT_IN_H1",
                "Target keyword missing from H1",
                f'"{target_keyword}" does not appear in the main H1 heading.',
                "Include the keyword naturally inside the H1 heading.",
            )
        if density > 3.5:
            add_issue(
                "warning", "content", "KW_STUFFING",
                "High keyword density detected",
                f'Keyword density is {density}%, which may look over-optimized.',
                "Use natural synonyms and related entities to keep density around 0.5–2.5%.",
            )
        elif kw_count == 0:
            add_issue(
                "critical", "content", "KW_MISSING_BODY",
                "Target keyword missing in page body",
                f'"{target_keyword}" was not found in the visible page content.',
                "Weave the target keyword naturally into the opening paragraph and subheadings.",
            )
        else:
            add_issue(
                "passed", "content", "KW_PLACEMENT_OK",
                "Target keyword present in content",
                f'Found {kw_count} occurrence(s) ({density}% density).',
            )

    # Content depth & readability
    if word_count < 150:
        add_issue(
            "critical", "content", "THIN_CONTENT",
            "Very thin content",
            f"Only {word_count} words detected. Pages with under 300 words rarely rank competitively.",
            "Expand helpful, original coverage with clear subheadings and FAQs (target 500+ words).",
        )
    elif word_count < 300:
        add_issue(
            "warning", "content", "LOW_WORD_COUNT",
            "Content length could be stronger",
            f"{word_count} words detected (recommended 300+ for informational and landing pages).",
            "Add examples, specifications, or supporting sections to satisfy search intent.",
        )
    else:
        add_issue(
            "passed", "content", "CONTENT_LENGTH_OK",
            "Healthy content depth",
            f"Detected {word_count} readable words (~{readability['reading_time_min']} min read).",
        )

    if readability["flesch_score"] and readability["flesch_score"] < 40:
        add_issue(
            "info", "content", "READABILITY_DENSE",
            "Copy may be difficult to scan",
            f"Flesch reading ease is {readability['flesch_score']} ({readability['readability_label']}).",
            "Shorten long sentences and break dense paragraphs into bullet points.",
        )

    # Images analysis
    images: list[dict[str, Any]] = []
    missing_alt = 0
    missing_dims = 0
    lazy_count = 0
    for img in soup.find_all("img"):
        src = (img.get("src") or "").strip()
        alt = img.get("alt")
        has_alt = bool(alt and alt.strip())
        has_dims = bool(img.get("width") and img.get("height"))
        is_lazy = (img.get("loading") or "").lower() == "lazy"
        if not has_alt:
            missing_alt += 1
        if not has_dims:
            missing_dims += 1
        if is_lazy:
            lazy_count += 1
        images.append(
            {
                "src": src[:160],
                "alt": (alt or "").strip()[:120],
                "has_alt": has_alt,
                "has_dimensions": has_dims,
                "loading": (img.get("loading") or "").lower() or "eager",
            }
        )

    if missing_alt > 0:
        add_issue(
            "warning", "on_page", "IMG_MISSING_ALT",
            f"{missing_alt} image(s) missing alt text",
            "Alt text improves accessibility and helps search engines index image content.",
            "Add concise, descriptive alt attributes to meaningful images.",
            '<img src="/path/image.webp" alt="Descriptive text about the image" width="800" height="500" loading="lazy">',
        )
    elif images:
        add_issue(
            "passed", "on_page", "IMG_ALT_OK",
            "All images include alt text",
            f"Checked {len(images)} image(s); 100% have descriptive alt attributes.",
        )

    if missing_dims > 0:
        add_issue(
            "info", "performance", "IMG_MISSING_DIMS",
            f"{missing_dims} image(s) missing width/height attributes",
            "Missing explicit dimensions can contribute to Cumulative Layout Shift (CLS).",
            "Add intrinsic width and height attributes to prevent layout jumps.",
        )

    # Links analysis
    internal_links: list[dict[str, Any]] = []
    external_links: list[dict[str, Any]] = []
    empty_links = 0
    nofollow_count = 0
    for a in soup.find_all("a"):
        href = (a.get("href") or "").strip()
        anchor = a.get_text(" ", strip=True)[:80]
        rel = " ".join(a.get("rel") or []).lower()
        if "nofollow" in rel:
            nofollow_count += 1
        if not href or href in {"#", "javascript:void(0)", "javascript:;"}:
            empty_links += 1
            continue
        if href.startswith(("mailto:", "tel:")):
            continue
        abs_href = urljoin(url, href)
        link_host = (urlparse(abs_href).netloc or "").lower()
        item = {"href": abs_href[:180], "anchor": anchor or "(no text)", "nofollow": "nofollow" in rel}
        if not link_host or link_host == base_host:
            internal_links.append(item)
        else:
            external_links.append(item)

    if empty_links > 0:
        add_issue(
            "warning", "technical", "EMPTY_LINKS",
            f"{empty_links} empty or placeholder link(s) found",
            "Links with empty href or '#' waste crawl budget and confuse screen readers.",
            "Replace placeholder anchors with real URLs or semantic <button> elements.",
        )
    if len(internal_links) == 0:
        add_issue(
            "warning", "content", "NO_INTERNAL_LINKS",
            "No internal links detected",
            "Internal links help crawlers discover content and distribute topical authority.",
            "Link to 2–5 relevant internal pages using descriptive anchor text.",
        )
    else:
        add_issue(
            "passed", "technical", "LINKS_OK",
            "Link profile detected",
            f"{len(internal_links)} internal and {len(external_links)} external link(s) analyzed.",
        )

    # ---------------- Technical SEO Checks ----------------
    if not is_https:
        add_issue(
            "critical", "technical", "NO_HTTPS",
            "Page URL is not using HTTPS",
            "HTTPS is a confirmed Google ranking signal and protects user privacy.",
            "Redirect all HTTP traffic to HTTPS with a 301 redirect and enable HSTS.",
        )
    else:
        add_issue(
            "passed", "technical", "HTTPS_OK",
            "HTTPS enabled",
            "The audited URL uses an encrypted HTTPS connection.",
        )

    if not canonical_url:
        add_issue(
            "warning", "technical", "MISSING_CANONICAL",
            "Missing canonical tag",
            "Canonical URLs prevent duplicate-content dilution across tracking parameters.",
            "Add a self-referencing canonical <link> in the <head>.",
            f'<link rel="canonical" href="{url}">',
        )
    else:
        add_issue(
            "passed", "technical", "CANONICAL_OK",
            "Canonical tag present",
            f"Canonical URL: {canonical_url}",
        )

    if "noindex" in meta_robots:
        add_issue(
            "critical", "technical", "META_NOINDEX",
            "Page is blocked from indexing (noindex)",
            f'Meta robots directive is "{meta_robots}", preventing search engines from listing this page.',
            "Remove 'noindex' if this page should appear in organic search results.",
            '<meta name="robots" content="index, follow">',
        )

    if not viewport_tag:
        add_issue(
            "critical", "technical", "MISSING_VIEWPORT",
            "Missing mobile viewport meta tag",
            "Without a viewport tag, mobile devices render pages zoomed out, hurting mobile SEO.",
            "Include the responsive viewport tag inside <head>.",
            '<meta name="viewport" content="width=device-width, initial-scale=1.0">',
        )
    else:
        add_issue(
            "passed", "technical", "VIEWPORT_OK",
            "Mobile viewport configured",
            "Viewport meta tag is present for responsive rendering.",
        )

    if not charset_tag:
        add_issue(
            "warning", "technical", "MISSING_CHARSET",
            "Missing charset declaration",
            "Specify UTF-8 encoding early in <head> to prevent character rendering glitches.",
            "Add <meta charset=\"UTF-8\"> as the first element inside <head>.",
            '<meta charset="UTF-8">',
        )

    if not lang_attr:
        add_issue(
            "warning", "technical", "MISSING_LANG",
            "Missing HTML lang attribute",
            "Declaring language helps search engines and assistive technologies parse content.",
            "Set lang on the root <html> element (e.g., lang=\"en\").",
            '<html lang="en">',
        )

    # Live HTTP header checks if available
    resp_headers = http_meta.get("headers") or {}
    response_time_ms = http_meta.get("response_time_ms")
    status_code = http_meta.get("status_code")
    robots_info = http_meta.get("robots")

    if status_code is not None and status_code >= 400:
        add_issue(
            "critical", "technical", "HTTP_ERROR_STATUS",
            f"HTTP error status {status_code}",
            f"Server returned status {status_code}; pages should return 200 OK to be indexed.",
            "Resolve server errors or configure proper 301 redirects for moved content.",
        )

    if robots_info:
        if not robots_info.get("robots_found"):
            add_issue(
                "info", "technical", "ROBOTS_TXT_MISSING",
                "robots.txt not detected",
                "Could not locate /robots.txt at the domain root.",
                "Publish a robots.txt file referencing your XML sitemap.",
            )
        if not robots_info.get("sitemap_found"):
            add_issue(
                "warning", "technical", "SITEMAP_MISSING",
                "XML sitemap not detected",
                "No accessible XML sitemap was found at the root or inside robots.txt.",
                "Generate an XML sitemap and submit it to Google Search Console.",
            )

    if resp_headers:
        if is_https and "strict-transport-security" not in resp_headers:
            add_issue(
                "info", "technical", "MISSING_HSTS",
                "Missing HSTS security header",
                "Adding Strict-Transport-Security enforces HTTPS on repeat visits.",
            )
        if "x-content-type-options" not in resp_headers:
            add_issue(
                "info", "technical", "MISSING_XCTO",
                "Missing X-Content-Type-Options header",
                "Set X-Content-Type-Options: nosniff to reduce MIME-sniffing risk.",
            )
        if "cache-control" not in resp_headers:
            add_issue(
                "info", "performance", "MISSING_CACHE_CONTROL",
                "Missing Cache-Control header",
                "Explicit caching headers speed up repeat page loads.",
            )

    # ---------------- Social & Schema Markup ----------------
    og_tags: dict[str, str] = {}
    for m in soup.find_all("meta", attrs={"property": re.compile(r"^og:", re.I)}):
        og_tags[m["property"].lower()] = (m.get("content") or "").strip()

    twitter_tags: dict[str, str] = {}
    for m in soup.find_all("meta", attrs={"name": re.compile(r"^twitter:", re.I)}):
        twitter_tags[m["name"].lower()] = (m.get("content") or "").strip()

    required_og = ["og:title", "og:description", "og:image"]
    missing_og = [k for k in required_og if not og_tags.get(k)]
    if missing_og:
        add_issue(
            "warning", "social_schema", "MISSING_OG_TAGS",
            f"Incomplete Open Graph tags ({', '.join(missing_og)})",
            "Missing Open Graph metadata weakens link previews on LinkedIn, Facebook, and Slack.",
            "Include og:title, og:description, og:url, and og:image in <head>.",
            '<meta property="og:title" content="Page Title">\n<meta property="og:description" content="Concise summary.">\n<meta property="og:image" content="https://example.com/og-image.png">',
        )
    else:
        add_issue(
            "passed", "social_schema", "OG_OK",
            "Open Graph tags complete",
            "og:title, og:description, and og:image are all configured.",
        )

    if not twitter_tags.get("twitter:card"):
        add_issue(
            "info", "social_schema", "MISSING_TWITTER_CARD",
            "Missing Twitter/X Card tag",
            "Adding twitter:card enables rich preview cards when shared on X.",
            'Add <meta name="twitter:card" content="summary_large_image">.',
            '<meta name="twitter:card" content="summary_large_image">',
        )

    # JSON-LD structured data parsing
    schemas: list[dict[str, Any]] = []
    schema_types: list[str] = []
    schema_errors = 0
    for script in soup.find_all("script", attrs={"type": re.compile(r"application/ld\+json", re.I)}):
        raw_json = (script.string or script.get_text() or "").strip()
        if not raw_json:
            continue
        try:
            data = json.loads(raw_json)
            entries = data if isinstance(data, list) else [data]
            for entry in entries:
                if isinstance(entry, dict):
                    s_type = entry.get("@type", "Unknown")
                    schema_types.append(str(s_type))
                    schemas.append(entry)
        except json.JSONDecodeError:
            schema_errors += 1

    if schema_errors > 0:
        add_issue(
            "critical", "social_schema", "INVALID_JSON_LD",
            f"{schema_errors} invalid JSON-LD block(s)",
            "Malformed JSON-LD prevents rich results from parsing properly.",
            "Validate JSON syntax and remove trailing commas inside <script type=\"application/ld+json\">.",
        )
    elif not schemas:
        add_issue(
            "warning", "social_schema", "MISSING_SCHEMA",
            "No JSON-LD structured data found",
            "Structured data unlocks rich snippets (FAQs, products, articles, ratings).",
            "Add a valid Schema.org JSON-LD script describing the page entity.",
            '<script type="application/ld+json">\n{\n  "@context": "https://schema.org",\n  "@type": "WebPage",\n  "name": "Page Title",\n  "url": "' + url + '"\n}\n</script>',
        )
    else:
        add_issue(
            "passed", "social_schema", "SCHEMA_OK",
            f"Valid JSON-LD schema found ({', '.join(schema_types[:4])})",
            f"Parsed {len(schemas)} structured data block(s) without syntax errors.",
        )

    # ---------------- Performance Signals ----------------
    render_blocking_scripts = [
        s for s in soup.find_all("script", src=True)
        if not s.has_attr("defer") and not s.has_attr("async")
        and (s.get("type") or "").lower() not in {"module", "application/ld+json"}
    ]
    stylesheets = soup.find_all("link", rel=lambda v: v and "stylesheet" in [x.lower() for x in (v if isinstance(v, list) else [v])])
    inline_styles_count = len(soup.find_all("style"))
    html_kb = round(raw_bytes / 1024, 1)

    if render_blocking_scripts:
        add_issue(
            "warning", "performance", "RENDER_BLOCKING_JS",
            f"{len(render_blocking_scripts)} render-blocking script(s)",
            "Synchronous <script src> tags delay First Contentful Paint.",
            "Add 'defer' or 'async' attributes to non-critical scripts.",
            '<script defer src="/assets/app.js"></script>',
        )
    else:
        add_issue(
            "passed", "performance", "SCRIPTS_OK",
            "No render-blocking scripts detected",
            "External scripts use defer/async or module loading.",
        )

    if html_kb > 150:
        add_issue(
            "warning", "performance", "LARGE_HTML_PAYLOAD",
            f"Large HTML document ({html_kb} KB)",
            "Heavy HTML slows parsing and Time to First Byte on mobile networks.",
            "Move inline scripts/CSS to cached external bundles and trim unused DOM markup.",
        )
    else:
        add_issue(
            "passed", "performance", "HTML_SIZE_OK",
            f"Compact HTML payload ({html_kb} KB)",
            "HTML document size is well within recommended mobile thresholds.",
        )

    if dom_node_count > 1500:
        add_issue(
            "warning", "performance", "EXCESSIVE_DOM",
            f"High DOM node count ({dom_node_count})",
            "Large DOM trees increase memory usage and layout recalculation time.",
            "Flatten nested wrapper elements and paginate long lists.",
        )

    if response_time_ms is not None:
        if response_time_ms > 1500:
            add_issue(
                "warning", "performance", "SLOW_TTFB",
                f"Slow server response ({response_time_ms} ms)",
                "Server response took over 1.5s, risking lower Core Web Vitals.",
                "Enable page caching, CDN edge delivery, or optimize database queries.",
            )
        else:
            add_issue(
                "passed", "performance", "RESPONSE_TIME_OK",
                f"Fast server response ({response_time_ms} ms)",
                "Response time is healthy for crawling and user experience.",
            )

    # ---------------- Aggregate Scores ----------------
    categories = ["on_page", "technical", "content", "social_schema", "performance"]
    cat_scores = {c: _score_bucket(issues, c) for c in categories}
    weights = {
        "on_page": 0.28,
        "technical": 0.26,
        "content": 0.18,
        "social_schema": 0.14,
        "performance": 0.14,
    }
    overall_score = round(sum(cat_scores[c] * weights[c] for c in categories))
    cat_scores["overall"] = max(0, min(100, int(overall_score)))

    issue_counts = {
        "critical": sum(1 for i in issues if i["severity"] == "critical"),
        "warning": sum(1 for i in issues if i["severity"] == "warning"),
        "info": sum(1 for i in issues if i["severity"] == "info"),
        "passed": sum(1 for i in issues if i["severity"] == "passed"),
    }

    # Sort issues: critical -> warning -> info -> passed
    severity_rank = {"critical": 0, "warning": 1, "info": 2, "passed": 3}
    issues.sort(key=lambda x: (severity_rank.get(x["severity"], 9), x["category"]))

    # SERP Preview
    display_domain = parsed_url.netloc or "example.com"
    display_path = parsed_url.path.strip("/")
    breadcrumb = f"{display_domain}" + (f" › {display_path.replace('/', ' › ')}" if display_path else "")

    return {
        "url": url,
        "source_type": source_type,
        "target_keyword": target_keyword.strip(),
        "scores": cat_scores,
        "issue_counts": issue_counts,
        "meta": {
            "title": title_text,
            "title_length": title_len,
            "description": meta_desc,
            "description_length": meta_desc_len,
            "canonical": canonical_url,
            "robots": meta_robots or "index, follow (default)",
            "viewport": bool(viewport_tag),
            "charset": bool(charset_tag),
            "lang": lang_attr,
            "is_https": is_https,
            "og": og_tags,
            "twitter": twitter_tags,
        },
        "serp_preview": {
            "title": (title_text[:60] + "…") if title_len > 60 else (title_text or "Untitled Page"),
            "description": (meta_desc[:158] + "…") if meta_desc_len > 160 else (meta_desc or "No meta description provided — Google may extract a random text snippet from this page."),
            "breadcrumb": breadcrumb,
        },
        "headings": headings,
        "heading_counts": heading_counts,
        "keyword_analysis": kw_report,
        "top_terms": _extract_top_terms(visible_text, limit=8),
        "images": images,
        "links": {
            "internal_count": len(internal_links),
            "external_count": len(external_links),
            "empty_count": empty_links,
            "nofollow_count": nofollow_count,
            "internal_sample": internal_links[:25],
            "external_sample": external_links[:25],
        },
        "schema": {
            "count": len(schemas),
            "types": schema_types,
            "errors": schema_errors,
            "blocks": schemas[:10],
        },
        "metrics": {
            "html_size_kb": html_kb,
            "dom_nodes": dom_node_count,
            "word_count": word_count,
            "reading_time_min": readability["reading_time_min"],
            "avg_sentence_length": readability["avg_sentence_length"],
            "flesch_score": readability["flesch_score"],
            "readability_label": readability["readability_label"],
            "render_blocking_scripts": len(render_blocking_scripts),
            "stylesheets": len(stylesheets),
            "inline_styles": inline_styles_count,
            "images_total": len(images),
            "images_missing_alt": missing_alt,
            "images_lazy": lazy_count,
            "http_status": status_code,
            "response_time_ms": response_time_ms,
            "robots_found": robots_info.get("robots_found") if robots_info else None,
            "sitemap_found": robots_info.get("sitemap_found") if robots_info else None,
        },
        "issues": issues,
    }


def generate_meta_and_schema(
    title: str,
    description: str,
    url: str,
    image_url: str = "",
    site_name: str = "",
    schema_type: str = "WebPage",
    author: str = "",
    canonical: str = "",
    robots: str = "index, follow",
) -> dict[str, str]:
    """Generate copy-ready SEO meta tags, Open Graph, Twitter Card, and JSON-LD."""
    esc = lambda s: (s or "").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")
    canon = canonical.strip() or url.strip()

    lines = [
        f'<title>{esc(title)}</title>',
        f'<meta name="description" content="{esc(description)}">',
        f'<meta name="robots" content="{esc(robots)}">',
        f'<link rel="canonical" href="{esc(canon)}">',
        "",
        "<!-- Open Graph / Social -->",
        f'<meta property="og:title" content="{esc(title)}">',
        f'<meta property="og:description" content="{esc(description)}">',
        f'<meta property="og:url" content="{esc(url)}">',
        '<meta property="og:type" content="website">',
    ]
    if site_name:
        lines.append(f'<meta property="og:site_name" content="{esc(site_name)}">')
    if image_url:
        lines.append(f'<meta property="og:image" content="{esc(image_url)}">')

    lines += [
        "",
        "<!-- Twitter / X Card -->",
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{esc(title)}">',
        f'<meta name="twitter:description" content="{esc(description)}">',
    ]
    if image_url:
        lines.append(f'<meta name="twitter:image" content="{esc(image_url)}">')

    schema_obj: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": schema_type or "WebPage",
        "name": title,
        "description": description,
        "url": url,
    }
    if site_name:
        schema_obj["publisher"] = {"@type": "Organization", "name": site_name}
    if author and schema_type in {"Article", "BlogPosting"}:
        schema_obj["author"] = {"@type": "Person", "name": author}
    if image_url:
        schema_obj["image"] = image_url

    schema_json = json.dumps(schema_obj, indent=2)
    full_snippet = (
        "\n".join(lines)
        + '\n\n<!-- Structured Data (JSON-LD) -->\n<script type="application/ld+json">\n'
        + schema_json
        + "\n</script>"
    )
    return {
        "meta_html": "\n".join(lines),
        "schema_json": schema_json,
        "full_snippet": full_snippet,
    }


def check_robots_txt(robots_content: str, user_agent: str, path: str) -> dict[str, Any]:
    """Evaluate whether a given user-agent can crawl a path under supplied robots.txt rules."""
    parser = RobotFileParser()
    parser.parse((robots_content or "").splitlines())
    target_path = path if path.startswith("/") else f"/{path}"
    allowed = parser.can_fetch(user_agent or "*", target_path)
    sitemaps = [
        line.split(":", 1)[1].strip()
        for line in (robots_content or "").splitlines()
        if line.strip().lower().startswith("sitemap:")
    ]
    matched_rules = [
        line.strip()
        for line in (robots_content or "").splitlines()
        if line.strip().lower().startswith(("allow:", "disallow:"))
    ]
    return {
        "user_agent": user_agent or "*",
        "path": target_path,
        "allowed": allowed,
        "sitemaps": sitemaps,
        "rule_count": len(matched_rules),
        "summary": (
            f'Allowed: "{user_agent or "*"}" can crawl "{target_path}".'
            if allowed
            else f'Blocked: "{user_agent or "*"}" is disallowed from "{target_path}".'
        ),
    }
