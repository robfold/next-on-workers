# Deploy and record

## Before the command

- The user said yes to this deploy, and to every new resource it brings: bucket, domain, Access application, DNS record.
- `npx wrangler whoami` shows the account in `account_id`. If the CLI holds several logins, set `CLOUDFLARE_API_TOKEN` for the right account in this shell only, or use the project's own deploy wrapper. Never print the token.
- The tree is clean (`git status --porcelain` prints nothing), and the build comes from that commit.
- Step 4 passed on this commit: preview checks and the dry-run size.

## Commands

```sh
npx opennextjs-cloudflare build
npx opennextjs-cloudflare deploy
```

`deploy` fills the remote cache, then runs `wrangler deploy`, and the new version serves at once. `upload` instead creates a version without serving it, for a gradual rollout with `npx wrangler versions deploy`.

Arguments after `--` go to Wrangler, for example `npx opennextjs-cloudflare deploy -- --keep-vars`.

**Deploy messages.** Keep them free of spaces: `git:<full sha>`. When `wrangler deploy` (Wrangler 4.162) handed an OpenNext project to `opennextjs-cloudflare deploy`, it split the message at spaces and the deploy failed with an "entry-point" error.

Copy the line `Current Version ID: <id>` from the output. That ID is what you check in step 7.

## Check the version

```sh
npx wrangler deployments status
```

The new version ID should take 100% of traffic. Then run `check_live.py` against the public host with `--build-dir .`: the build ID served at `/BUILD_ID` must equal `.open-next/assets/BUILD_ID` from this build. A mismatch means an older version or a cache in front.

## Roll back

```sh
npx wrangler deployments list
npx wrangler rollback <version-id> --message "git:<good sha>"
```

A rollback serves that version again. Resources a newer version created, such as a bucket or a domain, stay; run `check_live.py` after the rollback too.

## Record in the README

```markdown
## Deploy

- Live: https://<host> (<audience: public / Access: who>)
- Worker: <name>, account <account-id>, version <version-id>, build <build-id>, commit <sha>, <date>
- Deploy: npm run deploy (opennextjs-cloudflare build && deploy), from a clean tree
- Check: python3 -I <skill>/scripts/check_live.py https://<host> --build-dir . --css-class <class> --expect-text "<text>"
- Roll back: npx wrangler rollback <version-id>
- Traps hit: <what happened, the fix>
```

Read the block back to the user, with anything not checked, such as "custom domain certificate not issued yet" or "browser check skipped".
