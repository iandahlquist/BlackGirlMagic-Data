#!/usr/bin/env python3
"""Find the most-liked X posts for a hashtag and their most-liked replies."""

from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
API_ROOT = "https://xquik.com/api/v1/x/tweets"
MONTHS_TO_SCAN = 72
TOP_PER_MONTH = 5
AUTHOR_POST_CAP = 6


def read_key() -> str:
    key = os.environ.get("XQUIK_API_KEY", "").strip()
    if key:
        return key
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                name, value = line.split("=", 1)
                if name.strip() == "XQUIK_API_KEY":
                    return value.strip().strip("\"'")
    return ""


def pick(obj: dict[str, Any], *names: str, default: Any = None) -> Any:
    for name in names:
        if obj.get(name) is not None:
            return obj[name]
    return default


def normalize_tweet(row: dict[str, Any]) -> dict[str, Any]:
    author = row.get("author") or {}
    tweet_id = str(pick(row, "id", "tweet_id", "rest_id", default=""))
    likes = pick(row, "likeCount", "likes", "favorite_count", default=0)
    try:
        likes = int(likes or 0)
    except (ValueError, TypeError):
        likes = 0
    return {
        "id": tweet_id,
        "text": str(pick(row, "text", "content", default="")),
        "username": str(pick(author, "username", default=pick(row, "username", "screen_name", default=""))),
        "name": str(pick(author, "name", default=pick(row, "name", default=""))),
        "created_at": pick(row, "createdAt", "created_at", "posted_time", default=""),
        "likes": likes,
        "replies_count": pick(row, "replyCount", "replies", "reply_count", default=0),
        "url": str(pick(row, "url", "tweet_url", "post_url", default=f"https://x.com/{pick(author, 'username', default='i')}/status/{tweet_id}")),
        "raw": row,
    }


def api_get(url: str, api_key: str, allow_incomplete: bool = False) -> dict[str, Any]:
    request = Request(url, headers={"x-api-key": api_key, "Accept": "application/json", "User-Agent": "HashtagTopPosts/1.0"})
    try:
        with urlopen(request, timeout=45) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        if e.code == 424 and allow_incomplete:
            try:
                return json.loads(detail)
            except json.JSONDecodeError:
                pass
        raise RuntimeError(f"X API request failed ({e.code}): {detail[:500]}") from e
    except (URLError, TimeoutError) as e:
        raise RuntimeError(f"Network error while contacting Xquik: {e}") from e


def search_pages(query: str, api_key: str, max_pages: int, page_size: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    cursor = None
    seen_cursors: set[str] = set()
    for _ in range(max_pages):
        params = {"q": query, "queryType": "Top", "limit": str(page_size)}
        if cursor:
            params["cursor"] = cursor
        page = api_get(f"{API_ROOT}/search?{urlencode(params)}", api_key)
        rows.extend(page.get("tweets", []))
        cursor = page.get("next_cursor")
        if not page.get("has_next_page") or not cursor or cursor in seen_cursors:
            break
        seen_cursors.add(cursor)
    return rows


def replies_for(tweet_id: str, api_key: str, max_replies: int, max_pages: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    collected: list[dict[str, Any]] = []
    cursor = None
    seen_cursors: set[str] = set()
    diagnostic: dict[str, Any] = {}
    for _ in range(max_pages):
        params = {"limit": str(min(100, max_replies))}
        if cursor:
            params["cursor"] = cursor
        try:
            page = api_get(f"{API_ROOT}/{tweet_id}/replies?{urlencode(params)}", api_key, allow_incomplete=True)
        except RuntimeError as e:
            raise RuntimeError(f"Could not load replies for post {tweet_id}: {e}") from e
        collected.extend(page.get("tweets", []))
        diagnostic = page.get("diagnostic", diagnostic)
        cursor = page.get("next_cursor")
        if not page.get("has_next_page") or not cursor or cursor in seen_cursors or len(collected) >= max_replies:
            break
        seen_cursors.add(cursor)
        time.sleep(0.2)
    return [normalize_tweet(row) for row in collected[:max_replies]], diagnostic


def add_months(month: date, offset: int) -> date:
    index = month.year * 12 + month.month - 1 + offset
    return date(index // 12, index % 12 + 1, 1)


def month_windows(today: date) -> list[tuple[str, date, date]]:
    current = date(today.year, today.month, 1)
    first = add_months(current, -(MONTHS_TO_SCAN - 1))
    return [(start.strftime("%Y-%m"), start, add_months(start, 1)) for start in (add_months(first, i) for i in range(MONTHS_TO_SCAN))]


def markdown_report(tag: str, months: list[dict[str, Any]], built: str) -> str:
    lines = [f"# Monthly top posts for {tag}", "", f"Collected: {built} UTC", "", "Top five posts per month, ranked by likes. No author appears more than six times in the complete report. Likes are the X equivalent of upvotes.", ""]
    for month in months:
        lines.extend([f"## {month['month']} — {len(month['posts'])} selected post(s)", ""])
        if not month["posts"]:
            lines.extend(["No eligible posts were returned for this month within the configured search-page limit.", ""])
            continue
        for rank, post in enumerate(month["posts"], 1):
            lines.extend([
                f"### {rank}. {post['likes']:,} likes — @{post['username'] or 'unknown'}",
                "", post["text"].replace("\r", ""), "", f"[Open post]({post['url']})  ",
                f"Posted: {post['created_at'] or 'unknown'}  ",
                f"Reply coverage complete: {post.get('reply_coverage_complete', 'not reported')}", "",
                "#### Most-liked replies", "",
            ])
            if not post["top_replies"]:
                lines.append("No replies returned for this post.")
            for i, reply in enumerate(post["top_replies"], 1):
                lines.extend([f"{i}. **{reply['likes']:,} likes — @{reply['username'] or 'unknown'}**", "", reply["text"], "", f"[Open reply]({reply['url']})", ""])
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    print("X Hashtag Top Posts + Replies (read-only)\n")
    tag = input("Hashtag (with or without #): ").strip()
    tag = tag.lstrip("#").strip()
    if not tag or not re.fullmatch(r"[\w]+", tag, flags=re.UNICODE):
        print("Enter one hashtag using letters, digits, or underscores.", file=sys.stderr)
        return 2
    try:
        post_pages = max(1, min(20, int(input("Search pages to scan per month (up to 200 posts per page)? [1]: ").strip() or "1")))
        max_replies = max(1, min(500, int(input("Replies to check per selected post? [100]: ").strip() or "100")))
    except ValueError:
        print("Limits must be whole numbers.", file=sys.stderr)
        return 2
    api_key = read_key()
    if not api_key:
        print("Missing XQUIK_API_KEY. Copy .env.example to .env and add your Xquik API key.", file=sys.stderr)
        return 2
    month_count = MONTHS_TO_SCAN
    max_search_records = month_count * post_pages * 200
    max_selected_posts = month_count * TOP_PER_MONTH
    max_reply_records = max_selected_posts * max_replies
    print(f"\nThis run searches {month_count} monthly windows and selects up to {max_selected_posts} posts.")
    print(f"Estimated upper bound: {max_search_records:,} search results + {max_reply_records:,} replies = {max_search_records + max_reply_records:,} returned records/credits.")
    print("Actual usage is usually lower; Xquik charges by returned records. The six-post-per-author cap can also reduce the selected count.")
    if input("Continue with this collection? [y/N]: ").strip().lower() != "y":
        print("Cancelled before searching.")
        return 0
    try:
        print(f"\nSearching #{tag} from {month_windows(date.today())[0][0]} through {month_windows(date.today())[-1][0]} …")
        windows = month_windows(date.today())
        author_counts: dict[str, int] = {}
        months: list[dict[str, Any]] = []
        total_scanned = 0
        posts: list[dict[str, Any]] = []
        for month_name, start, until in windows:
            query = f"#{tag} since:{start.isoformat()} until:{until.isoformat()}"
            raw = search_pages(query, api_key, post_pages, 200)
            by_id: dict[str, dict[str, Any]] = {}
            for row in raw:
                post = normalize_tweet(row)
                if post["id"]:
                    by_id[post["id"]] = post
            total_scanned += len(by_id)
            month_posts: list[dict[str, Any]] = []
            for post in sorted(by_id.values(), key=lambda item: item["likes"], reverse=True):
                author_key = post["username"].strip().casefold() or f"unknown:{post['id']}"
                if author_counts.get(author_key, 0) >= AUTHOR_POST_CAP:
                    continue
                post["month"] = month_name
                month_posts.append(post)
                posts.append(post)
                author_counts[author_key] = author_counts.get(author_key, 0) + 1
                if len(month_posts) == TOP_PER_MONTH:
                    break
            months.append({"month": month_name, "posts_scanned": len(by_id), "posts": month_posts})
            print(f"{month_name}: scanned {len(by_id)}; selected {len(month_posts)}")
        if not posts:
            print("No eligible posts were returned. Check the hashtag and API search access.")
            return 0
        for index, post in enumerate(posts, 1):
            print(f"Loading replies {index}/{len(posts)} ({post['month']}): {post['id']}")
            replies, diagnostic = replies_for(post["id"], api_key, max_replies, min(10, max(1, (max_replies + 99) // 100)))
            post["top_replies"] = sorted(replies, key=lambda x: x["likes"], reverse=True)[:10]
            post["reply_coverage_complete"] = diagnostic.get("complete", "not reported") if isinstance(diagnostic, dict) else "not reported"
            post["reply_diagnostic"] = diagnostic
            del post["raw"]
            for reply in post["top_replies"]:
                del reply["raw"]
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")
        out_dir = ROOT / "output"
        out_dir.mkdir(exist_ok=True)
        built = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        payload = {
            "hashtag": f"#{tag}", "collected_at_utc": built,
            "range_start": windows[0][1].isoformat(), "range_end_exclusive": windows[-1][2].isoformat(),
            "posts_scanned": total_scanned, "top_per_month": TOP_PER_MONTH,
            "max_posts_per_author": AUTHOR_POST_CAP, "months": months,
        }
        json_path = out_dir / f"hashtag_{tag}_{timestamp}.json"
        md_path = out_dir / f"hashtag_{tag}_{timestamp}.md"
        json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        md_path.write_text(markdown_report(f"#{tag}", months, built), encoding="utf-8")
        print(f"\nScanned {total_scanned} posts across {len(months)} months; saved {len(posts)} selected posts to:\n  {md_path}\n  {json_path}")
        return 0
    except Exception as e:
        print(f"\nCould not complete the scrape: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
