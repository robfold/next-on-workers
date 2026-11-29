# Setup

Versions checked: Next.js 16.4.6, `@opennextjs/cloudflare` 1.20.19, Wrangler 4.169.1, Tailwind CSS 4.3.3 (2026-11-29). Re-check what the tools generate when the versions move.

## New app

```sh
npx create-next-app@latest <app> --ts --tailwind --eslint --app --src-dir --import-alias "@/*" --use-npm --yes
cd <app>
npm install @opennextjs/cloudflare@latest
npm install --save-dev wrangler@latest
```

What `create-next-app` 16.4.6 writes that matters here:

| File | What it holds | What to do |
|---|---|---|
| `next.config.ts` | `cacheComponents: true`, `partialPrefetching: true`, and a Turbopack rule that runs `@tailwindcss/turbopack` on `*.css` | Keep both flags only with an incremental cache ([runtime.md](runtime.md#cache)). Keep the Tailwind rule. |
| `src/app/globals.css` | `@import "tailwindcss";` and an `@theme inline` block | Keep. This import is what makes Tailwind emit classes. |
| `package.json` | `tailwindcss` and `@tailwindcss/turbopack`, no PostCSS config | Keep. |

`npm create cloudflare@latest -- <app> --framework=next --platform=workers` also scaffolds an app with the adapter. It is a different template; review its files the same way.

## Existing app

1. Remove `export const runtime = "edge"` from every route and page. OpenNext runs the Node.js runtime.
2. Remove `@cloudflare/next-on-pages` if the app came from Cloudflare Pages.
3. Install the adapter and Wrangler as above.
4. Tailwind v4 needs one of two wirings. Keep the one the app has:
   - PostCSS: `postcss.config.mjs` with `plugins: { "@tailwindcss/postcss": {} }`.
   - Turbopack: the `@tailwindcss/turbopack` loader rule in `next.config.ts`.
   Tailwind v3 apps (`tailwind.config.js`, `@tailwind base`) need the Tailwind v4 upgrade first, or stay on v3 and the PostCSS plugin they already use.

## Add the adapter by hand

Copy the two templates and edit them. Nothing in them creates a resource.

- [wrangler.jsonc](../assets/wrangler.jsonc) → project root. Fill `name`, `account_id`, and `compatibility_date` (today).
- [open-next.config.ts](../assets/open-next.config.ts) → project root.

Then:

- `package.json` scripts:

  ```json
  "preview": "opennextjs-cloudflare build && opennextjs-cloudflare preview",
  "deploy": "opennextjs-cloudflare build && opennextjs-cloudflare deploy",
  "cf-typegen": "wrangler types --env-interface CloudflareEnv cloudflare-env.d.ts"
  ```

- `.gitignore`: `.open-next`, `.wrangler`, `.dev.vars*`, and `!.dev.vars.example`.
- `public/_headers`, so immutable build files are cached:

  ```text
  /_next/static/*
    Cache-Control: public,max-age=31536000,immutable
  ```

- `next.config.ts`, only if `next dev` must reach Cloudflare bindings through `getCloudflareContext`: add `import('@opennextjs/cloudflare').then(m => m.initOpenNextCloudflareForDev());` at the end.

## What `migrate` writes

`npx opennextjs-cloudflare migrate` does all of the above in one run, and more. On 2026-11-29 it wrote:

| Item | What it is | Decide |
|---|---|---|
| R2 bucket `<name>-opennext-cache` | **Created in the account the CLI is logged into**, when R2 is enabled there | Delete it if the user did not want it, or if it landed in the wrong account. |
| `r2_buckets` binding + `r2IncrementalCache` | Cache for revalidating pages | Keep only if pages revalidate. Otherwise use the static-assets template. |
| `images` binding `IMAGES` | Image optimization through Cloudflare Images, which can be billed | Keep only if the app uses `next/image` optimization and the user accepts the cost. |
| `services` `WORKER_SELF_REFERENCE` | Self-reference the cache needs for revalidation | Keep with the R2 cache. The service name must equal `name`. |
| `compatibility_flags` `nodejs_compat`, `global_fetch_strictly_public` | Runtime flags | Keep. |
| no `workers_dev`, no `preview_urls`, no `account_id` | Wrangler defaults: public URL on, preview URLs on, whatever account is logged in | Add all three. |
| `.dev.vars` with `NEXTJS_ENV=development` | Local-only variables for preview | Keep out of git. |
| `public/_headers`, `.gitignore`, scripts, `initOpenNextCloudflareForDev` | As in the hand setup | Keep. |
| `cacheComponents` | Not touched | Decide in [runtime.md](runtime.md#cache). |

Run `migrate` only after `npx wrangler whoami` shows the user's chosen account and the user agreed to the bucket. Commit first, so `git diff` shows every line it changed.

## Static export instead of OpenNext

If the app has no server code at all (no route handlers, server actions, proxy, dynamic rendering, or ISR), `output: "export"` in `next.config.ts` builds plain files into `out/`. Serve them as Worker static assets with no Worker script:

```jsonc
{
  "name": "<worker-name>",
  "account_id": "<account-id>",
  "compatibility_date": "<YYYY-MM-DD>",
  "assets": { "directory": "./out", "not_found_handling": "404-page" },
  "workers_dev": false,
  "preview_urls": false
}
```

In `next.config.ts`, remove `cacheComponents` and `partialPrefetching`: with them on, `next build` failed with "Invariant: PPR cannot be enabled in export mode". `next/image` needs `images: { unoptimized: true }`. Drop the adapter, `open-next.config.ts`, and `initOpenNextCloudflareForDev`.

The steps change like this:

| Step | OpenNext | Static export |
|---|---|---|
| 3 | `preflight.py .` | the same; it switches to static checks |
| 4 build | `npx opennextjs-cloudflare build` | `npx next build` |
| 4 preview | `npx opennextjs-cloudflare preview --port <p> --ip 127.0.0.1` | `npx wrangler dev --port <p> --ip 127.0.0.1` |
| 4, 7 check | `check_live.py … --build-dir .` | the same; `/BUILD_ID` is not served, so it matches the build ID in the page's flight data against `.next/BUILD_ID` |
| 6 deploy | `npx opennextjs-cloudflare deploy` | `npx wrangler deploy --message "git:<sha>"` |

Steps 1, 5, and 8 stay the same. On 2026-11-29 the `create-next-app` starter built this way served `/` with its Tailwind classes, a real 404, and the build ID in local `wrangler dev`.
