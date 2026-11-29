#!/usr/bin/env python3
"""social-username-checker

Check on which social networks a username exists, using the SocialLens API.

Usage:
    export SOCIALLENS_API_KEY="YOUR_API_KEY"
    python username_checker.py --username nike
    python username_checker.py --username nike --networks tiktok instagram x

Every network checked costs 1 read of the API (9 networks = 9 reads).
Get a free key (250 reads, no credit card) at https://sociallens.dev/register
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import requests

API_URL = "https://api.sociallens.dev/v1/profile"
API_KEY_ENV = "SOCIALLENS_API_KEY"

# The 9 networks covered by the /v1/profile endpoint.
NETWORKS = [
    "tiktok",
    "instagram",
    "youtube",
    "x",
    "reddit",
    "facebook",
    "linkedin",
    "threads",
    "pinterest",
]

REQUEST_TIMEOUT = 30  # seconds, some networks take a few seconds to answer
MAX_WORKERS = 9       # one thread per network: a full run is 9 requests, far below 60 per minute
MAX_ATTEMPTS = 3      # tries per network when the API asks us to slow down (429 or 409)
DEFAULT_WAIT = 2      # seconds to wait when the API sends no Retry-After header
MAX_WAIT = 60         # never sleep longer than this between two tries

# Values shown in the "Exists" column.
EXISTS = "yes"
NOT_FOUND = "no"
UNKNOWN = "unknown"
UNAVAILABLE = "temporarily unavailable"
NOT_SUPPORTED = "not supported"
RATE_LIMITED = "rate limited"
NO_CREDITS = "no credits"
INVALID_KEY = "invalid key"
EMAIL_NOT_VERIFIED = "email not verified"


@dataclass
class Result:
    """Outcome of one check (one username on one network)."""

    network: str
    status: str
    followers: int | None = None
    charged: int | None = None  # reads charged by the API, None when the API did not say


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check on which social networks a username exists (powered by the SocialLens API).",
        epilog="Every network checked costs 1 read of the API. Checking all 9 networks costs 9 reads.",
    )
    parser.add_argument(
        "--username",
        required=True,
        help="username to check, with or without the @",
    )
    parser.add_argument(
        "--networks",
        nargs="+",
        metavar="NETWORK",
        help="limit the check to these networks, separated by spaces or commas "
        "(default: all 9). Choices: " + ", ".join(NETWORKS),
    )
    args = parser.parse_args()

    args.username = args.username.strip().lstrip("@")
    if not args.username:
        parser.error("--username cannot be empty")

    if args.networks:
        # Accept "tiktok instagram", "tiktok,instagram" or a mix of both.
        chosen = []
        for chunk in args.networks:
            for name in chunk.split(","):
                name = name.strip().lower()
                if name and name not in chosen:
                    chosen.append(name)
        unknown = [name for name in chosen if name not in NETWORKS]
        if unknown:
            parser.error(
                "unknown network(s): " + ", ".join(unknown) + ". Choose from: " + ", ".join(NETWORKS)
            )
        if not chosen:
            parser.error("--networks needs at least one network")
        args.networks = chosen
    else:
        args.networks = list(NETWORKS)

    return args


def retry_delay(response: requests.Response) -> int:
    """Seconds to wait before the next try, taken from the Retry-After header."""
    try:
        seconds = int(response.headers.get("Retry-After", ""))
    except ValueError:
        seconds = DEFAULT_WAIT
    return max(1, min(seconds, MAX_WAIT))


def parse_json(response: requests.Response) -> dict | None:
    """Return the JSON body as a dict, or None when the body is not a JSON object."""
    try:
        data = response.json()
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def interpret(network: str, response: requests.Response) -> Result:
    """Turn one API response into a Result."""
    status = response.status_code
    data = parse_json(response)

    # Account level errors: they are not about this network, the whole run is affected.
    if status == 401:
        return Result(network, INVALID_KEY)
    if status == 402:
        return Result(network, NO_CREDITS)
    if status == 403 and data and data.get("error") == "email_not_verified":
        return Result(network, EMAIL_NOT_VERIFIED)

    # Network level errors: mark this network only, the others keep going.
    if status == 501:
        return Result(network, NOT_SUPPORTED)
    if status == 503:
        return Result(network, UNAVAILABLE)
    if status in (429, 409):
        return Result(network, RATE_LIMITED)

    # The API reports a missing profile with exists=false. A "not found" error
    # answered as JSON is read the same way.
    if status == 404 and data is not None:
        return Result(network, NOT_FOUND)

    if status != 200 or data is None:
        return Result(network, f"error (HTTP {status})")

    # Successful answers carry how many reads were charged for the call.
    charged = None
    credits = data.get("credits")
    if isinstance(credits, dict) and isinstance(credits.get("charged"), int):
        charged = credits["charged"]

    if data.get("exists") is False:
        return Result(network, NOT_FOUND, charged=charged)

    # Most networks report "followers". Reddit is read as a subreddit and
    # reports "subscribers" instead.
    followers = data.get("followers")
    if followers is None:
        followers = data.get("subscribers")
    if not isinstance(followers, int) or isinstance(followers, bool):
        followers = None

    if data.get("exists") is True or followers is not None:
        return Result(network, EXISTS, followers=followers, charged=charged)

    return Result(network, UNKNOWN, charged=charged)


def check_network(username: str, network: str, api_key: str) -> Result:
    """Ask the API if the username exists on one network."""
    headers = {"Authorization": f"Bearer {api_key}"}
    params = {"username": username, "platform": network}

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = requests.get(API_URL, headers=headers, params=params, timeout=REQUEST_TIMEOUT)
        except requests.Timeout:
            return Result(network, "timeout")
        except requests.RequestException:
            return Result(network, "network error")

        # 429 = over the per minute limit, 409 = burst on the same key.
        # Both are safe to retry after a short wait.
        if response.status_code in (429, 409) and attempt < MAX_ATTEMPTS:
            time.sleep(retry_delay(response))
            continue
        break

    return interpret(network, response)


def check_all(username: str, networks: list[str], api_key: str) -> list[Result]:
    """Check every network in parallel, one thread per network."""
    workers = min(MAX_WORKERS, len(networks))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        # pool.map returns the results in the same order as the networks list.
        return list(pool.map(lambda network: check_network(username, network, api_key), networks))


def followers_cell(result: Result) -> str:
    """Text for the Followers column."""
    if result.status != EXISTS:
        return ""
    if result.followers is None:
        return "n/a"
    return f"{result.followers:,}"


def print_table(username: str, results: list[Result]) -> None:
    headers = ("Network", "Exists", "Followers")
    rows = [(r.network, r.status, followers_cell(r)) for r in results]
    widths = [max(len(headers[i]), *(len(row[i]) for row in rows)) for i in range(3)]

    def line(cells: tuple[str, str, str]) -> str:
        # Text columns are left aligned, the followers number is right aligned.
        text = f"{cells[0]:<{widths[0]}}  {cells[1]:<{widths[1]}}  {cells[2]:>{widths[2]}}"
        return text.rstrip()

    print(f"Username: @{username}")
    print()
    print(line(headers))
    print("  ".join("-" * width for width in widths))
    for row in rows:
        print(line(row))
    print()

    found = sum(1 for r in results if r.status == EXISTS)
    summary = f"Found on {found} of {len(results)} networks."
    charges = [r.charged for r in results if r.charged is not None]
    if charges:
        summary += f" Reads used: {sum(charges)}."
    print(summary)


def main() -> None:
    args = parse_args()

    # The key always comes from the environment, never from the code.
    api_key = os.environ.get(API_KEY_ENV, "").strip()
    if not api_key:
        sys.exit(f"Error: {API_KEY_ENV} is not set. Get a free key at https://sociallens.dev/register")

    results = check_all(args.username, args.networks, api_key)
    statuses = {r.status for r in results}

    # A bad key or an unverified email fails every request, so there is no table to show.
    if INVALID_KEY in statuses:
        sys.exit("Error: check your SOCIALLENS_API_KEY")
    if EMAIL_NOT_VERIFIED in statuses:
        sys.exit("Error: confirm the email of your SocialLens account, then run again")

    print_table(args.username, results)

    # Credits can run out in the middle of a run: show what was read, then explain.
    if NO_CREDITS in statuses:
        sys.exit("Error: no credits left, get more at https://sociallens.dev")


if __name__ == "__main__":
    main()
