"""Run against the Dockerized stack: docker compose exec api python -m tests.smoke_test"""
import json
import os
import time
import uuid
from urllib.error import HTTPError
from urllib.request import Request, build_opener, HTTPRedirectHandler

BASE = os.environ.get("LINKPULSE_URL", "http://localhost:8000").rstrip("/")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


opener = build_opener(NoRedirect())


def call(path, method="GET", body=None, token=None, expected=200):
    headers = {"User-Agent": "LinkPulseSmoke/1.0"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    req = Request(BASE + path, method=method, headers=headers,
                  data=json.dumps(body).encode() if body is not None else None)
    try:
        response = opener.open(req, timeout=10)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read()
        assert response.code == expected, (method, path, expected, response.code, raw)
        data = json.loads(raw) if response.headers.get_content_type() == "application/json" else None
        return data, response.headers


def main():
    nonce = uuid.uuid4().hex[:12]
    creds = {"email": f"smoke-{nonce}@example.test", "password": "smoke-password-123"}
    other = {"email": f"smoke-other-{nonce}@example.test", "password": "smoke-password-123"}
    health, _ = call("/api/health")
    assert health["status"] == "ok"
    auth, _ = call("/api/auth/register", "POST", creds, expected=201)
    token = auth["access_token"]
    call("/api/auth/register", "POST", creds, expected=409)
    call("/api/auth/login", "POST", {**creds, "password": "incorrect-password"}, expected=401)
    login, _ = call("/api/auth/login", "POST", creds)
    assert login["access_token"]
    other_auth, _ = call("/api/auth/register", "POST", other, expected=201)
    other_token = other_auth["access_token"]

    alias = f"smoke-{nonce}"
    payload = {"url": "https://example.com/", "alias": alias}
    call("/api/links", expected=401)
    call("/api/links", "POST", {"url": "javascript:alert(1)"}, token, 422)
    link, _ = call("/api/links", "POST", payload, token, 201)
    call("/api/links", "POST", payload, other_token, 409)
    created, _ = call("/api/links", token=token)
    assert any(row["id"] == link["id"] for row in created)
    other_links, _ = call("/api/links", token=other_token)
    assert not other_links
    call(f"/api/links/{link['id']}", "DELETE", token=other_token, expected=404)

    _, headers = call(f"/r/{alias}", expected=302)
    assert headers["Location"] == payload["url"] and headers["X-Cache"] == "HIT"
    # Clear the Redis key to force a cache-aside miss.
    from app.services import redis
    redis.delete(f"link:{alias}")
    _, headers = call(f"/r/{alias}", expected=302)
    assert headers["X-Cache"] == "MISS"
    _, headers = call(f"/r/{alias}", expected=302)
    assert headers["X-Cache"] == "HIT"

    for _ in range(20):
        analytics, _ = call("/api/analytics", token=token)
        if analytics["per_link"].get(str(link["id"]), 0) >= 3:
            break
        time.sleep(.25)
    else:
        raise AssertionError("MongoDB click events were not recorded")
    assert analytics["total_clicks"] >= 3
    other_analytics, _ = call("/api/analytics", token=other_token)
    assert other_analytics["total_clicks"] == 0

    call(f"/api/links/{link['id']}", "DELETE", token=token, expected=204)
    call(f"/r/{alias}", expected=404)
    # 20 valid creates per fixed one-minute window; previous create consumed one.
    for i in range(19):
        item, _ = call("/api/links", "POST", {"url": payload["url"]}, token, 201)
        call(f"/api/links/{item['id']}", "DELETE", token=token, expected=204)
    call("/api/links", "POST", {"url": payload["url"]}, token, 429)
    print("PASS: health, auth, authorization, links, Redis hit/miss and rate limiting, MongoDB analytics, deletion.")
    print("Smoke-test users and click events are retained in the development databases.")


if __name__ == "__main__":
    main()
