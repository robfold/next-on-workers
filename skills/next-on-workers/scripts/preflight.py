#!/usr/bin/env python3
"""Check a Next.js project before it is built and deployed to Cloudflare Workers.

Reads files only. Sends no network request and runs no build. Prints one line per
finding (FAIL, WARN, INFO) and a RESULT line. Never prints the value of an
environment variable, only its name.

Exit codes: 0 no FAIL, 1 at least one FAIL, 2 usage error.
"""

import argparse
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

SECRET_NAME = re.compile(
    r"SECRET|TOKEN|PASSWORD|PASSWD|PRIVATE_KEY|API_?KEY|ACCESS_KEY|CREDENTIAL|DATABASE_URL|\bDSN\b|_DSN$",
    re.IGNORECASE,
)
CONFIG_NAMES = ("wrangler.jsonc", "wrangler.json", "wrangler.toml")
NEXT_CONFIG_NAMES = ("next.config.ts", "next.config.mjs", "next.config.js", "next.config.cjs")
OPENNEXT_CONFIG_NAMES = ("open-next.config.ts", "open-next.config.mjs", "open-next.config.js")
PLAN_LIMIT_KIB = {"free": 3 * 1024, "paid": 10 * 1024}
MIN_COMPAT_DATE = "2024-09-23"
SOURCE_DIRS = ("app", "src", "pages")
SOURCE_SUFFIXES = (".ts", ".tsx", ".js", ".jsx", ".mjs")


class Report:
    def __init__(self):
        self.lines = []

    def add(self, level, code, message):
        self.lines.append((level, code, message))

    def count(self, level):
        return sum(1 for line in self.lines if line[0] == level)

    def print(self):
        for level, code, message in self.lines:
            print(f"{level} {code}: {message}")
        print(f"RESULT: {self.count('FAIL')} FAIL, {self.count('WARN')} WARN, {self.count('INFO')} INFO")


def strip_jsonc(text):
    """Remove // and /* */ comments outside strings, then trailing commas."""
    out, i, n = [], 0, len(text)
    in_string = False
    while i < n:
        ch = text[i]
        if in_string:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
        elif ch in "}]":
            j = len(out) - 1
            while j >= 0 and out[j].isspace():
                j -= 1
            if j >= 0 and out[j] == ",":
                del out[j]
            out.append(ch)
            i += 1
        elif text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end == -1 else end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def load_config(path):
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix == ".toml":
        try:
            import tomllib
        except ImportError:
            return None, "tomllib needs Python 3.11 or later"
        data = tomllib.loads(text)
    else:
        data = json.loads(strip_jsonc(text))
    if not isinstance(data, dict):
        raise ValueError("the top level is not an object")
    return data, None


def norm(path):
    """'./out/' -> 'out', '.open-next/assets' stays as is."""
    path = str(path or "")
    while path.startswith("./"):
        path = path[2:]
    return path.rstrip("/")


def first_existing(root, names):
    for name in names:
        candidate = root / name
        if candidate.is_file():
            return candidate
    return None


def read_text(path):
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def strip_js_comments(text):
    """Drop /* */ and // comments; good enough for config files without '//' inside strings."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"(?m)(^|[^:])//.*$", r"\1", text)


ENV_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_.-]*)\s*(?:=|:\s)\s*(.*)$")


def env_file_keys(path):
    """Key names only. Lines inside a multi-line quoted value are skipped, never parsed."""
    keys, open_quote = [], None
    for line in read_text(path).splitlines():
        if open_quote:
            if open_quote in line:
                open_quote = None
            continue
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = ENV_LINE.match(line)
        if not match:
            continue
        keys.append(match.group(1))
        value = match.group(2).strip()
        if value[:1] in ("'", '"', "`") and value.count(value[0]) == 1:
            open_quote = value[0]
    return keys


def git_tracked(root, pattern):
    if not (root / ".git").exists():
        return []
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "ls-files", "--", pattern],
            capture_output=True, text=True, timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    return [line for line in result.stdout.splitlines() if line]


def source_files(root):
    for name in SOURCE_DIRS:
        base = root / name
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if path.suffix in SOURCE_SUFFIXES and "node_modules" not in path.parts:
                yield path
    for name in ("middleware.ts", "middleware.js", "proxy.ts", "proxy.js"):
        if (root / name).is_file():
            yield root / name


def check_config(root, report):
    path = first_existing(root, CONFIG_NAMES)
    if path is None:
        report.add("FAIL", "no-config", "no wrangler.jsonc, wrangler.json, or wrangler.toml. "
                   "A deploy without one writes its own and can create an R2 bucket; write the file first.")
        return None
    try:
        config, problem = load_config(path)
    except (ValueError, OSError) as error:
        report.add("FAIL", "config-unreadable", f"{path.name} does not parse: {error}")
        return None
    if config is None:
        report.add("WARN", "config-skipped", f"{path.name} not checked: {problem}")
        return None
    report.add("INFO", "config", f"read {path.name}")
    return config


PLACEHOLDER = re.compile(r"<[^>]+>")


def check_placeholders(config, report):
    for key in ("name", "account_id", "compatibility_date"):
        value = str(config.get(key, ""))
        if PLACEHOLDER.search(value):
            report.add("FAIL", "placeholder", f"{key} is still the template placeholder {value!r}")
    compat = str(config.get("compatibility_date", ""))
    if compat and not PLACEHOLDER.search(compat) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", compat):
        report.add("FAIL", "compat-date", f"compatibility_date {compat!r} is not YYYY-MM-DD")


def check_static_export(config, report):
    assets = (config.get("assets") or {}).get("directory", "")
    if norm(assets) != "out":
        report.add("FAIL", "static-assets-dir", f"output: 'export' writes ./out, but assets.directory is {assets!r}")
    if config.get("main"):
        report.add("INFO", "static-main", "main is set; a static export needs no Worker script unless you add one")


def check_opennext(root, config, report, package, cache_components):
    main = config.get("main", "")
    if not main:
        report.add("FAIL", "no-main", "main is missing; OpenNext writes the Worker to .open-next/worker.js")
    elif norm(main) != ".open-next/worker.js":
        report.add("INFO", "custom-entry", f"main is {main!r}; a custom entry must import .open-next/worker.js")
    assets = (config.get("assets") or {}).get("directory", "")
    if norm(assets) != ".open-next/assets":
        report.add("FAIL", "assets-dir", f"assets.directory is {assets!r}; OpenNext writes .open-next/assets")
    flags = config.get("compatibility_flags") or []
    if "nodejs_compat" not in flags:
        report.add("FAIL", "nodejs-compat", "compatibility_flags lacks nodejs_compat; OpenNext needs it")
    compat = str(config.get("compatibility_date", ""))
    if not compat:
        report.add("FAIL", "compat-date", "compatibility_date is missing")
    elif not re.fullmatch(r"\d{4}-\d{2}-\d{2}", compat):
        pass
    elif compat < MIN_COMPAT_DATE:
        report.add("FAIL", "compat-date", f"compatibility_date {compat} is before {MIN_COMPAT_DATE}, which OpenNext needs")
    elif compat > date.today().isoformat():
        report.add("WARN", "compat-date", f"compatibility_date {compat} is in the future; Wrangler refuses it")
    deps = {**package.get("dependencies", {}), **package.get("devDependencies", {})}
    if "@opennextjs/cloudflare" not in deps:
        report.add("FAIL", "no-adapter", "package.json does not list @opennextjs/cloudflare")
    if "wrangler" not in deps:
        report.add("WARN", "no-wrangler", "package.json does not pin wrangler; npx would fetch whatever is latest")

    oconf_path = first_existing(root, OPENNEXT_CONFIG_NAMES)
    oconf = strip_js_comments(read_text(oconf_path)) if oconf_path else ""
    if not oconf_path:
        report.add("FAIL", "no-open-next-config", "open-next.config.ts is missing")
    if cache_components and oconf_path:
        if not re.search(r"incrementalCache\s*:", oconf):
            report.add("FAIL", "cache-components-no-cache", "cacheComponents is on and open-next.config sets no incrementalCache; "
                       "every page hung with a 500 in workerd this way. Use the static-assets cache or turn cacheComponents off")
        if re.search(r"enableCacheInterception\s*:\s*true", oconf):
            report.add("WARN", "cache-interception", "enableCacheInterception is on with cacheComponents; a page's dynamic part "
                       "never rendered this way. Turn it off unless no page has a dynamic part")
    buckets = {b.get("binding"): b.get("bucket_name") for b in config.get("r2_buckets") or []}
    kv = {k.get("binding") for k in config.get("kv_namespaces") or []}
    uses_r2 = "r2-incremental-cache" in oconf
    uses_kv = "kv-incremental-cache" in oconf
    if uses_r2 and "NEXT_INC_CACHE_R2_BUCKET" not in buckets:
        report.add("FAIL", "cache-binding", "open-next.config uses the R2 cache but no NEXT_INC_CACHE_R2_BUCKET binding exists")
    if uses_kv and "NEXT_INC_CACHE_KV" not in kv:
        report.add("FAIL", "cache-binding", "open-next.config uses the KV cache but no NEXT_INC_CACHE_KV binding exists")
    if "NEXT_INC_CACHE_R2_BUCKET" in buckets and not uses_r2:
        report.add("WARN", "unused-bucket", "NEXT_INC_CACHE_R2_BUCKET is bound but open-next.config does not use the R2 cache")
    if uses_r2:
        report.add("INFO", "cache-helper", "R2 cache: each deploy uploads a helper Worker, open-next-cache-populate, to fill the bucket")
    if "static-assets-incremental-cache" in oconf:
        report.add("INFO", "cache", "static-assets cache: prerendered pages only, no revalidation")
    name = config.get("name")
    for service in config.get("services") or []:
        if service.get("binding") == "WORKER_SELF_REFERENCE" and service.get("service") != name:
            report.add("FAIL", "self-reference", f"WORKER_SELF_REFERENCE points at {service.get('service')!r}, but the Worker is {name!r}")
    return buckets


def check_exposure_and_bindings(config, report, buckets):
    if not config.get("name"):
        report.add("FAIL", "no-name", "name is missing")
    if "account_id" not in config:
        report.add("WARN", "no-account-id", "account_id is not set; the deploy goes to whatever account the CLI is logged into")
    if "workers_dev" not in config and config.get("routes"):
        report.add("INFO", "workers-dev-inferred", "workers_dev is not set; with routes present Wrangler treats it as off. Set it explicitly")
    elif "workers_dev" not in config:
        report.add("WARN", "workers-dev-default", "workers_dev is not set; it defaults to on, a public *.workers.dev URL")
    elif config["workers_dev"]:
        report.add("INFO", "workers-dev", "workers_dev is on: the app is public at its *.workers.dev URL unless Access covers it")
    if "preview_urls" not in config:
        report.add("WARN", "preview-urls-default", "preview_urls is not set; it follows workers_dev, so every version can get a public URL")
    for route in config.get("routes") or []:
        pattern = route if isinstance(route, str) else route.get("pattern")
        kind = "custom domain" if isinstance(route, dict) and route.get("custom_domain") else "route"
        report.add("INFO", "route", f"{kind}: {pattern}")
    for binding, bucket in buckets.items():
        report.add("WARN", "new-resource", f"R2 bucket {bucket!r} ({binding}) must exist before deploy; creating it is a new resource in the account")
    if config.get("images"):
        report.add("WARN", "images-binding", "Images binding: image optimization can be billed; keep it only if the app uses next/image optimization")
    for key in (config.get("vars") or {}):
        if SECRET_NAME.search(key):
            report.add("FAIL", "secret-in-vars", f"vars.{key} looks like a secret; vars are plain text, use a Worker secret")


def check_env_files(root, report, static_export=False):
    for path in sorted(root.glob(".env*")):
        if not path.is_file() or path.name.endswith((".example", ".sample", ".template")):
            continue
        keys = env_file_keys(path)
        report.add("WARN", "env-file-bundled", f"{path.name} ({len(keys)} keys): a local build copies these values into the Worker bundle")
        for key in keys:
            if SECRET_NAME.search(key) and not key.startswith("NEXT_PUBLIC_"):
                report.add("FAIL", "secret-in-env-file", f"{path.name}: {key} looks like a secret and would ship inside the Worker; use a Worker secret")
    for tracked in git_tracked(root, ".dev.vars*"):
        if not tracked.endswith(".example"):
            report.add("FAIL", "dev-vars-tracked", f"{tracked} is committed; it holds local values and belongs in .gitignore")
    if static_export:
        return
    ignore = read_text(root / ".gitignore")
    if ".open-next" not in ignore:
        report.add("WARN", "gitignore", ".gitignore does not list .open-next")
    if ".dev.vars" not in ignore:
        report.add("WARN", "gitignore", ".gitignore does not list .dev.vars")


def check_next(root, report, package):
    config_path = first_existing(root, NEXT_CONFIG_NAMES)
    text = strip_js_comments(read_text(config_path)) if config_path else ""
    static_export = bool(re.search(r"output\s*:\s*['\"]export['\"]", text))
    cache_components = bool(re.search(r"cacheComponents\s*:\s*true", text))
    if cache_components:
        report.add("WARN", "cache-components", "cacheComponents is on; Next.js documents it for the Node.js runtime. "
                   "Keep it only if every route passes in preview")
    for path in source_files(root):
        if re.search(r"export\s+const\s+runtime\s*=\s*['\"]edge['\"]", read_text(path)):
            report.add("FAIL", "edge-runtime", f"{path.relative_to(root)} exports runtime = 'edge'; OpenNext runs the Node.js runtime, remove it")
    deps = {**package.get("dependencies", {}), **package.get("devDependencies", {})}
    if "@cloudflare/next-on-pages" in deps:
        report.add("FAIL", "next-on-pages", "@cloudflare/next-on-pages is the Pages adapter; remove it when moving to OpenNext")
    if "tailwindcss" not in deps:
        report.add("WARN", "no-tailwind", "package.json does not list tailwindcss")
        return static_export, cache_components
    postcss = "".join(read_text(p) for p in [*root.glob("postcss.config.*"), *root.glob(".postcssrc*")])
    postcss += json.dumps(package.get("postcss", ""))
    v3 = str(deps.get("tailwindcss", "")).lstrip("^~>=v ").startswith("3")
    v3_plugin = bool(re.search(r"""(['"]?)tailwindcss\1\s*:|require\(\s*['"]tailwindcss['"]\s*\)""", postcss))
    wired = "@tailwindcss/postcss" in postcss or "@tailwindcss/turbopack" in text or (v3 and v3_plugin)
    if not wired:
        report.add("FAIL", "tailwind-not-wired", "tailwindcss is installed but nothing runs it: no @tailwindcss/postcss in the "
                   "PostCSS config, no @tailwindcss/turbopack loader in next.config" + (", no tailwindcss PostCSS plugin" if v3 else ""))
    entry = r"@tailwind\s+(base|components|utilities)" if v3 else r"@import\s+['\"]tailwindcss['\"]"
    css_import = any(
        re.search(entry, read_text(p))
        for base in SOURCE_DIRS if (root / base).is_dir()
        for p in (root / base).rglob("*.css")
    )
    if not css_import:
        wanted = "@tailwind directives" if v3 else '@import "tailwindcss"'
        report.add("WARN", "tailwind-import", f"no CSS file under app/, src/, or pages/ has {wanted}")
    return static_export, cache_components


def check_build_output(root, report):
    env_module = root / ".open-next" / "cloudflare" / "next-env.mjs"
    if not env_module.is_file():
        return
    keys = sorted(set(re.findall(r'"([A-Za-z_][A-Za-z0-9_]*)"\s*:', read_text(env_module))))
    if keys:
        report.add("WARN", "bundled-env", f".open-next/cloudflare/next-env.mjs carries {len(keys)} env keys into the Worker: {', '.join(keys)}")
    for key in keys:
        if SECRET_NAME.search(key) and not key.startswith("NEXT_PUBLIC_"):
            report.add("FAIL", "secret-in-bundle", f"the built Worker contains {key}; delete the env file entry, rebuild, and use a Worker secret")


def check_dry_run(log_path, plan, report):
    text = re.sub(r"\x1b\[[0-9;]*m", "", read_text(Path(log_path)))
    match = re.search(r"Total Upload:\s*([\d.]+)\s*KiB\s*/\s*gzip:\s*([\d.]+)\s*KiB", text)
    if not match:
        report.add("FAIL", "dry-run-log", f"no 'Total Upload: … / gzip: …' line in {log_path}")
        return
    gzip_kib = float(match.group(2))
    limits = [plan] if plan else ["free", "paid"]
    for name in limits:
        limit = PLAN_LIMIT_KIB[name]
        share = gzip_kib / limit
        if share > 1:
            level = "FAIL" if (plan or name == "paid") else "WARN"
            report.add(level, "bundle-size", f"gzip {gzip_kib:.0f} KiB is over the Workers {name.title()} limit of {limit} KiB")
        elif share > 0.8:
            report.add("WARN", "bundle-size", f"gzip {gzip_kib:.0f} KiB is {share:.0%} of the Workers {name.title()} limit")
        else:
            report.add("INFO", "bundle-size", f"gzip {gzip_kib:.0f} KiB is {share:.0%} of the Workers {name.title()} limit")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check a Next.js project before deploying it to Cloudflare Workers.")
    parser.add_argument("project", help="project directory (where package.json is)")
    parser.add_argument("--plan", choices=sorted(PLAN_LIMIT_KIB), help="Workers plan, for the bundle-size limit")
    parser.add_argument("--dry-run-log", help="saved output of `wrangler deploy --dry-run`")
    args = parser.parse_args(argv)

    root = Path(args.project).resolve()
    package_path = root / "package.json"
    if not package_path.is_file():
        print(f"usage error: {package_path} not found", file=sys.stderr)
        return 2
    try:
        package = json.loads(package_path.read_text(encoding="utf-8"))
    except ValueError as error:
        print(f"usage error: package.json does not parse: {error}", file=sys.stderr)
        return 2
    if "next" not in {**package.get("dependencies", {}), **package.get("devDependencies", {})}:
        print("usage error: package.json does not list next", file=sys.stderr)
        return 2

    report = Report()
    static_export, cache_components = check_next(root, report, package)
    config = check_config(root, report)
    if config is not None:
        if static_export:
            report.add("INFO", "mode", "static export (output: 'export'): Worker static assets, no OpenNext")
            if cache_components:
                report.add("FAIL", "export-cache-components", "output: 'export' with cacheComponents on fails at build "
                           "('PPR cannot be enabled in export mode'); turn cacheComponents off")
            check_placeholders(config, report)
            check_static_export(config, report)
            buckets = {}
        else:
            report.add("INFO", "mode", "OpenNext")
            check_placeholders(config, report)
            buckets = check_opennext(root, config, report, package, cache_components)
        check_exposure_and_bindings(config, report, buckets)
    check_env_files(root, report, static_export)
    check_build_output(root, report)
    if args.dry_run_log:
        check_dry_run(args.dry_run_log, args.plan, report)
    report.print()
    return 1 if report.count("FAIL") else 0


if __name__ == "__main__":
    sys.exit(main())
