# Running on workerd

`next dev` runs on Node.js. The deployed app runs on workerd, Cloudflare's runtime, through the OpenNext adapter. `opennextjs-cloudflare preview` runs the built Worker in workerd on your machine; it is the closest check before a deploy.

Results below were measured on 2026-11-29 with Next.js 16.4.6, `@opennextjs/cloudflare` 1.20.19, and Wrangler 4.169.1, in local preview.

## Cache

Every page in an app with `cacheComponents: true` needs an incremental cache in `open-next.config.ts`.

| `cacheComponents` | Incremental cache | Pages in preview |
|---|---|---|
| on | none (`defineCloudflareConfig()`) | **500**: "The Workers runtime canceled this request because it detected that your Worker's code had hung" |
| on | static assets | 200 |
| on | R2 | 200 |
| off | none | 200 |

Next.js documents Cache Components for the Node.js runtime and prints "Next.js cannot guarantee that Cache Components will run as expected due to the current runtime's implementation of `setTimeout()`" in workerd. Keep it on only when every route passes in preview.

Pick the cache from what the pages do:

| Pages | Cache | New resources |
|---|---|---|
| Rendered per request only (SSR) | none needed, unless `cacheComponents` is on | none |
| Prerendered, never revalidated | static assets ([template](../assets/open-next.config.ts)) | none |
| Revalidated (ISR, `revalidateTag`, `revalidatePath`) | R2 incremental cache, Durable Object queue, D1 or Durable Object tag cache | R2 bucket, Durable Objects, maybe D1. Follow the OpenNext caching guide. |

**Cache interception.** The OpenNext guide pairs the static-assets cache with `enableCacheInterception: true`. With Cache Components on, interception returned 200 with the static shell and the `<Suspense>` fallback, and the dynamic part never rendered. Without interception the dynamic part rendered fresh on every request. Keep interception off unless no page has a dynamic part.

**R2 cache side effects.** Each `deploy` or `upload` with the R2 cache first uploads a helper Worker, `open-next-cache-populate`, at `open-next-cache-populate.<subdomain>.workers.dev`, to fill the bucket. If Access protects `*.workers.dev`, the fill fails with a timeout or 403; the OpenNext CLI docs give the service-token fix.

## Environment values

| Source | In the uploaded Worker? | Use for |
|---|---|---|
| `.env`, `.env.local`, `.env.production`, other `.env*` | **Yes.** A local build wrote a server-only `.env.local` value into `.open-next/cloudflare/next-env.mjs`, and the dry-run `worker.js` contained it. | Non-secret build settings only. |
| `NEXT_PUBLIC_*` | Yes, and in the browser JavaScript | Values that are public by design. |
| `.dev.vars` | No (a canary value was absent from the bundle) | Local preview only, such as `NEXTJS_ENV=development`. |
| Wrangler `vars` | Plain text in the config and dashboard | Non-secret runtime settings. |
| Worker secrets (`npx wrangler secret put <NAME>`) | No, set on the Worker, unreadable afterwards | API keys, tokens, database URLs. |

Before a deploy, `preflight.py` lists the keys in `next-env.mjs`, never their values. If a secret is there, delete it from the `.env*` file, rebuild, and set it as a Worker secret. Values set in the dashboard survive deploys only with `opennextjs-cloudflare deploy -- --keep-vars`.

## Other differences from Node.js

- **`proxy.ts`.** Next.js 16 renamed middleware to proxy and runs it on Node.js. A proxy that set a response header worked in preview. Cloudflare's feature table still lists Node.js middleware as not yet supported, so check any proxy that uses Node.js APIs in preview.
- **Database clients.** A client opened at module scope and reused across requests fails with "Cannot perform I/O on behalf of a different request". Create the client inside the request.
- **Memory and uploads.** A Worker has 128 MB. Next.js server code reads a request body into memory, so stream large uploads in a custom Worker entry that writes to R2 (OpenNext "Custom Worker" how-to), not through a route handler.
- **Size.** The Worker must fit 3 MB gzip on Workers Free and 10 MB on Workers Paid. A `create-next-app` starter with three small routes measured 4,813 KiB raw and 1,025 KiB gzip. `npx wrangler deploy --dry-run --outdir <dir>` prints the size without uploading. For a large bundle, open `.open-next/server-functions/default/handler.mjs.meta.json` in the esbuild bundle analyzer.
- **Packages with several exports.** If an npm package fails to resolve, set `WRANGLER_BUILD_CONDITIONS=""` and `WRANGLER_BUILD_PLATFORM="node"` in `.env` (OpenNext troubleshooting).
- **Images.** `next/image` optimization needs the `IMAGES` binding (Cloudflare Images, can be billed) or a custom loader. Without either, use `unoptimized`.
- **Static files and headers.** Static assets are served before the Worker runs, so `headers` in `next.config.ts` does not apply to `public/` or `_next/static`. Use `public/_headers`.

## RSC requests

A plain GET with only an `RSC: 1` header returned 307 in preview. That is Next.js routing, not a Worker fault; check pages with normal GETs and in a browser.
