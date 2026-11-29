# Who can open it

Decide this before the first deploy. A Worker with no `workers_dev` key in its config gets a public URL on the first deploy.

## Wrangler defaults

| Key | When absent | Effect |
|---|---|---|
| `workers_dev` | `true`, unless the config has `routes` | The app answers at `https://<name>.<subdomain>.workers.dev` for anyone. |
| `preview_urls` | same as `workers_dev` | Each uploaded version can answer at its own preview URL. |

Set both to `false` in the config while the audience is undecided. A change made only in the dashboard is undone by the next deploy from a config that says otherwise.

## Choices

| Audience | Config | Notes |
|---|---|---|
| Public on the user's domain | `"routes": [{ "pattern": "app.example.com", "custom_domain": true }]`, `workers_dev: false` | The zone must be active in the same Cloudflare account. Cloudflare creates the DNS record and certificate. It refuses a hostname that already has a CNAME record. A hostname that was just turned on can take a minute or two to answer. |
| Public on `workers.dev` | `workers_dev: true`, `preview_urls: false` | Good for a quick share; the hostname shows the account's subdomain. |
| Private (only named people) | Cloudflare Access application in front of the hostname, then turn the hostname on | Create the Access application and its policy before `workers_dev` or the custom domain goes live. Adding people to a policy is a permission grant; get a yes for each one. |
| Nobody yet | `workers_dev: false`, `preview_urls: false`, no `routes` | The Worker exists and serves nothing. |

## Check from outside

- Public: `check_live.py https://<host> ...` from a shell with no cookies. A 200 in your signed-in browser proves nothing about strangers.
- Private: `check_live.py https://<host> --private --signin-host <team>.cloudflareaccess.com --path /api/<route>`. Every path must answer with a redirect to the sign-in host or 401/403, never the page itself. Without `--signin-host` the script accepts any off-host redirect and says so in a WARN line.
- Preview URLs: if `preview_urls` is on, they are public unless Access covers them too.

## Access and the R2 cache

With the R2 incremental cache, each deploy fills the bucket through a helper Worker on `workers.dev` ([runtime.md](runtime.md#cache)). An Access application that covers `*.<subdomain>.workers.dev` blocks that helper. Either use the static-assets cache, or follow the OpenNext CLI docs: a Service Auth policy on the existing application and `CLOUDFLARE_ACCESS_CLIENT_ID` / `CLOUDFLARE_ACCESS_CLIENT_SECRET` in the deploy environment.
