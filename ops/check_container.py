"""Validate the local production image and a real restart with provider switches off.

Run against the local Docker daemon. Launches only a new disposable instance,
NEVER an existing service or volume. No Instagram, Twilio or external requests.
"""

import argparse
import json
import os
import secrets
import subprocess
import time
from pathlib import Path

import httpx


def docker(*args, env=None):
    return subprocess.check_output(["docker", *args], text=True, env=env).strip()


def check(image):
    name = "tablecall-check-" + secrets.token_hex(6)
    env = {**os.environ, "TABLECALL_SECRET": secrets.token_hex(32), "STUDIO_PASSWORD": secrets.token_urlsafe(32)}
    # Anonymous local volume belongs only to this check and disappears with this container.
    image_id = docker("image", "inspect", "--format", "{{.Id}}", image)
    docker(
        "run",
        "-d",
        "--rm",
        "--name",
        name,
        "-e",
        "TABLECALL_SECRET",
        "-e",
        "STUDIO_PASSWORD",
        "-e",
        "RENDER_EXTERNAL_URL=https://tablecall.invalid",
        "-e",
        "STUDIO_ENABLED=yes",
        "-e",
        "CALLS_ENABLED=no",
        "-e",
        "PUBLISH_ENABLED=no",
        "-v",
        "/data",
        "-p",
        "127.0.0.1::3000",
        image_id,
        env=env,
    )

    def run(*args):
        return docker("exec", name, *args)

    def healthy(client):
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            try:
                if client.get("/health").json() == {"places": 100, "worker": True}:
                    break
            except (httpx.HTTPError, ValueError):
                pass
            time.sleep(0.5)
        else:
            raise RuntimeError("Local service health check failed")
        assert client.get("/studio").status_code == 401
        assert "Tablecall Studio" in client.get("/studio", auth=("studio", env["STUDIO_PASSWORD"])).text
        boot = client.get("/api/bootstrap")
        assert "Secure" in boot.headers.get("set-cookie", "")
        assert "HttpOnly" in boot.headers.get("set-cookie", "")
        assert "samesite=strict" in boot.headers.get("set-cookie", "").lower()
        assert len(boot.json()["places"]) == 100 and not any(p["available"] for p in boot.json()["places"])
        assert client.get("/api/reels").json() == []

    def movies():
        return dict(
            reversed(line.split()) for line in run("sh", "-c", "sha256sum /data/state/media/*.mp4").splitlines()
        )

    try:
        addr = docker("port", name, "3000/tcp")
        if not addr.startswith("127.0.0.1:"):
            raise ValueError("Test service should be bound to loopback")
        with httpx.Client(base_url="http://" + addr, timeout=10) as client:
            healthy(client)
            start = time.monotonic()
            peak = 0
            for _ in range(300):
                raw = run("sh", "-c", "for f in /proc/[0-9]*/status; do grep '^VmRSS:' \"$f\"; done")
                peak = max(peak, sum(int(q.split()[1]) for q in raw.splitlines()))
                files = run("sh", "-c", "find /data/state/media -maxdepth 1 -name '*.mp4' -print")
                if len(files.splitlines()) == 3:
                    data = json.loads(run("python", "-m", "studio", "report"))
                    if all(r["state"] == "ready" for r in data["reels"]):
                        break
                time.sleep(1)
            else:
                raise RuntimeError("No complete three-video batch")
            elapsed = round(time.monotonic() - start, 2)
            before = movies()
            assert len(before) == len(set(before.values())) == len(data["reels"]) == 3
            assert all(
                not r["link"] and r["opt_in"] is None and all(x is None for x in r["instagram"].values())
                for r in data["reels"]
            )
            docker("restart", "--timeout", "15", name)
            # Randomly assigned ports can change on restart.
            with httpx.Client(base_url="http://" + docker("port", name, "3000/tcp"), timeout=10) as again:
                healthy(again)
            assert before == movies()
            calls = json.loads(run("python", "-m", "tablecall.ops", "audit"))
            assert calls["attempts"] == 0 and not calls["calling_configured"]
            return dict(
                local_only=True,
                image=image_id,
                video_count=3,
                status="rendered and byte-identical across restart",
                draft_sha256=before,
                seconds_including_polls=elapsed,
                peak_sampled_RSS_KiB=peak,
                checked_at_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                note="Sampled process RSS sum on this machine. No enforced memory cap or external integrations tested.",
            )
    finally:
        docker("stop", "--timeout", "12", name)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Please enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="tablecall:local")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = json.dumps(check(args.image), indent=2)
    if args.out:
        args.out.write_text(report + "\n")
    print(report)
