#!/usr/bin/env python3
"""
Save a Twitter/X thread with its replies using the Twitter API v2.

Usage:
    python save_thread.py <tweet_url_or_id> [options]

Requirements:
    pip install tweepy python-dotenv

Environment variables (or .env file):
    TWITTER_BEARER_TOKEN  - Twitter API v2 Bearer Token
                            Get one at https://developer.twitter.com/en/portal/dashboard
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

try:
    import tweepy
except ImportError:
    print("Error: tweepy not installed. Run: pip install tweepy", file=sys.stderr)
    sys.exit(1)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


TWEET_FIELDS = [
    "id", "text", "author_id", "created_at", "conversation_id",
    "in_reply_to_user_id", "referenced_tweets", "public_metrics",
    "entities", "attachments",
]
USER_FIELDS = ["id", "name", "username", "profile_image_url", "verified"]
EXPANSIONS = ["author_id", "referenced_tweets.id", "attachments.media_keys"]
MEDIA_FIELDS = ["type", "url", "preview_image_url", "alt_text"]


def extract_tweet_id(url_or_id: str) -> str:
    match = re.search(r"/status/(\d+)", url_or_id)
    if match:
        return match.group(1)
    if url_or_id.strip().isdigit():
        return url_or_id.strip()
    raise ValueError(f"Cannot extract tweet ID from: {url_or_id!r}")


def _tweet_to_dict(tweet, users: dict, media_map: dict) -> dict:
    t = {
        "id": str(tweet.id),
        "text": tweet.text,
        "author_id": str(tweet.author_id),
        "author": users.get(str(tweet.author_id), {"username": "unknown", "name": "Unknown"}),
        "created_at": tweet.created_at.isoformat() if tweet.created_at else None,
        "public_metrics": tweet.public_metrics,
        "in_reply_to_user_id": str(tweet.in_reply_to_user_id) if tweet.in_reply_to_user_id else None,
        "media": [],
    }
    username = t["author"].get("username", "i")
    t["url"] = f"https://x.com/{username}/status/{tweet.id}"

    if tweet.attachments and isinstance(tweet.attachments, dict):
        for mk in tweet.attachments.get("media_keys") or []:
            if mk in media_map:
                t["media"].append(media_map[mk])

    return t


def _collect_includes(includes, users: dict, media_map: dict):
    if not includes:
        return
    for user in includes.get("users") or []:
        users[str(user.id)] = {
            "id": str(user.id),
            "name": user.name,
            "username": user.username,
        }
    for m in includes.get("media") or []:
        media_map[m.media_key] = {
            "type": m.type,
            "url": getattr(m, "url", None) or getattr(m, "preview_image_url", None),
            "alt_text": getattr(m, "alt_text", None),
        }


def fetch_thread_and_replies(client: tweepy.Client, tweet_id: str) -> dict:
    users: dict = {}
    media_map: dict = {}

    print(f"Fetching root tweet {tweet_id} ...")
    root_resp = client.get_tweet(
        tweet_id,
        tweet_fields=TWEET_FIELDS,
        user_fields=USER_FIELDS,
        expansions=EXPANSIONS,
        media_fields=MEDIA_FIELDS,
    )
    if not root_resp.data:
        raise ValueError(f"Tweet {tweet_id} not found or not accessible.")

    root_tweet = root_resp.data
    _collect_includes(root_resp.includes, users, media_map)

    conversation_id = str(root_tweet.conversation_id)
    author_id = str(root_tweet.author_id)

    print(f"Conversation ID : {conversation_id}")
    author_handle = users.get(author_id, {}).get("username", "unknown")
    print(f"Author          : @{author_handle} (id {author_id})")

    # Gather every tweet in the conversation (the thread + all replies).
    # search_recent_tweets covers the last 7 days; older threads need
    # the Academic Research / Pro access tier and search_all_tweets.
    print("Searching for all tweets in conversation ...")
    all_tweets: list = []
    try:
        for page in tweepy.Paginator(
            client.search_recent_tweets,
            query=f"conversation_id:{conversation_id}",
            tweet_fields=TWEET_FIELDS,
            user_fields=USER_FIELDS,
            expansions=EXPANSIONS,
            media_fields=MEDIA_FIELDS,
            max_results=100,
        ):
            if page.data:
                all_tweets.extend(page.data)
            _collect_includes(page.includes, users, media_map)
    except tweepy.errors.TweepyException as exc:
        print(f"Warning: conversation search failed ({exc}). Only root tweet available.", file=sys.stderr)

    # Ensure the root tweet is always present.
    seen_ids = {str(t.id) for t in all_tweets}
    if str(root_tweet.id) not in seen_ids:
        all_tweets.append(root_tweet)

    thread_tweets = []
    reply_tweets = []

    for tweet in all_tweets:
        entry = _tweet_to_dict(tweet, users, media_map)
        if str(tweet.author_id) == author_id:
            thread_tweets.append(entry)
        else:
            reply_tweets.append(entry)

    thread_tweets.sort(key=lambda t: t["created_at"] or "")
    reply_tweets.sort(key=lambda t: t["created_at"] or "")

    return {
        "root_tweet_id": str(root_tweet.id),
        "conversation_id": conversation_id,
        "author": users.get(author_id, {"username": "unknown", "name": "Unknown"}),
        "fetched_at": datetime.utcnow().isoformat() + "Z",
        "thread": thread_tweets,
        "replies": reply_tweets,
        "stats": {
            "thread_length": len(thread_tweets),
            "reply_count": len(reply_tweets),
        },
    }


# ── Output formatters ──────────────────────────────────────────────────────────

def save_as_json(data: dict, path: Path):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    print(f"Saved JSON     : {path}")


def save_as_markdown(data: dict, path: Path):
    author = data["author"]
    lines = [
        f"# Thread by @{author.get('username', 'unknown')} ({author.get('name', '')})",
        "",
        f"> **Fetched:** {data['fetched_at']}  ",
        f"> **Conversation ID:** {data['conversation_id']}",
        "",
        "---",
        "",
        f"## Thread ({data['stats']['thread_length']} tweets)",
        "",
    ]

    for i, tweet in enumerate(data["thread"], 1):
        ts = tweet.get("created_at", "")
        lines += [
            f"### [{i}] @{tweet['author']['username']} — {ts}",
            "",
            tweet["text"],
            "",
        ]
        for m in tweet.get("media") or []:
            url = m.get("url") or ""
            alt = m.get("alt_text") or m.get("type", "media")
            lines.append(f"![{alt}]({url})")
        metrics = tweet.get("public_metrics") or {}
        lines += [
            "",
            f"*Likes: {metrics.get('like_count', 0)} | "
            f"Retweets: {metrics.get('retweet_count', 0)} | "
            f"Replies: {metrics.get('reply_count', 0)}*",
            "",
            f"[View on X]({tweet['url']})",
            "",
            "---",
            "",
        ]

    if data["replies"]:
        lines += [
            f"## Replies ({data['stats']['reply_count']})",
            "",
        ]
        for tweet in data["replies"]:
            ts = tweet.get("created_at", "")
            lines += [
                f"### @{tweet['author']['username']} — {ts}",
                "",
                tweet["text"],
                "",
            ]
            for m in tweet.get("media") or []:
                url = m.get("url") or ""
                alt = m.get("alt_text") or m.get("type", "media")
                lines.append(f"![{alt}]({url})")
            metrics = tweet.get("public_metrics") or {}
            likes = metrics.get("like_count", 0)
            lines += [
                "",
                f"*Likes: {likes}*",
                "",
                f"[View on X]({tweet['url']})",
                "",
                "---",
                "",
            ]

    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print(f"Saved Markdown : {path}")


# ── CLI ────────────────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Save a Twitter/X thread with its replies.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  python save_thread.py https://x.com/user/status/1234567890
  python save_thread.py 1234567890 --output my_thread
  python save_thread.py 1234567890 --format json
  python save_thread.py 1234567890 --format markdown
        """,
    )
    parser.add_argument("tweet", help="Tweet URL or numeric ID")
    parser.add_argument(
        "--output", "-o",
        default=None,
        help="Base filename without extension (default: thread_<id>)",
    )
    parser.add_argument(
        "--format", "-f",
        choices=["json", "markdown", "both"],
        default="both",
        help="Output format (default: both)",
    )
    parser.add_argument(
        "--token",
        default=None,
        help="Twitter Bearer Token (overrides TWITTER_BEARER_TOKEN env var)",
    )
    return parser


def main():
    args = build_parser().parse_args()

    bearer_token = args.token or os.environ.get("TWITTER_BEARER_TOKEN")
    if not bearer_token:
        print(
            "Error: Twitter Bearer Token required.\n"
            "  Option 1 – environment variable:  export TWITTER_BEARER_TOKEN=your_token\n"
            "  Option 2 – .env file:             TWITTER_BEARER_TOKEN=your_token\n"
            "  Option 3 – CLI flag:              --token your_token\n"
            "  Get a token at https://developer.twitter.com/en/portal/dashboard",
            file=sys.stderr,
        )
        sys.exit(1)

    try:
        tweet_id = extract_tweet_id(args.tweet)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    output_base = args.output or f"thread_{tweet_id}"

    client = tweepy.Client(bearer_token=bearer_token, wait_on_rate_limit=True)

    try:
        data = fetch_thread_and_replies(client, tweet_id)
    except tweepy.errors.Unauthorized:
        print("Error: Invalid or expired Bearer Token.", file=sys.stderr)
        sys.exit(1)
    except tweepy.errors.Forbidden as exc:
        print(f"Error: Access forbidden — {exc}", file=sys.stderr)
        sys.exit(1)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    except tweepy.errors.TweepyException as exc:
        print(f"Error: Twitter API error — {exc}", file=sys.stderr)
        sys.exit(1)

    print(
        f"\nDone — thread: {data['stats']['thread_length']} tweets, "
        f"replies: {data['stats']['reply_count']}\n"
    )

    if args.format in ("json", "both"):
        save_as_json(data, Path(f"{output_base}.json"))
    if args.format in ("markdown", "both"):
        save_as_markdown(data, Path(f"{output_base}.md"))


if __name__ == "__main__":
    main()
