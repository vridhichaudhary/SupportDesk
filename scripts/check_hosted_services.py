"""Bounded public availability checks; never imply exact-revision deployment."""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen

BACKEND = "https://supportdesk-u7pj.onrender.com"
FRONTEND = "https://support-desk-teal-nine.vercel.app"
TARGETS = {
    "Render liveness": f"{BACKEND}/live",
    "Render readiness": f"{BACKEND}/ready",
    "Vercel frontend": f"{FRONTEND}/",
}


def probe(target):
    name, url = target
    try:
        request = Request(
            url, headers={"User-Agent": "SupportDesk-hosted-verification/1"}
        )
        with urlopen(request, timeout=20) as response:
            if response.status != 200:
                return name, False, f"HTTP {response.status}"
            if name.startswith("Render"):
                payload = json.loads(response.read(65536))
                if not isinstance(payload, dict) or payload.get("status") not in (
                    "healthy",
                    "degraded",
                ):
                    return name, False, "unhealthy response"
                if name == "Render readiness":
                    if any(
                        payload.get(key) != "healthy" for key in ("database", "redis")
                    ):
                        return name, False, "database or Redis unavailable"
                    if payload.get("celery") == "unhealthy":
                        return (
                            name,
                            True,
                            "ready; background worker degraded (not verified)",
                        )
            return name, True, "HTTP 200"
    except (OSError, ValueError) as exc:
        # No response bodies, headers or exception messages in CI logs.
        return name, False, type(exc).__name__


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wait-seconds", type=int, default=600)
    args = parser.parse_args()
    if not 0 <= args.wait_seconds <= 600:
        parser.error("--wait-seconds must be between 0 and 600")
    deadline = time.monotonic() + args.wait_seconds
    while True:
        with ThreadPoolExecutor(max_workers=3) as executor:
            results = list(executor.map(probe, TARGETS.items()))
        for name, ok, detail in results:
            print(f"{'PASS' if ok else 'WAIT'} {name}: {detail}", flush=True)
        if all(ok for _, ok, _ in results):
            print(
                "Hosted availability passed. Revision and feature acceptance are separate."
            )
            return 0
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            print("Hosted availability failed; inspect Render/Vercel deployment logs.")
            return 1
        time.sleep(min(15, remaining))


if __name__ == "__main__":
    raise SystemExit(main())
