// OpenNext config for Cloudflare Workers. Copy to the project root as open-next.config.ts.
//
// Read-only cache from Workers static assets: prerendered pages, no revalidation,
// no new resource in the account. Keep enableCacheInterception off: with Cache
// Components on, interception served the static shell and the dynamic part never
// rendered (see references/runtime.md).
//
// If pages revalidate (ISR, revalidateTag, revalidatePath), replace this with the
// R2 cache, a queue, and a tag cache from the OpenNext caching guide. That needs an
// R2 bucket and more bindings, so ask the user first.
import { defineCloudflareConfig } from "@opennextjs/cloudflare";
import staticAssetsIncrementalCache from "@opennextjs/cloudflare/overrides/incremental-cache/static-assets-incremental-cache";

export default defineCloudflareConfig({
  incrementalCache: staticAssetsIncrementalCache,
  enableCacheInterception: false,
});
