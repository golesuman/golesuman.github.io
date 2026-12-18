#!/usr/bin/env python3
"""Generate the static blog under blog/ from Markdown posts in blog/posts/.

Outputs:
  blog/index.html         post list, newest first
  blog/<slug>/index.html  one page per post
  blog/feed.xml           RSS 2.0 feed of published posts

Usage:
  python3 build.py            build published posts
  python3 build.py --drafts   also build drafts (local preview only)
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from email.utils import format_datetime
from pathlib import Path

import markdown

SITE_URL = "https://sumangole.com.np"
OWNER = "Suman Tamang Gole"
SITE_DESC = "Notes on backend engineering, cloud infrastructure, and running systems in production."
ROOT = Path(__file__).resolve().parent
BLOG_DIR = ROOT / "blog"
POSTS_DIR = BLOG_DIR / "posts"
MANIFEST = BLOG_DIR / ".generated.json"

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RESERVED_SLUGS = {"posts", "index", "feed"}
FRONT_MATTER_KEYS = {"title", "date", "summary", "tags", "draft", "slug"}

THEME_SCRIPT = """<script>try{var t=localStorage.getItem('stg-theme');if(t)document.documentElement.setAttribute('data-theme',t);}catch(e){}</script>"""

THEME_BUTTON = """<button id="theme-toggle" class="tbtn" aria-label="Toggle theme">
  <svg class="i-sun" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4.2"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.1 5.1l1.7 1.7M17.2 17.2l1.7 1.7M5.1 18.9l1.7-1.7M17.2 6.8l1.7-1.7"/></svg>
  <svg class="i-moon" viewBox="0 0 24 24"><path d="M20.7 14.9A8.9 8.9 0 0 1 9.1 3.3a9 9 0 1 0 11.6 11.6Z"/></svg>
</button>"""


@dataclass
class Post:
    slug: str
    title: str
    published: date
    summary: str
    tags: list[str]
    draft: bool
    body_md: str
    source: str
    body_html: str = ""
    reading_min: int = 1

    @property
    def url(self) -> str:
        return f"/blog/{self.slug}/"

    @property
    def iso_date(self) -> str:
        return self.published.isoformat()


def format_date(value: date) -> str:
    return f"{value:%b} {value.day}, {value.year}"


def reading_minutes(text: str) -> int:
    words = len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'’-]*", text))
    return max(1, round(words / 200))


# ---------------------------------------------------------------- parsing


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        quote, inner = value[0], value[1:-1]
        if quote == '"':
            return inner.replace('\\"', '"').replace("\\\\", "\\")
        return inner.replace("''", "'")
    return value


def _parse_value(key: str, raw: str):
    raw = raw.strip()
    if key == "tags":
        if not raw:
            return []
        if not (raw.startswith("[") and raw.endswith("]")):
            raise ValueError("tags must be a list like [linux, aws]")
        parts = [_unquote(part) for part in raw[1:-1].split(",")]
        return [part for part in parts if part]
    if key == "draft":
        low = _unquote(raw).lower()
        if low in ("true", "yes"):
            return True
        if low in ("false", "no", ""):
            return False
        raise ValueError(f"draft must be true or false, got {raw!r}")
    return _unquote(raw)


def parse_post(path: Path) -> Post:
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        raise ValueError("missing front matter: file must start with a '---' line")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise ValueError("front matter is not closed with a '---' line") from None

    meta: dict[str, object] = {}
    for lineno, line in enumerate(lines[1:end], start=2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            raise ValueError(f"line {lineno}: expected 'key: value', got {line.strip()!r}")
        key, raw = line.split(":", 1)
        key = key.strip()
        if key not in FRONT_MATTER_KEYS:
            raise ValueError(f"line {lineno}: unknown front matter key {key!r}")
        if key in meta:
            raise ValueError(f"line {lineno}: duplicate key {key!r}")
        meta[key] = _parse_value(key, raw)

    body = "\n".join(lines[end + 1:]).strip()
    if not body:
        raise ValueError("post body is empty")

    for required in ("title", "date", "summary"):
        if not meta.get(required):
            raise ValueError(f"missing required front matter key {required!r}")

    date_raw = str(meta["date"])
    if not DATE_RE.match(date_raw):
        raise ValueError(f"date must be YYYY-MM-DD, got {date_raw!r}")
    try:
        published = date.fromisoformat(date_raw)
    except ValueError as exc:
        raise ValueError(f"invalid date {date_raw!r}: {exc}") from None

    slug = str(meta.get("slug") or path.stem)
    if not SLUG_RE.match(slug):
        raise ValueError(f"invalid slug {slug!r}: use lowercase letters, digits and hyphens")
    if slug in RESERVED_SLUGS:
        raise ValueError(f"slug {slug!r} is reserved")

    return Post(
        slug=slug,
        title=str(meta["title"]).strip(),
        published=published,
        summary=str(meta["summary"]).strip(),
        tags=list(meta.get("tags") or []),
        draft=bool(meta.get("draft", False)),
        body_md=body + "\n",
        source=path.name,
    )


def load_posts() -> tuple[list[Post], list[str]]:
    errors: list[str] = []
    posts: list[Post] = []
    seen: dict[str, str] = {}
    if not POSTS_DIR.is_dir():
        return posts, errors
    for path in sorted(POSTS_DIR.glob("*.md")):
        if path.name.startswith(("_", ".")):
            continue
        try:
            post = parse_post(path)
        except ValueError as exc:
            errors.append(f"{path.name}: {exc}")
            continue
        except OSError as exc:
            errors.append(f"{path.name}: cannot read file: {exc}")
            continue
        if post.slug in seen:
            errors.append(f"{path.name}: slug {post.slug!r} already used by {seen[post.slug]}")
            continue
        seen[post.slug] = path.name
        posts.append(post)
    return posts, errors


# ---------------------------------------------------------------- rendering


def render_markdown(text: str) -> str:
    md = markdown.Markdown(
        extensions=["extra", "sane_lists", "smarty"],
        output_format="html",
    )
    return md.convert(text)


def tags_html(tags: list[str]) -> str:
    if not tags:
        return ""
    items = "".join(f"<li>{html.escape(tag)}</li>" for tag in tags)
    return f'<ul class="tags" aria-label="Tags">{items}</ul>'


def blog_header() -> str:
    return f"""  <header class="blog-head">
    <a class="blog-brand" href="/">{html.escape(OWNER)}</a>
    <div class="blog-head-right">
      <div class="blog-tools" hidden>
        <label class="sr-only" for="post-search">Search posts</label>
        <input id="post-search" type="search" placeholder="Search" autocomplete="off">
        <span class="post-count" id="post-count" aria-live="polite"></span>
      </div>
      <nav aria-label="Site">
        <a href="/">Home</a>
        <a href="/blog/" aria-current="page">Blog</a>
        <a href="/blog/feed.xml">RSS</a>
      </nav>
    </div>
  </header>"""


def blog_footer() -> str:
    year = date.today().year
    return f"""  <footer class="blog-footer">
    <span>© {year} {html.escape(OWNER)}</span>
    <span><a href="/blog/feed.xml">RSS feed</a></span>
  </footer>"""


def page(
    *,
    title: str,
    description: str,
    canonical: str,
    body: str,
    og_type: str = "website",
    extra_script: str = "",
) -> str:
    esc_title = html.escape(title)
    esc_desc = html.escape(description)
    esc_canonical = html.escape(canonical)
    return f"""<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark light">
<title>{esc_title}</title>
<meta name="description" content="{esc_desc}">
<link rel="canonical" href="{esc_canonical}">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{esc_title}">
<meta property="og:description" content="{esc_desc}">
<meta property="og:url" content="{esc_canonical}">
<link rel="icon" type="image/svg+xml" href="/assets/favicon.svg">
<link rel="alternate" type="application/rss+xml" title="{html.escape(OWNER)} — Blog" href="/blog/feed.xml">
<link rel="stylesheet" href="/assets/css/styles.css">
<link rel="stylesheet" href="/assets/css/blog.css">
{THEME_SCRIPT}
</head>
<body>
{THEME_BUTTON}
<div class="wrap blog-wrap">
{body}
</div>
<script src="/assets/js/script.js"></script>
{extra_script}
</body>
</html>
"""


def render_post_page(post: Post) -> str:
    draft_badge = ' <span class="draft-badge">Draft</span>' if post.draft else ""
    body = f"""{blog_header()}
  <main class="blog-main">
    <article class="post">
      <header class="post-head">
        <p class="post-meta"><time datetime="{post.iso_date}">{format_date(post.published)}</time><span aria-hidden="true">·</span><span>{post.reading_min} min read</span>{draft_badge}</p>
        <h1>{html.escape(post.title)}</h1>
        <p class="post-summary">{html.escape(post.summary)}</p>
        {tags_html(post.tags)}
      </header>
      <div class="post-body">
{post.body_html}      </div>
      <footer class="post-foot">
        <a href="/blog/">← All posts</a>
      </footer>
    </article>
  </main>
{blog_footer()}"""
    return page(
        title=f"{post.title} — {OWNER}",
        description=post.summary,
        canonical=f"{SITE_URL}{post.url}",
        body=body,
        og_type="article",
    )


def render_index(posts: list[Post]) -> str:
    if posts:
        items = []
        for post in posts:
            badge = ' <span class="draft-badge">Draft</span>' if post.draft else ""
            items.append(f"""      <li class="post-item">
        <time class="date" datetime="{post.iso_date}">{format_date(post.published)}</time>
        <div class="post-item-body">
          <h2><a href="{post.url}">{html.escape(post.title)}</a>{badge}</h2>
          <p class="post-summary">{html.escape(post.summary)}</p>
          {tags_html(post.tags)}
        </div>
      </li>""")
        listing = '    <ol class="post-list">\n' + "\n".join(items) + "\n    </ol>"
    else:
        listing = (
            '    <p class="empty">No posts published yet. '
            'The <a href="/blog/feed.xml">RSS feed</a> is ready for the first one.</p>'
        )

    pager = '  <nav class="pagination" aria-label="Blog pages" hidden></nav>' if posts else ""

    body = f"""{blog_header()}
  <main class="blog-main">
    <h1 class="list-title">Blog</h1>
    <p class="list-intro">{html.escape(SITE_DESC)}</p>
{listing}
{pager}
  </main>
{blog_footer()}"""
    return page(
        title=f"Blog — {OWNER}",
        description=SITE_DESC,
        canonical=f"{SITE_URL}/blog/",
        body=body,
        extra_script='<script src="/assets/js/blog-list.js" defer></script>',
    )


def render_feed(posts: list[Post]) -> str:
    published = [post for post in posts if not post.draft]
    items = []
    for post in published:
        link = html.escape(SITE_URL + post.url)
        pub_date = format_datetime(
            datetime.combine(post.published, time.min, tzinfo=timezone.utc), usegmt=True
        )
        categories = "".join(f"\n      <category>{html.escape(tag)}</category>" for tag in post.tags)
        items.append(f"""    <item>
      <title>{html.escape(post.title)}</title>
      <link>{link}</link>
      <guid isPermaLink="true">{link}</guid>
      <pubDate>{pub_date}</pubDate>
      <description>{html.escape(post.summary)}</description>{categories}
    </item>""")

    items_xml = "\n".join(items) + ("\n" if items else "")
    last_build = ""
    if published:
        stamp = max(post.published for post in published)
        built = format_datetime(
            datetime.combine(stamp, time.min, tzinfo=timezone.utc), usegmt=True
        )
        last_build = f"\n    <lastBuildDate>{built}</lastBuildDate>"

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{html.escape(OWNER)} — Blog</title>
    <link>{SITE_URL}/blog/</link>
    <atom:link href="{SITE_URL}/blog/feed.xml" rel="self" type="application/rss+xml"/>
    <description>{html.escape(SITE_DESC)}</description>
    <language>en</language>{last_build}
{items_xml}  </channel>
</rss>
"""


# ---------------------------------------------------------------- build


def build(include_drafts: bool) -> int:
    posts, errors = load_posts()
    if errors:
        print("Build failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    for post in posts:
        post.body_html = render_markdown(post.body_md)
        post.reading_min = reading_minutes(post.body_md)

    built = sorted(
        (post for post in posts if not post.draft or include_drafts),
        key=lambda post: (post.published, post.slug),
        reverse=True,
    )

    BLOG_DIR.mkdir(parents=True, exist_ok=True)
    written: set[str] = set()
    for post in built:
        out_dir = BLOG_DIR / post.slug
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "index.html").write_text(render_post_page(post), encoding="utf-8")
        written.add(post.slug)

    (BLOG_DIR / "index.html").write_text(render_index(built), encoding="utf-8")
    (BLOG_DIR / "feed.xml").write_text(render_feed(posts), encoding="utf-8")

    # Delete pages generated by an earlier build whose posts are gone (or now drafts).
    stale: list[str] = []
    if MANIFEST.is_file():
        try:
            loaded = json.loads(MANIFEST.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                stale = [slug for slug in loaded if isinstance(slug, str)]
        except (OSError, ValueError):
            stale = []
    for slug in stale:
        if SLUG_RE.match(slug) and slug not in written:
            stale_dir = BLOG_DIR / slug
            if stale_dir.is_dir():
                shutil.rmtree(stale_dir)

    MANIFEST.write_text(json.dumps(sorted(written), indent=2) + "\n", encoding="utf-8")

    print(f"Built {len(built)} post(s): blog/index.html, blog/feed.xml, {len(written)} post page(s)")
    if include_drafts and any(post.draft for post in built):
        print(
            "warning: drafts are included in this build — rebuild without --drafts before committing",
            file=sys.stderr,
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the static blog from Markdown posts.")
    parser.add_argument(
        "--drafts",
        action="store_true",
        help="include draft posts (local preview only)",
    )
    args = parser.parse_args(argv)
    return build(include_drafts=args.drafts)


if __name__ == "__main__":
    raise SystemExit(main())
