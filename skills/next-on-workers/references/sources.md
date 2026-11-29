# Sources

## Practice

The rules come from Next.js apps deployed to Cloudflare Workers with OpenNext between 2026-11-14 and 2026-11-29, and from a probe app built on 2026-11-29 to check each claim on current versions (Next.js 16.4.6, `@opennextjs/cloudflare` 1.20.19, Wrangler 4.169.1, Tailwind CSS 4.3.3). Probe results come from local preview in workerd, not from a deployed Worker.

Eleven rules came from something that happened:

| Rule | What happened |
|---|---|
| No new resource without a yes; the account is checked, not assumed (step 1, [setup.md](setup.md#what-migrate-writes)) | Running `opennextjs-cloudflare migrate` in the probe created an R2 bucket named `app-opennext-cache` in the account the CLI happened to be logged into, which was not the account this work was for. Its output never mentioned the bucket; a `wrangler r2 bucket list` afterwards showed it. |
| Cache Components needs an incremental cache ([runtime.md](runtime.md#cache)) | On 2026-11-15 an app on adapter 1.20.17 had every request stall in workerd, and Cache Components was turned off to ship. On 2026-11-29 the probe reproduced it: Cache Components on with no incremental cache gave 500 with "Worker's code had hung" on every page. The static-assets cache and the R2 cache both gave 200, and so did Cache Components off with no cache. |
| A status code is not a live check; interception off ([runtime.md](runtime.md#cache), [the cache template](../assets/open-next.config.ts)) | With the static-assets cache and `enableCacheInterception: true`, a page with a `<Suspense>` dynamic part answered 200 with only its fallback. The dynamic part never rendered. With interception off it rendered fresh on every request. |
| Secrets stay out of `.env*` files ([runtime.md](runtime.md#environment-values)) | A server-only value in `.env.local` appeared in `.open-next/cloudflare/next-env.mjs` and in the dry-run `worker.js`. A value in `.dev.vars` did not. |
| `.dev.vars` is local only ([runtime.md](runtime.md#environment-values)) | On 2026-11-17 an app kept a local sign-in bypass switch in `.dev.vars`. The OpenNext deploy log said "Using secrets defined in .dev.vars"; the production secret list was empty when checked. The switch moved to a command-line argument for local runs. |
| Deploy messages without spaces ([deploy.md](deploy.md)) | On 2026-11-15, with Wrangler 4.162, `wrangler deploy --message "… v0.1.0"` on an OpenNext project was handed to `opennextjs-cloudflare deploy`, the message split at spaces, and the deploy failed with an entry-point error. |
| Check a used Tailwind class, not a banner (step 7, [check_live.py](../scripts/check_live.py)) | The minified CSS kept no `tailwindcss` license comment, so the only reliable sign that Tailwind ran is a class the page uses, such as `.bg-zinc-50{`. |
| Stream large uploads outside Next.js ([runtime.md](runtime.md#other-differences-from-nodejs)) | An app that took video uploads moved them from Next.js server code to a custom Worker entry that streams to R2, because the server code held the whole body in the 128 MB the Worker has. |
| Review what `create-next-app` writes ([setup.md](setup.md#new-app)) | `create-next-app` 16.4.6 turned on `cacheComponents` and `partialPrefetching` and wired Tailwind through the `@tailwindcss/turbopack` loader, with no PostCSS config. |
| A static export turns Cache Components off ([setup.md](setup.md#static-export-instead-of-opennext)) | The `create-next-app` starter with `output: "export"` and its default `cacheComponents: true` failed `next build` with "Invariant: PPR cannot be enabled in export mode". With the flag removed it built, and local `wrangler dev` served it with its Tailwind classes, a 404, and the build ID in the page's flight data. |
| Check proxy in preview ([runtime.md](runtime.md#other-differences-from-nodejs)) | A `proxy.ts` that set a response header worked in preview on adapter 1.20.19, while Cloudflare's feature table still listed Node.js middleware as not yet supported. |

The others were set in advance, for a stated reason:

| Rule | Reason |
|---|---|
| Preview before every first deploy and every upgrade | The probe showed the generated files and the runtime behavior change with the versions of Next.js, the adapter, and Wrangler; preview is the only local run on workerd. |
| `workers_dev` and `preview_urls` false until the user decides | Wrangler turns both on when the keys are absent, so a first deploy is public. |
| One commit, one deploy | A version that maps to a commit can be rolled back to a known state and explained. |
| Check from outside, with no cookies | A signed-in browser or a warm local cache can show a page that strangers cannot see. |
| Deploy inside the user's permission rules | A deploy, a DNS record, and an Access policy are writes outside the repo, with their own approvals. |

## Reading

These were read for this skill. Where the probe and a document disagree, the skill says so and tells you to check in preview.

| Source | Sections read | Where it shows up here |
|---|---|---|
| OpenNext Cloudflare docs, [`opennextjs/docs`](https://github.com/opennextjs/docs) `pages/cloudflare` at commit `a87a6dd` (2026-11-13) | Get Started; CLI (`build`, `populateCache` and the Access helper, `preview`, `deploy`, `upload`, `migrate`); Caching (guidelines, SSG site, static assets caching, ISR storage options); How-tos: Environment variables, Develop and deploy, Image Optimization, Custom Worker; Troubleshooting; Known issues | The cache choice and its resources ([runtime.md](runtime.md#cache)), what `migrate` writes ([setup.md](setup.md#what-migrate-writes)), `--keep-vars` and env files ([runtime.md](runtime.md#environment-values)), `deploy` and `upload` ([deploy.md](deploy.md)), the Access helper ([exposure.md](exposure.md#access-and-the-r2-cache)), size and resolve problems, per-request database clients ([runtime.md](runtime.md#other-differences-from-nodejs)) |
| Cloudflare Workers docs, developers.cloudflare.com (read 2026-11-29) | Framework guides: Next.js (supported features, deploy an existing project, automatic configuration); Platform limits (Worker size, memory); workers.dev routing; Preview URLs; Custom Domains; Environments (secrets in local development) | Size limits and the dry run, the 128 MB memory limit ([runtime.md](runtime.md)), Wrangler defaults and the audience choices ([exposure.md](exposure.md)) |
| Next.js 16.4.6 docs | `cacheComponents`, `partialPrefetching`, the `runtime` route segment config, Upgrading to version 16 (middleware to proxy), Migrating to Cache Components | Cache Components on workerd and `proxy.ts` ([runtime.md](runtime.md)), removing `runtime = "edge"` ([setup.md](setup.md#existing-app)) |

Not run for this release: the R2 revalidation setup beyond preview, the custom-domain and Access paths against a real account, and a deploy of the probe itself.

## Related skills

- [flavored-stack](https://github.com/robfold/flavored-stack): choose the stack before you build; this skill is the Next.js path onto Workers.
- [solo-agent-guards](https://github.com/robfold/solo-agent-guards): prove that the push and the deploy really landed.
- [make-it-fail](https://github.com/robfold/make-it-fail): when a Worker-only failure resists a first fix.
- [show-the-proof](https://github.com/robfold/show-the-proof): the pull-request body that carries the check_live output.
