"""Posts new YouTube videos and scheduled posts to a Telegram channel.

Settings come from environment variables (see .github/workflows/bot.yml).
Uses only the Python standard library.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
STATE = Path("state.json")
POSTS = Path("posts.json")
MAX_LATE = timedelta(hours=12)  # older scheduled posts are skipped, not sent late
API = os.environ.get("TELEGRAM_API", "https://api.telegram.org")
FEED = os.environ.get(
    "YOUTUBE_FEED",
    "https://www.youtube.com/feeds/videos.xml?channel_id="
    + os.environ.get("YOUTUBE_CHANNEL_ID", ""),
)
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}


def telegram(method, payload):
    """Call Telegram. Errors never include the URL, because it holds the token."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("The TELEGRAM_BOT_TOKEN secret is missing.")
    request = urllib.request.Request(
        f"{API}/bot{token}/{method}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)["result"]
    except urllib.error.HTTPError as error:
        try:
            reason = json.load(error).get("description", "")
        except ValueError:
            reason = ""
        raise RuntimeError(f"Telegram refused {method}: {error.code} {reason}") from None
    except (urllib.error.URLError, TimeoutError):
        raise RuntimeError(f"Could not reach Telegram for {method}.") from None


def send_text(text):
    telegram("sendMessage", {"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text})


def send_post(post):
    if post.get("type", "text") == "text":
        send_text(post["text"])
        return
    payload = {
        "chat_id": os.environ["TELEGRAM_CHAT_ID"],
        "type": "quiz",
        "is_anonymous": True,  # channels only allow anonymous polls
        "question": post["question"],
        "options": [{"text": option} for option in post["options"]],
        "correct_option_ids": [post["answer"] - 1],
    }
    if post.get("explanation"):
        payload["explanation"] = post["explanation"]
    telegram("sendPoll", payload)


def check_post(post):
    """Return the post's time, or raise ValueError saying what is wrong."""
    if not post.get("id"):
        raise ValueError("a post has no id")
    when = datetime.strptime(post["time"], "%Y-%m-%d %H:%M").replace(tzinfo=IST)
    kind = post.get("type", "text")
    if kind == "text":
        if not 1 <= len(post["text"]) <= 4096:
            raise ValueError("text must be 1 to 4096 characters")
    elif kind == "quiz":
        options = post["options"]
        if not 1 <= len(post["question"]) <= 300:
            raise ValueError("question must be 1 to 300 characters")
        if not 2 <= len(options) <= 10 or any(not 1 <= len(o) <= 100 for o in options):
            raise ValueError("use 2 to 10 options of up to 100 characters each")
        if not isinstance(post["answer"], int) or not 1 <= post["answer"] <= len(options):
            raise ValueError("answer must be the number of the correct option")
        if len(post.get("explanation", "")) > 200:
            raise ValueError("explanation must be up to 200 characters")
    else:
        raise ValueError(f"unknown type {kind!r}")
    return when


def load(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save(state):
    STATE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def read_feed():
    """Read the YouTube feed, which sometimes fails briefly; try a few times."""
    for wait in (5, 15, 30, None):
        try:
            with urllib.request.urlopen(FEED, timeout=30) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError):
            if wait is None:
                raise
            time.sleep(wait)


def run_videos(state):
    root = ET.fromstring(read_feed())
    videos = [
        (e.findtext("yt:videoId", "", NS), e.findtext("a:title", "", NS))
        for e in root.findall("a:entry", NS)
    ]
    if "videos" not in state:
        # First run: remember what is already there instead of announcing it all.
        state["videos"] = [video_id for video_id, _ in videos]
        save(state)
        print(f"Remembered {len(videos)} existing videos.")
        return
    for video_id, title in reversed(videos):  # oldest first
        if video_id in state["videos"]:
            continue
        send_text(f"New video: {title}\n\nhttps://www.youtube.com/watch?v={video_id}")
        state["videos"].append(video_id)
        save(state)
        print(f"Announced video {video_id}.")


def run_posts(state, now):
    done = state.setdefault("posts", [])
    problems = []
    for post in load(POSTS, []):
        name = post.get("id", "(no id)")
        if name in done:
            continue
        try:
            when = check_post(post)
            if when > now:
                continue
            if now - when > MAX_LATE:
                print(f"Skipped {name}: more than 12 hours late.")
            else:
                send_post(post)
                print(f"Sent {name}.")
        except KeyError as error:
            problems.append(f"{name}: missing {error}")
            continue
        except (ValueError, RuntimeError) as error:
            problems.append(f"{name}: {error}")
            continue
        done.append(name)
        save(state)
    return problems


def main():
    if os.environ.get("MODE") == "test":
        try:
            send_text(os.environ["TEST_MESSAGE"])
        except RuntimeError as error:
            sys.exit(str(error))
        print("Test message sent.")
        return
    state = load(STATE, {})
    problems = run_posts(state, datetime.now(IST))
    try:
        run_videos(state)
    except (urllib.error.URLError, TimeoutError, ET.ParseError) as error:
        problems.append(f"Could not read the YouTube feed: {error}")
    except RuntimeError as error:
        problems.append(str(error))
    if problems:
        sys.exit("\n".join(problems))


if __name__ == "__main__":
    main()
