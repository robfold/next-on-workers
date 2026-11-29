from pathlib import Path
import http.server
import json
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
import importlib.util


ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "skills" / "next-on-workers"
SKILL = SKILL_DIR / "SKILL.md"
SKILL_KO = SKILL_DIR / "SKILL.ko.md"
REFS = SKILL_DIR / "references"
SETUP = REFS / "setup.md"
RUNTIME = REFS / "runtime.md"
EXPOSURE = REFS / "exposure.md"
DEPLOY = REFS / "deploy.md"
SOURCES = REFS / "sources.md"
SOURCES_KO = REFS / "sources.ko.md"
PREFLIGHT = SKILL_DIR / "scripts" / "preflight.py"
CHECK_LIVE = SKILL_DIR / "scripts" / "check_live.py"
WRANGLER_TEMPLATE = SKILL_DIR / "assets" / "wrangler.jsonc"
OPENNEXT_TEMPLATE = SKILL_DIR / "assets" / "open-next.config.ts"
OPENAI_YAML = SKILL_DIR / "agents" / "openai.yaml"
README = ROOT / "README.md"
README_KO = ROOT / "README.ko.md"
LICENSE = ROOT / "LICENSE"
PLUGIN = ROOT / ".claude-plugin" / "plugin.json"
MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"


def read(path):
    return path.read_text(encoding="utf-8")


def headings(text, level):
    return re.findall(rf"(?m)^{'#' * level} \S", text)


def section(text, title):
    match = re.search(rf"(?ms)^## {re.escape(title)}\n(.*?)(?=^## |\Z)", text)
    return match.group(1) if match else ""


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(script, *args):
    return subprocess.run(
        [sys.executable, "-I", str(script), *map(str, args)],
        capture_output=True, text=True, timeout=60,
    )


class SkillShapeTest(unittest.TestCase):
    def test_frontmatter_is_discoverable(self):
        text = read(SKILL)
        front = re.match(r"^---\n(.*?)\n---", text, re.S)
        self.assertIsNotNone(front)
        self.assertRegex(front.group(1), r"(?m)^name: next-on-workers$")
        self.assertRegex(front.group(1), r"(?m)^description: \S.+Use when .+")
        self.assertIn("Korean triggers", front.group(1))
        self.assertNotIn("TODO", text)
        try:
            import yaml
        except ImportError:
            return
        data = yaml.safe_load(front.group(1))
        self.assertEqual(data["name"], "next-on-workers")

    def test_shape_matches_the_house_style(self):
        text = read(SKILL)
        self.assertIn("Publishing Next.js to Workers without this skill fails in three ways:", text)
        self.assertEqual(
            re.findall(r"(?m)^## .+$", text),
            ["## Steps", "## Rules that hold at every size", "## Sources"],
        )
        steps = re.findall(r"(?m)^### (\d)\. ", text)
        self.assertEqual(steps, [str(n) for n in range(1, 9)])
        self.assertEqual(text.count("Gate:"), 8)

    def test_steps_name_the_checks(self):
        text = read(SKILL)
        for phrase in (
            "npx wrangler whoami",
            "account_id",
            "Run `migrate` only if the user agrees to the bucket it creates",
            "interception off",
            "scripts/preflight.py",
            "npx opennextjs-cloudflare preview",
            "scripts/check_live.py",
            "--dry-run",
            "Stop only the server you started.",
            "`workers_dev` and `preview_urls` false",
            "npx opennextjs-cloudflare deploy",
            "free of spaces",
            "npx wrangler deployments status",
            "--private",
            "Read it back to the user, with what was not checked.",
        ):
            self.assertIn(phrase, text)

    def test_rules_cover_the_false_exits(self):
        rules = section(read(SKILL), "Rules that hold at every size")
        for phrase in (
            "**Preview before every first deploy and every upgrade**",
            "**No new resource without a yes.**",
            "**The account is checked, not assumed.**",
            "**Secrets stay out of `.env*` files and `vars`.**",
            "**A status code is not a live check.**",
            "**One commit, one deploy.**",
            "**Deploy inside the user's permission rules.**",
        ):
            self.assertIn(phrase, rules)

    def test_references_hold_the_depth(self):
        expectations = {
            SETUP: (
                "create-next-app",
                "`cacheComponents: true`",
                "@tailwindcss/turbopack",
                "@tailwindcss/postcss",
                "**Created in the account the CLI is logged into**",
                "global_fetch_strictly_public",
                'export const runtime = "edge"',
                "output: \"export\"",
            ),
            RUNTIME: (
                "had hung",
                "| on | none (`defineCloudflareConfig()`) | **500**",
                "enableCacheInterception: true",
                "open-next-cache-populate",
                ".open-next/cloudflare/next-env.mjs",
                "--keep-vars",
                "Cannot perform I/O on behalf of a different request",
                "3 MB gzip on Workers Free and 10 MB on Workers Paid",
                "public/_headers",
            ),
            EXPOSURE: (
                "`true`, unless the config has `routes`",
                "same as `workers_dev`",
                "custom_domain",
                "CNAME",
                "permission grant",
                "--private",
            ),
            DEPLOY: (
                "git status --porcelain",
                "Current Version ID",
                "npx wrangler deployments status",
                "npx wrangler rollback",
                "Wrangler 4.162",
                "## Deploy",
            ),
        }
        for path, phrases in expectations.items():
            text = read(path)
            for phrase in phrases:
                self.assertIn(phrase, text, f"{path.name}: {phrase}")

    def test_relative_links_resolve(self):
        files = [SKILL, SKILL_KO, *sorted(REFS.glob("*.md")), README, README_KO]
        for path in files:
            for target in re.findall(r"\]\(([^)\s]+)\)", read(path)):
                if target.startswith(("http://", "https://", "#")):
                    continue
                target = target.split("#", 1)[0]
                self.assertTrue((path.parent / target).exists(), f"{path.name}: {target}")

    def test_korean_skill_mirrors_the_english(self):
        english, korean = read(SKILL), read(SKILL_KO)
        self.assertFalse(korean.startswith("---"))
        self.assertTrue(korean.startswith("# Next on Workers (한국어)\n"))
        self.assertIn("에이전트가 읽는 정본은 [SKILL.md](SKILL.md)다.", korean)
        for level in (2, 3):
            self.assertEqual(len(headings(english, level)), len(headings(korean, level)), level)
        self.assertEqual(english.count("Gate:"), korean.count("관문:"))
        self.assertEqual(english.count("**"), korean.count("**"))

    def test_korean_sources_mirror_the_english(self):
        english, korean = read(SOURCES), read(SOURCES_KO)
        for level in (2, 3):
            self.assertEqual(len(headings(english, level)), len(headings(korean, level)), level)
        self.assertEqual(english.count("\n| "), korean.count("\n| "))

    def test_sources_name_versions_and_what_was_not_run(self):
        text = read(SOURCES)
        practice = section(text, "Practice")
        self.assertIn("| Rule | What happened |", practice)
        self.assertIn("| Rule | Reason |", practice)
        for phrase in ("Next.js 16.4.6", "1.20.19", "Wrangler 4.169.1", "not from a deployed Worker"):
            self.assertIn(phrase, practice)
        reading = section(text, "Reading")
        for phrase in ("opennextjs/docs", "a87a6dd", "developers.cloudflare.com", "Next.js 16.4.6 docs"):
            self.assertIn(phrase, reading)
        self.assertIn("Not run for this release:", reading)

    def test_ui_metadata_invokes_the_skill(self):
        text = read(OPENAI_YAML)
        self.assertIn('display_name: "Next on Workers"', text)
        self.assertIn("$next-on-workers", text)

    def test_skill_stays_small(self):
        words = re.findall(r"\S+", read(SKILL))
        self.assertLessEqual(len(words), 900)


class TemplateTest(unittest.TestCase):
    def test_wrangler_template_is_closed_by_default(self):
        preflight = load_module(PREFLIGHT, "preflight_tpl")
        config = json.loads(preflight.strip_jsonc(read(WRANGLER_TEMPLATE)))
        self.assertEqual(config["main"], ".open-next/worker.js")
        self.assertEqual(config["assets"]["directory"], ".open-next/assets")
        self.assertIn("nodejs_compat", config["compatibility_flags"])
        self.assertIs(config["workers_dev"], False)
        self.assertIs(config["preview_urls"], False)
        self.assertIn("account_id", config)
        for key in ("r2_buckets", "images", "routes"):
            self.assertNotIn(key, config)

    def test_cache_template_uses_static_assets_without_interception(self):
        text = read(OPENNEXT_TEMPLATE)
        self.assertIn("static-assets-incremental-cache", text)
        self.assertIn("incrementalCache: staticAssetsIncrementalCache", text)
        self.assertIn("enableCacheInterception: false", text)
        self.assertNotIn("enableCacheInterception: true", text)


def write_project(root, *, config=None, next_config=None, open_next=None, files=None, package=None):
    root = Path(root)
    pkg = package or {
        "dependencies": {"next": "16.4.6", "@opennextjs/cloudflare": "1.20.19"},
        "devDependencies": {"wrangler": "4.169.1", "tailwindcss": "4.3.3", "@tailwindcss/turbopack": "4.3.3"},
    }
    (root / "package.json").write_text(json.dumps(pkg), encoding="utf-8")
    (root / "next.config.ts").write_text(next_config if next_config is not None else (
        'const nextConfig = { turbopack: { rules: { "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" } } } };\n'
        "export default nextConfig;\n"), encoding="utf-8")
    (root / "open-next.config.ts").write_text(open_next if open_next is not None else read(OPENNEXT_TEMPLATE), encoding="utf-8")
    if config is None:
        config = read(WRANGLER_TEMPLATE).replace("<worker-name>", "demo").replace(
            "<account-id>", "0" * 32).replace("<YYYY-MM-DD>", "2026-11-01")
    (root / "wrangler.jsonc").write_text(config, encoding="utf-8")
    (root / "src" / "app").mkdir(parents=True, exist_ok=True)
    (root / "src" / "app" / "globals.css").write_text('@import "tailwindcss";\n', encoding="utf-8")
    (root / ".gitignore").write_text(".open-next\n.wrangler\n.dev.vars*\n", encoding="utf-8")
    for name, content in (files or {}).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return root


def codes(output, level):
    return set(re.findall(rf"(?m)^{level} ([a-z0-9-]+):", output))


class PreflightTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def preflight(self, *extra):
        return run(PREFLIGHT, self.root, *extra)

    def test_template_project_passes(self):
        write_project(self.root)
        result = self.preflight()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(codes(result.stdout, "FAIL"), set())
        self.assertIn("RESULT: 0 FAIL", result.stdout)

    def test_missing_config_fails(self):
        write_project(self.root)
        (self.root / "wrangler.jsonc").unlink()
        result = self.preflight()
        self.assertEqual(result.returncode, 1)
        self.assertIn("no-config", codes(result.stdout, "FAIL"))

    def test_migrate_style_config_warns_about_exposure_and_resources(self):
        config = """{
          "main": ".open-next/worker.js", "name": "app", "compatibility_date": "2026-11-01",
          "compatibility_flags": ["nodejs_compat"],
          "assets": {"directory": ".open-next/assets", "binding": "ASSETS"},
          "services": [{"binding": "WORKER_SELF_REFERENCE", "service": "app"}],
          // Use R2 incremental cache
          "r2_buckets": [{"binding": "NEXT_INC_CACHE_R2_BUCKET", "bucket_name": "app-opennext-cache"}],
          "images": {"binding": "IMAGES"},
        }"""
        r2 = ('import { defineCloudflareConfig } from "@opennextjs/cloudflare";\n'
              'import r2IncrementalCache from "@opennextjs/cloudflare/overrides/incremental-cache/r2-incremental-cache";\n'
              "export default defineCloudflareConfig({ incrementalCache: r2IncrementalCache });\n")
        write_project(self.root, config=config, open_next=r2)
        result = self.preflight()
        self.assertEqual(result.returncode, 0, result.stdout)
        warns = codes(result.stdout, "WARN")
        for code in ("no-account-id", "workers-dev-default", "preview-urls-default", "new-resource", "images-binding"):
            self.assertIn(code, warns)
        self.assertIn("cache-helper", codes(result.stdout, "INFO"))

    def test_cache_components_without_cache_fails(self):
        write_project(
            self.root,
            next_config="export default { cacheComponents: true, partialPrefetching: true,"
                        ' turbopack: { rules: { "*.css": { loaders: ["@tailwindcss/turbopack"] } } } };\n',
            open_next='import { defineCloudflareConfig } from "@opennextjs/cloudflare";\n'
                      "// incrementalCache: r2IncrementalCache\nexport default defineCloudflareConfig();\n",
        )
        result = self.preflight()
        self.assertEqual(result.returncode, 1)
        self.assertIn("cache-components-no-cache", codes(result.stdout, "FAIL"))

    def test_cache_interception_with_cache_components_warns(self):
        write_project(
            self.root,
            next_config='export default { cacheComponents: true, turbopack: { rules: { "*.css": { loaders: ["@tailwindcss/turbopack"] } } } };\n',
            open_next=read(OPENNEXT_TEMPLATE).replace("enableCacheInterception: false", "enableCacheInterception: true"),
        )
        result = self.preflight()
        self.assertIn("cache-interception", codes(result.stdout, "WARN"))
        self.assertIn("cache-components", codes(result.stdout, "WARN"))

    def test_comment_about_cache_components_is_not_the_flag(self):
        write_project(
            self.root,
            next_config='// cacheComponents: true stalled requests, so it stays off\n'
                        'export default { turbopack: { rules: { "*.css": { loaders: ["@tailwindcss/turbopack"] } } } };\n',
        )
        result = self.preflight()
        self.assertNotIn("cache-components", codes(result.stdout, "WARN"))

    def test_env_files_are_listed_and_secrets_fail_without_printing_values(self):
        write_project(self.root, files={
            ".env.local": "STRIPE_SECRET_KEY=sk_live_canary_value\nNEXT_PUBLIC_SITE_NAME=demo\n",
            ".env.example": "STRIPE_SECRET_KEY=\n",
        })
        result = self.preflight()
        self.assertEqual(result.returncode, 1)
        self.assertIn("secret-in-env-file", codes(result.stdout, "FAIL"))
        self.assertIn("env-file-bundled", codes(result.stdout, "WARN"))
        self.assertNotIn("sk_live_canary_value", result.stdout)
        self.assertNotIn(".env.example", result.stdout)
        self.assertEqual(result.stdout.count("secret-in-env-file"), 1)

    def test_public_env_names_do_not_fail(self):
        write_project(self.root, files={".env": "NEXT_PUBLIC_MAPS_API_KEY=public\n"})
        result = self.preflight()
        self.assertNotIn("secret-in-env-file", codes(result.stdout, "FAIL"))

    def test_bundled_secret_key_fails_and_value_stays_hidden(self):
        write_project(self.root, files={
            ".open-next/cloudflare/next-env.mjs":
                'export const production = {"DATABASE_URL":"postgres://canary","NEXT_PUBLIC_X":"1"};\n',
        })
        result = self.preflight()
        self.assertEqual(result.returncode, 1)
        self.assertIn("secret-in-bundle", codes(result.stdout, "FAIL"))
        self.assertIn("DATABASE_URL", result.stdout)
        self.assertNotIn("postgres://canary", result.stdout)

    def test_secret_in_vars_fails(self):
        config = read(WRANGLER_TEMPLATE).replace("<worker-name>", "demo").replace(
            "<account-id>", "0" * 32).replace("<YYYY-MM-DD>", "2026-11-01").replace(
            '"observability": { "enabled": true }', '"observability": { "enabled": true }, "vars": { "API_TOKEN": "x" }')
        write_project(self.root, config=config)
        self.assertIn("secret-in-vars", codes(self.preflight().stdout, "FAIL"))

    def test_edge_runtime_fails(self):
        write_project(self.root, files={"src/app/api/x/route.ts": 'export const runtime = "edge";\n'})
        result = self.preflight()
        self.assertIn("edge-runtime", codes(result.stdout, "FAIL"))

    def test_tailwind_installed_but_not_wired_fails(self):
        write_project(self.root, next_config="export default {};\n")
        self.assertIn("tailwind-not-wired", codes(self.preflight().stdout, "FAIL"))

    def test_postcss_wiring_counts(self):
        write_project(
            self.root,
            next_config="export default {};\n",
            package={"dependencies": {"next": "16.4.6", "@opennextjs/cloudflare": "1.20.19"},
                     "devDependencies": {"wrangler": "4.169.1", "tailwindcss": "4.3.5", "@tailwindcss/postcss": "4.3.5"}},
            files={"postcss.config.mjs": 'export default { plugins: { "@tailwindcss/postcss": {} } };\n'},
        )
        self.assertNotIn("tailwind-not-wired", codes(self.preflight().stdout, "FAIL"))

    def test_self_reference_and_cache_binding_mismatch_fail(self):
        config = """{
          "main": "./.open-next/worker.js", "name": "app", "account_id": "x", "compatibility_date": "2026-11-01",
          "compatibility_flags": ["nodejs_compat"], "workers_dev": false, "preview_urls": false,
          "assets": {"directory": "./.open-next/assets/"},
          "services": [{"binding": "WORKER_SELF_REFERENCE", "service": "other"}]
        }"""
        r2 = ('import r2IncrementalCache from "@opennextjs/cloudflare/overrides/incremental-cache/r2-incremental-cache";\n'
              "export default defineCloudflareConfig({ incrementalCache: r2IncrementalCache });\n")
        write_project(self.root, config=config, open_next=r2)
        fails = codes(self.preflight().stdout, "FAIL")
        self.assertIn("self-reference", fails)
        self.assertIn("cache-binding", fails)
        self.assertNotIn("assets-dir", fails)

    def test_static_export_checks_out_dir(self):
        config = '{"name": "demo", "account_id": "x", "compatibility_date": "2026-11-01", "assets": {"directory": "./dist"}, "workers_dev": false, "preview_urls": false}'
        write_project(self.root, config=config,
                      next_config='export default { output: "export", turbopack: { rules: { "*.css": { loaders: ["@tailwindcss/turbopack"] } } } };\n')
        result = self.preflight()
        self.assertIn("static-assets-dir", codes(result.stdout, "FAIL"))
        self.assertNotIn("no-main", codes(result.stdout, "FAIL"))

    def test_dry_run_size_against_the_plan(self):
        write_project(self.root)
        log = self.root / "dry.log"
        log.write_text("Total Upload: 16000.00 KiB / gzip: 3500.00 KiB\n", encoding="utf-8")
        self.assertIn("bundle-size", codes(self.preflight("--dry-run-log", log, "--plan", "free").stdout, "FAIL"))
        both = self.preflight("--dry-run-log", log).stdout
        self.assertIn("bundle-size", codes(both, "WARN"))
        self.assertNotIn("bundle-size", codes(both, "FAIL"))
        log.write_text("no size here\n", encoding="utf-8")
        self.assertIn("dry-run-log", codes(self.preflight("--dry-run-log", log).stdout, "FAIL"))

    def test_tailwind_v3_postcss_plugin_counts(self):
        write_project(
            self.root,
            next_config="module.exports = {};\n",
            package={"dependencies": {"next": "15.5.0", "@opennextjs/cloudflare": "1.20.19"},
                     "devDependencies": {"wrangler": "4.169.1", "tailwindcss": "^3.4.17", "autoprefixer": "10"}},
            files={"postcss.config.js": "module.exports = { plugins: { tailwindcss: {}, autoprefixer: {} } };\n",
                   "src/app/globals.css": "@tailwind base;\n@tailwind components;\n@tailwind utilities;\n"},
        )
        result = self.preflight()
        self.assertNotIn("tailwind-not-wired", codes(result.stdout, "FAIL"))
        self.assertNotIn("tailwind-import", codes(result.stdout, "WARN"))

    def test_unfilled_template_fails(self):
        write_project(self.root, config=read(WRANGLER_TEMPLATE))
        self.assertIn("placeholder", codes(self.preflight().stdout, "FAIL"))

    def test_colon_env_lines_and_multiline_values_never_print_values(self):
        write_project(self.root, files={".env.production": (
            "API_TOKEN: sk-live=abc123\n"
            'GOOGLE_KEY_JSON="{\n  \\"private_key\\": \\"MIIEvQIBADANBgkq==\n}"\n'
            "PLAIN=1\n")})
        result = self.preflight()
        self.assertIn("secret-in-env-file", codes(result.stdout, "FAIL"))
        for value in ("sk-live", "abc123", "MIIEvQ"):
            self.assertNotIn(value, result.stdout)
        self.assertIn(".env.production (3 keys)", result.stdout)

    def test_routes_without_workers_dev_is_not_called_public(self):
        config = read(WRANGLER_TEMPLATE).replace("<worker-name>", "demo").replace(
            "<account-id>", "0" * 32).replace("<YYYY-MM-DD>", "2026-11-01").replace(
            '"workers_dev": false,', '').replace(
            '"observability": { "enabled": true }',
            '"observability": { "enabled": true }, "routes": [{ "pattern": "app.example.com", "custom_domain": true }]')
        write_project(self.root, config=config)
        result = self.preflight()
        self.assertNotIn("workers-dev-default", codes(result.stdout, "WARN"))
        self.assertIn("workers-dev-inferred", codes(result.stdout, "INFO"))

    def test_config_parsing_edges(self):
        preflight = load_module(PREFLIGHT, "preflight_edges")
        self.assertEqual(json.loads(preflight.strip_jsonc('{"a": "x, }", "b": [1,],}')), {"a": "x, }", "b": [1]})
        write_project(self.root, config="\ufeff" + read(WRANGLER_TEMPLATE).replace("<worker-name>", "demo").replace(
            "<account-id>", "0" * 32).replace("<YYYY-MM-DD>", "2026-11-01"))
        self.assertNotIn("config-unreadable", codes(self.preflight().stdout, "FAIL"))
        (self.root / "wrangler.jsonc").write_text("[]", encoding="utf-8")
        result = self.preflight()
        self.assertIn("config-unreadable", codes(result.stdout, "FAIL"))
        self.assertNotIn("Traceback", result.stderr)

    def test_static_export_with_cache_components_fails(self):
        config = ('{"name": "demo", "account_id": "x", "compatibility_date": "2026-11-01",'
                  ' "assets": {"directory": "./out"}, "workers_dev": false, "preview_urls": false}')
        write_project(self.root, config=config, next_config=(
            'export default { output: "export", cacheComponents: true,'
            ' turbopack: { rules: { "*.css": { loaders: ["@tailwindcss/turbopack"] } } } };\n'))
        fails = codes(self.preflight().stdout, "FAIL")
        self.assertIn("export-cache-components", fails)
        self.assertNotIn("static-assets-dir", fails)

    def test_dry_run_log_with_colour_codes(self):
        write_project(self.root)
        log = self.root / "dry.log"
        log.write_text("\x1b[1mTotal Upload: \x1b[0m4812.52 KiB / gzip: 1025.13 KiB\n", encoding="utf-8")
        result = self.preflight("--dry-run-log", log, "--plan", "free")
        self.assertIn("bundle-size", codes(result.stdout, "INFO"))

    def test_usage_errors(self):
        self.assertEqual(run(PREFLIGHT, self.root).returncode, 2)
        (self.root / "package.json").write_text('{"dependencies": {}}', encoding="utf-8")
        self.assertEqual(run(PREFLIGHT, self.root).returncode, 2)


class FakeSite(http.server.BaseHTTPRequestHandler):
    build_id = "BID123"
    catch_all = False
    private = False
    redirect_off_host = False
    serve_build_id_file = True

    def log_message(self, *args):
        pass

    def send(self, status, body, kind="text/html; charset=utf-8", headers=None):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        cls = type(self)
        self.path = urllib.parse.urlsplit(self.path).path
        if cls.private:
            return self.send(302, "", headers={"Location": "https://login.example.invalid/sign-in"})
        if cls.redirect_off_host and self.path == "/":
            return self.send(302, "", headers={"Location": "http://other.example.invalid/"})
        if self.path == "/":
            html = ('<html><head><link rel="stylesheet" href="/_next/static/chunks/a.css" data-precedence="next"/>'
                    '<link rel="stylesheet" href="https://cdn.example.invalid/x.css"/></head>'
                    '<body class="bg-zinc-50">Hello <!-- -->2026'
                    f'<script>self.__next_f.push([1,"{{\\"b\\":\\"{cls.build_id}\\"}}"])</script></body></html>')
            return self.send(200, html)
        if self.path == "/_next/static/chunks/a.css":
            css = ".bg-zinc-50{background:#fafafa}@media (width>=48rem){.md\\:flex{display:flex}}.w-1\\/2{width:50%}"
            return self.send(200, css, "text/css; charset=utf-8")
        if self.path == "/BUILD_ID" and cls.serve_build_id_file:
            return self.send(200, cls.build_id + "\n", "text/plain")
        if self.path == "/old":
            return self.send(301, "", headers={"Location": "/api/ok"})
        if self.path == "/api/ok":
            return self.send(200, "{}", "application/json")
        if cls.catch_all:
            return self.send(200, "<html>anything</html>")
        return self.send(404, "not found")


class CheckLiveTest(unittest.TestCase):
    def serve(self, **flags):
        handler = type("Site", (FakeSite,), flags)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}"

    def test_matching_build_passes(self):
        url = self.serve()
        result = run(CHECK_LIVE, url, "--build-id", "BID123", "--css-class", "bg-zinc-50",
                     "--css-class", "md:flex", "--css-class", "w-1/2", "--expect-text", "Hello <!-- -->2026",
                     "--path", "/api/ok", "--path", "/nope=404")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(codes(result.stdout, "FAIL"), set())
        self.assertIn("css-skipped", result.stdout)
        self.assertIn("PASS not-found", result.stdout)

    def test_build_dir_reads_the_build_id(self):
        url = self.serve()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / ".open-next" / "assets"
            target.mkdir(parents=True)
            (target / "BUILD_ID").write_text("BID123", encoding="utf-8")
            self.assertEqual(run(CHECK_LIVE, url, "--build-dir", tmp).returncode, 0)
            (target / "BUILD_ID").write_text("NEWER", encoding="utf-8")
            result = run(CHECK_LIVE, url, "--build-dir", tmp)
            self.assertEqual(result.returncode, 1)
            self.assertIn("FAIL build-id", result.stdout)

    def test_flight_data_counts_when_build_id_file_is_missing(self):
        url = self.serve()
        module = load_module(CHECK_LIVE, "check_live_mod")
        html = '<script>self.__next_f.push([1,"{\\"b\\":\\"XYZ\\"}"])</script>'
        self.assertIn('\\"b\\":\\"XYZ\\"', html)
        self.assertTrue(module.has_selector(".a\\:b{x}", "a:b"))
        self.assertEqual(run(CHECK_LIVE, url, "--build-id", "BID123").returncode, 0)

    def test_wrong_build_missing_class_and_text_fail(self):
        url = self.serve()
        result = run(CHECK_LIVE, url, "--build-id", "OTHER", "--css-class", "no-such-class",
                     "--expect-text", "dynamic part", "--path", "/api/ok=500")
        self.assertEqual(result.returncode, 1)
        fails = codes(result.stdout, "FAIL")
        self.assertEqual(fails, {"build-id", "css-class", "text", "path"})

    def test_catch_all_fails_the_404_check(self):
        url = self.serve(catch_all=True)
        result = run(CHECK_LIVE, url)
        self.assertIn("not-found", codes(result.stdout, "FAIL"))

    def test_redirect_off_host_is_not_followed(self):
        url = self.serve(redirect_off_host=True)
        result = run(CHECK_LIVE, url)
        self.assertEqual(result.returncode, 1)
        self.assertIn("redirects off this host", result.stdout)

    def test_private_mode(self):
        private = self.serve(private=True)
        result = run(CHECK_LIVE, private, "--private", "--path", "/api/ok")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(result.stdout.count("PASS private"), 2)
        public = self.serve()
        self.assertIn("private", codes(run(CHECK_LIVE, public, "--private").stdout, "FAIL"))

    def test_page_path_is_checked(self):
        url = self.serve()
        result = run(CHECK_LIVE, url + "/api/ok")
        self.assertIn("FAIL css", result.stdout)
        self.assertIn("/api/ok → 200", result.stdout)

    def test_unreachable_and_usage(self):
        self.assertEqual(run(CHECK_LIVE, "ftp://example.invalid").returncode, 2)
        self.assertEqual(run(CHECK_LIVE, "http://127.0.0.1:9", "--path", "relative").returncode, 2)
        result = run(CHECK_LIVE, "http://127.0.0.1:9", "--timeout", "2")
        self.assertEqual(result.returncode, 1)
        self.assertIn("unreachable", codes(result.stdout, "FAIL"))

    def test_query_string_in_path_is_not_a_status(self):
        url = self.serve()
        result = run(CHECK_LIVE, url, "--path", "/api/ok?id=5", "--path", "/api/ok?q=abc", "--path", "/old=301")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("/api/ok?id=5 → 200 (expected 200)", result.stdout)
        self.assertIn("/old → 301 (expected 301)", result.stdout)

    def test_off_host_paths_and_credentials_are_refused(self):
        url = self.serve()
        for spec in ("//other.example.invalid/x", "/a\\b", "relative"):
            self.assertEqual(run(CHECK_LIVE, url, "--path", spec).returncode, 2, spec)
        with_user = url.replace("http://", "http://user:pw@")
        result = run(CHECK_LIVE, with_user)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("pw", result.stdout)

    def test_non_ascii_path_fails_cleanly(self):
        url = self.serve()
        result = run(CHECK_LIVE, url + "/한글 경로", "--path", "/검색?q=한글")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("Traceback", result.stderr)
        self.assertIn("RESULT:", result.stdout)

    def test_flight_data_is_the_fallback(self):
        url = self.serve(serve_build_id_file=False)
        result = run(CHECK_LIVE, url, "--build-id", "BID123")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("the page's flight data matches BID123", result.stdout)
        self.assertIn("build-id", codes(run(CHECK_LIVE, url, "--build-id", "OTHER").stdout, "FAIL"))

    def test_signin_host(self):
        private = self.serve(private=True)
        self.assertIn("signin-host-unchecked", codes(run(CHECK_LIVE, private, "--private").stdout, "WARN"))
        good = run(CHECK_LIVE, private, "--private", "--signin-host", "example.invalid")
        self.assertEqual(good.returncode, 0, good.stdout)
        self.assertNotIn("signin-host-unchecked", good.stdout)
        bad = run(CHECK_LIVE, private, "--private", "--signin-host", "team.cloudflareaccess.com")
        self.assertEqual(bad.returncode, 1)

    def test_css_escape(self):
        module = load_module(CHECK_LIVE, "check_live_escape")
        self.assertEqual(module.css_escape("md:flex"), "md\\:flex")
        self.assertEqual(module.css_escape("w-1/2"), "w-1\\/2")
        self.assertEqual(module.css_escape("2xl:p-4"), "\\32 xl\\:p-4")
        self.assertEqual(module.css_escape("[mask-type:luminance]"), "\\[mask-type\\:luminance\\]")
        self.assertFalse(module.has_selector(".bg-zinc-500{x}", "bg-zinc-50"))


class PublicSurfaceTest(unittest.TestCase):
    def test_public_files_exist(self):
        for path in (README, README_KO, LICENSE, PLUGIN, MARKETPLACE, SKILL_KO, SOURCES_KO,
                     WRANGLER_TEMPLATE, OPENNEXT_TEMPLATE):
            self.assertTrue(path.is_file(), path)

    def test_readmes_share_the_promise_and_install_paths(self):
        english, korean = read(README), read(README_KO)
        self.assertIn("Publish a Next.js + Tailwind CSS app to Cloudflare Workers, and prove the live URL serves this build.", english)
        self.assertIn("라이브 주소가 이 빌드를 서빙하는지 증명합니다", korean)
        for text in (english, korean):
            for phrase in (
                "/plugin marketplace add robfold/next-on-workers",
                "/plugin install next-on-workers@next-on-workers",
                "npx skills add robfold/next-on-workers",
                "skills/next-on-workers",
                "$next-on-workers",
                "SKILL.ko.md",
                "preflight.py",
                "check_live.py",
            ):
                self.assertIn(phrase, text)

    def test_plugin_manifests_name_this_repo(self):
        plugin = json.loads(read(PLUGIN))
        self.assertEqual(plugin["name"], "next-on-workers")
        self.assertEqual(plugin["version"], "0.1.0")
        self.assertEqual(plugin["license"], "MIT")
        self.assertEqual(plugin["repository"], "https://github.com/robfold/next-on-workers")
        market = json.loads(read(MARKETPLACE))
        self.assertEqual(market["name"], "next-on-workers")
        self.assertEqual(market["plugins"][0]["name"], "next-on-workers")
        self.assertEqual(market["plugins"][0]["source"], "./")

    def test_license_is_mit(self):
        text = read(LICENSE)
        self.assertIn("MIT License", text)
        self.assertIn("Copyright (c) 2026 Rob", text)

    def test_public_files_do_not_leak_private_lanes(self):
        private_lanes = ("Medi" + "builder", "Capi" + "tome", "Obl" + "iv", "tight-" + "heart")
        forbidden = re.compile(
            "/" + r"Users/|/" + r"private/tmp|[A-Za-z0-9._%+-]+@(gmail|naver|daum|fastmail)\.com|"
            + "|".join(private_lanes),
            re.IGNORECASE,
        )
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or path.suffix == ".pyc":
                continue
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(forbidden.search(text), path)

    def test_only_public_skills_are_linked(self):
        private_repos = ("site-indexing-kit", "site-tracking-kit", "agent-branch-rules", "writing-kernel-ko")
        for path in ROOT.rglob("*.md"):
            if ".git" in path.parts:
                continue
            text = read(path)
            for name in private_repos:
                self.assertNotIn(name, text, f"{path.name}: {name}")


if __name__ == "__main__":
    unittest.main()
