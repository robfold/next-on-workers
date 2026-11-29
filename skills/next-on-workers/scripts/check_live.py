#!/usr/bin/env python3
"""Check that a Next.js app on Cloudflare Workers serves this build, with its styles.

Sends GET requests only, to the host in URL and nowhere else: every request,
including each redirect hop, is checked against that host before it is sent.
Works the same against `opennextjs-cloudflare preview` or `wrangler dev` on
127.0.0.1 and against the live URL.

Exit codes: 0 every check passed, 1 at least one FAIL, 2 usage error.
"""

import argparse
import http.client
import re
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

USER_AGENT = "next-on-workers-check/0.2"
MAX_REDIRECTS = 5
MAX_BODY = 5 * 1024 * 1024
STYLESHEET = re.compile(r"<link\b[^>]*>", re.IGNORECASE)
HREF = re.compile(r"""\bhref\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
REL_STYLESHEET = re.compile(r"""\brel\s*=\s*["'][^"']*\bstylesheet\b""", re.IGNORECASE)
PATH_STATUS = re.compile(r"^(.*)=(\d{3})$")
SELECTOR_END = "{,:. >[)~+\n\t"
REDIRECTS = (301, 302, 303, 307, 308)
NETWORK_ERRORS = (OSError, ValueError, http.client.HTTPException)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


class OffHost(ValueError):
    pass


class Report:
    def __init__(self):
        self.lines = []

    def add(self, level, code, message):
        self.lines.append((level, code, message))

    def failed(self):
        return any(level == "FAIL" for level, _, _ in self.lines)

    def print(self):
        for level, code, message in self.lines:
            print(f"{level} {code}: {message}")
        counts = {lvl: sum(1 for line in self.lines if line[0] == lvl) for lvl in ("PASS", "FAIL", "WARN", "INFO")}
        print("RESULT: " + ", ".join(f"{n} {lvl}" for lvl, n in counts.items()))


def encode_url(url):
    """Percent-encode path and query so non-ASCII or spaces do not break the request line."""
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    if not host.isascii():
        host = host.encode("idna").decode("ascii")
    netloc = host + (f":{parts.port}" if parts.port else "")
    path = urllib.parse.quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~")
    query = urllib.parse.quote(parts.query, safe="=&%:@!$'()*+,;/?-._~")
    return urllib.parse.urlunsplit((parts.scheme, netloc, path, query, ""))


def display(url):
    """Scheme, host, and path only: no query string, no credentials."""
    parts = urllib.parse.urlsplit(url)
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme}://{parts.hostname}{port}{parts.path or '/'}"


def same_origin(url, base):
    a, b = urllib.parse.urlsplit(url), urllib.parse.urlsplit(base)
    return (a.scheme, a.hostname, a.port) == (b.scheme, b.hostname, b.port)


def fetch(url, base, timeout):
    """One GET to the base host, no redirect following. Returns (status, headers, body)."""
    if not same_origin(url, base):
        raise OffHost(f"refusing a request off {display(base)}: {display(url)}")
    request = urllib.request.Request(encode_url(url), headers={"User-Agent": USER_AGENT, "Cache-Control": "no-cache"})
    try:
        with OPENER.open(request, timeout=timeout) as response:
            return response.status, response.headers, response.read(MAX_BODY)
    except urllib.error.HTTPError as error:
        body = error.read(MAX_BODY) if error.fp else b""
        return error.code, error.headers, body


def get(url, base, timeout, follow=True):
    """GET with same-origin redirect following. Returns (status, headers, body, final_url, note)."""
    chain = []
    for _ in range(MAX_REDIRECTS + 1):
        status, headers, body = fetch(url, base, timeout)
        location = headers.get("Location") if headers else None
        if not follow or status not in REDIRECTS or not location:
            return status, headers, body, url, " → ".join(chain)
        target = urllib.parse.urljoin(url, location)
        chain.append(f"{status} {display(target)}")
        if not same_origin(target, base):
            return status, headers, body, url, f"redirects off this host to {display(target)}"
        url = target
    return status, headers, body, url, "too many redirects"


def css_escape(name):
    out = []
    for index, ch in enumerate(name):
        if ch.isascii() and (ch.isalnum() or ch in "-_"):
            if index == 0 and ch.isdigit():
                out.append(f"\\3{ch} ")
            else:
                out.append(ch)
        else:
            out.append("\\" + ch)
    return "".join(out)


def has_selector(css, class_name):
    needle = "." + css_escape(class_name)
    start = 0
    while True:
        index = css.find(needle, start)
        if index == -1:
            return False
        after = css[index + len(needle): index + len(needle) + 1]
        if after == "" or after in SELECTOR_END:
            return True
        start = index + 1


def stylesheet_urls(html, page_url):
    urls = []
    for tag in STYLESHEET.findall(html):
        if REL_STYLESHEET.search(tag):
            href = HREF.search(tag)
            if href:
                urls.append(urllib.parse.urljoin(page_url, href.group(1)))
    return list(dict.fromkeys(urls))


def read_build_id(args):
    if args.build_id:
        return args.build_id.strip()
    if args.build_dir:
        root = Path(args.build_dir)
        for candidate in (root / ".open-next" / "assets" / "BUILD_ID", root / ".next" / "BUILD_ID"):
            if candidate.is_file():
                return candidate.read_text(encoding="utf-8").strip()
        raise FileNotFoundError(f"no .open-next/assets/BUILD_ID or .next/BUILD_ID under {root}")
    return None


def parse_path(spec, default_status):
    """'/x' or '/x=404'. Only a trailing '=' plus three digits is a status, so '/a?b=1' stays a path."""
    match = PATH_STATUS.match(spec)
    if match:
        return match.group(1), int(match.group(2))
    return spec, default_status


def valid_path(path):
    return path.startswith("/") and not path.startswith("//") and "\\" not in path


def check_private(page, base, args, report):
    urls = [page] + [urllib.parse.urljoin(base, parse_path(p, 0)[0]) for p in args.path]
    unchecked = False
    for url in urls:
        path = urllib.parse.urlsplit(url).path or "/"
        status, headers, _, _, _ = get(url, base, args.timeout, follow=False)
        location = (headers.get("Location") or "") if headers else ""
        target = urllib.parse.urljoin(url, location) if location else ""
        host = urllib.parse.urlsplit(target).hostname or ""
        if status in (302, 303, 307) and target and not same_origin(target, base):
            if args.signin_host and not (host == args.signin_host or host.endswith("." + args.signin_host)):
                report.add("FAIL", "private", f"{path} → {status} to {host}, not the sign-in host {args.signin_host}")
                continue
            unchecked = unchecked or not args.signin_host
            report.add("PASS", "private", f"{path} → {status} to {host}")
        elif status in (401, 403):
            report.add("PASS", "private", f"{path} → {status}")
        else:
            report.add("FAIL", "private", f"{path} → {status} without signing in; a private app must not serve it")
    if unchecked:
        report.add("WARN", "signin-host-unchecked", "redirect targets were not matched to a sign-in host; "
                   "pass --signin-host (for Access, <team>.cloudflareaccess.com)")


def check_public(page, base, args, report):
    status, headers, body, final_url, note = get(page, base, args.timeout)
    if note:
        report.add("INFO", "redirect", note)
    if status != 200:
        report.add("FAIL", "page", f"{display(page)} → {status}" + (f" ({note})" if note else ""))
        return
    report.add("PASS", "page", f"{display(final_url)} → 200")
    if headers.get("cf-ray"):
        report.add("INFO", "served-by", "Cloudflare (cf-ray header)")
    html = body.decode("utf-8", "replace")

    if args.expect_text:
        if args.expect_text in html:
            report.add("PASS", "text", f"page contains {args.expect_text!r}")
        else:
            report.add("FAIL", "text", f"page does not contain {args.expect_text!r}")

    sheets = stylesheet_urls(html, final_url)
    local = [u for u in sheets if same_origin(u, base)]
    for skipped in sorted(set(sheets) - set(local)):
        report.add("INFO", "css-skipped", f"not fetched, other host: {display(skipped)}")
    if not local:
        report.add("FAIL", "css", "the page links no stylesheet on this host; Tailwind output is missing")
    css_text = ""
    for url in local:
        css_status, css_headers, css_body, _, _ = get(url, base, args.timeout)
        kind = (css_headers.get("Content-Type") or "") if css_headers else ""
        name = urllib.parse.urlsplit(url).path
        if css_status != 200:
            report.add("FAIL", "css", f"{name} → {css_status}")
            continue
        if "text/css" not in kind:
            report.add("WARN", "css-type", f"{name} has Content-Type {kind!r}")
        report.add("PASS", "css", f"{name} → 200, {len(css_body)} bytes")
        css_text += css_body.decode("utf-8", "replace")
    for class_name in args.css_class:
        if has_selector(css_text, class_name):
            report.add("PASS", "css-class", f".{class_name} is in the linked CSS")
        else:
            report.add("FAIL", "css-class", f".{class_name} is not in any linked stylesheet")

    build_id = read_build_id(args)
    if build_id:
        id_status, _, id_body, _, _ = get(urllib.parse.urljoin(base, "/BUILD_ID"), base, args.timeout)
        served = id_body.decode("utf-8", "replace").strip() if id_status == 200 else ""
        in_page = f'\\"b\\":\\"{build_id}\\"' in html or f'"b":"{build_id}"' in html
        if served == build_id or in_page:
            where = "/BUILD_ID" if served == build_id else "the page's flight data"
            report.add("PASS", "build-id", f"{where} matches {build_id}")
        else:
            found = served or "not served"
            report.add("FAIL", "build-id", f"expected build {build_id}; /BUILD_ID: {found}, and the page's flight data "
                       "does not name it. An older version is serving, or a cache is in front")

    missing = "/__next-on-workers-check-" + secrets.token_hex(4)
    miss_status, _, _, _, _ = get(urllib.parse.urljoin(base, missing), base, args.timeout)
    if miss_status == 404:
        report.add("PASS", "not-found", "unknown path → 404")
    elif miss_status >= 500:
        report.add("FAIL", "not-found", f"unknown path → {miss_status}; the Worker errors on a plain 404")
    else:
        report.add("FAIL", "not-found", f"unknown path → {miss_status}; something answers every path")

    for spec in args.path:
        path, expected = parse_path(spec, 200)
        follow = not 300 <= expected < 400
        path_status, _, _, _, _ = get(urllib.parse.urljoin(base, path), base, args.timeout, follow=follow)
        level = "PASS" if path_status == expected else "FAIL"
        report.add(level, "path", f"{path} → {path_status} (expected {expected})")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check a Next.js app on Cloudflare Workers (GET only).")
    parser.add_argument("url", help="page to check: https://host/[path], or http://127.0.0.1:<port>/[path] for a local preview")
    parser.add_argument("--expect-text", help="text the page must contain; pick text only a dynamic part renders")
    parser.add_argument("--css-class", action="append", default=[], help="a Tailwind class the page uses; repeatable")
    parser.add_argument("--build-id", help="the build ID this deploy should serve")
    parser.add_argument("--build-dir", help="project directory; reads .open-next/assets/BUILD_ID or .next/BUILD_ID")
    parser.add_argument("--path", action="append", default=[], help="extra path to check, /PATH or /PATH=STATUS; repeatable")
    parser.add_argument("--private", action="store_true", help="the app sits behind sign-in: expect a redirect or 401/403, not the page")
    parser.add_argument("--signin-host", help="with --private: the host sign-in redirects must go to")
    parser.add_argument("--timeout", type=float, default=15.0)
    args = parser.parse_args(argv)

    try:
        parts = urllib.parse.urlsplit(args.url)
        valid = parts.scheme in ("http", "https") and bool(parts.hostname)
        parts.port
    except ValueError:
        valid = False
    if not valid:
        print("usage error: url must be http(s)://host[:port][/path]", file=sys.stderr)
        return 2
    if parts.username or parts.password:
        print("usage error: do not put credentials in the URL", file=sys.stderr)
        return 2
    netloc = parts.hostname + (f":{parts.port}" if parts.port else "")
    base = f"{parts.scheme}://{netloc}/"
    page = urllib.parse.urlunsplit((parts.scheme, netloc, parts.path or "/", parts.query, ""))
    for spec in args.path:
        if not valid_path(parse_path(spec, 200)[0]):
            print(f"usage error: --path must start with a single / and stay on this host: {spec!r}", file=sys.stderr)
            return 2

    report = Report()
    try:
        if args.private:
            check_private(page, base, args, report)
        else:
            check_public(page, base, args, report)
    except FileNotFoundError as error:
        print(f"usage error: {error}", file=sys.stderr)
        return 2
    except NETWORK_ERRORS as error:
        report.add("FAIL", "unreachable", f"{display(base)}: {error}")
    report.print()
    return 1 if report.failed() else 0


if __name__ == "__main__":
    sys.exit(main())
