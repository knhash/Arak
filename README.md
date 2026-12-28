# Arak

Nudge Instagram Explore and Reels recommendations toward a topic using topic packs and a browser MCP session. While it runs you could also just see it happen like watching a TV channel of curated content :)

Curation is very _hand wavy_ and opinionated in that it is not meant to be a judgement on the channels and handles themselves (not top lists). The goal is to _re-seed_ the recommendation engine. Then Instagram itself can take over and recommend more of such content to you. 

## Setup

Use a headed browser MCP server with a logged-in desktop session for `https://www.instagram.com` (English UI, tab kept focused). Do not pass `--headless` — manual login and `<video>` playback checks require a visible tab.

### Playwright MCP (default)

Uses a persistent local profile so you only log in once (without `--user-data-dir`, `@playwright/mcp` uses an OS cache directory such as `~/Library/Caches/ms-playwright/mcp-chromium-profile` on macOS or `~/.cache/ms-playwright/mcp-chromium-profile` on Linux):

```json
{
  "mcpServers": {
    "playwright": {
      "command": "npx",
      "args": [
        "@playwright/mcp@latest",
        "--user-data-dir",
        "./.state/browser-profile"
      ]
    }
  }
}
```

- Add `"--browser=chrome"` to use installed Chrome, or replace `--user-data-dir` with `"--extension"` (plus the Playwright Chrome Extension) to attach to an already-logged-in Chrome window.
- CLI one-liner (Claude Code): `claude mcp add playwright -- npx @playwright/mcp@latest --user-data-dir ./.state/browser-profile`.

### Chrome DevTools MCP (alternative)

```json
{
  "mcpServers": {
    "chrome-devtools": {
      "command": "npx",
      "args": [
        "-y",
        "chrome-devtools-mcp@latest",
        "--userDataDir=./.state/chrome-profile"
      ]
    }
  }
}
```

- Omit `--userDataDir` to use the default profile (`~/.cache/chrome-devtools-mcp/chrome-profile`), or use `--browser-url=http://127.0.0.1:9222` to attach to an already-open Chrome started with remote debugging.
- CLI one-liner (Claude Code): `claude mcp add chrome-devtools -- npx -y chrome-devtools-mcp@latest --userDataDir=./.state/chrome-profile`.

Any other browser MCP server works as well if it provides the required browser tools listed in [SKILL.md](SKILL.md).

If the MCP browser has no open tab or is not logged in, open `https://www.instagram.com` in that browser window and sign in manually before starting a flow.

## Usage

1. Reset suggested content in the Instagram mobile app (unavailable on desktop web):
   `Profile -> Menu -> Settings and activity -> Content preferences -> Reset suggested content`.
2. Unfollow stale accounts during the reset prompt. Resetting does not clear existing follows or ad targeting.
3. Log into `https://www.instagram.com` in the browser attached to the MCP server.
4. Load [SKILL.md](SKILL.md) in your client and run a flow with a pack (see examples below).
5. Optionally run `measure` before and 24–48 hours after a pass to compare how Explore/Reels shifted. Space consecutive flows that like posts (`seed-search`, `handle-sample`, `explore-filter`) by several hours or a day.

Run logs (`.state/<slug>.jsonl`, `.state/<slug>-measure.jsonl`) and optional local browser profiles (`.state/browser-profile`, `.state/chrome-profile`) are git-ignored.

### Prompt examples

```text
Load Arak/SKILL.md and confirm Instagram is logged in in the browser.
```

```text
Run measure for history-essays.
```

```text
Run seed-search for woodworking.
```

```text
Run seed-search for history-essays. Skip any AI-generated or CGI content.
```

```text
Check my Explore feed status now.
```

## Example result

From a single `history-essays` session (immediately after a `woodworking` `seed-search` run):

| Stage | Sample | On-topic | Off-topic / unclear | Excluded |
| --- | --- | --- | --- | --- |
| Before `seed-search` (`measure`) | 20 Explore items | 0 (0.0%) | 19 (95.0%) | 1 (5.0%, AI content) |
| During `seed-search` | 20 items (`#ancienthistory`, `#arthistory`, `#filmhistory`) | 12 liked, 1 playback error | 3 skipped | 4 skipped (AI/CGI) |
| After `seed-search` (top-9 visual snapshot) | Top 9 Explore tiles | 6 (film, art history, architecture, history) | 2 (woodworking carryover, jazz illustration) | 1 (3D-rendered castle explainer) |

Note: the post-run row was a quick 9-tile visual/alt-text check, not a full 20-item `measure` re-run.

## Flows

| Flow | Purpose | Items | Max likes | Max duration |
| --- | --- | ---: | ---: | ---: |
| `measure` | Read-only baseline or post-run sample on Explore/Reels | 20 | 0 | 10 min |
| `seed-search` | Screen up to 3 `search_queries` or `hashtags` from a pack | 40 | 12 | 20 min |
| `handle-sample` | Sample up to 5 items each from up to 5 pack `handles` (no following) | 25 | 8 | 15 min |
| `explore-filter` | Follow-up pass directly on Explore/Reels | 40 | 10 | 20 min |

## Packs

Declarative YAML definitions (`schema_version: 1`) in `packs/`:

- [`ai-ml-data`](packs/ai-ml-data.yaml)
- [`analog-photography`](packs/analog-photography.yaml)
- [`architecture-minimal`](packs/architecture-minimal.yaml)
- [`cooking`](packs/cooking.yaml)
- [`game-dev`](packs/game-dev.yaml)
- [`history-essays`](packs/history-essays.yaml)
- [`makers`](packs/makers.yaml)
- [`science-math`](packs/science-math.yaml)
- [`software-engineering`](packs/software-engineering.yaml)
- [`ui-product-design`](packs/ui-product-design.yaml)
- [`web-design-frontend`](packs/web-design-frontend.yaml)
- [`woodworking`](packs/woodworking.yaml)

Each pack defines Instagram discovery seeds (`search_queries`, `hashtags`, `handles`), a `format_preference` (`reels`, `posts`, `carousels`, or `mixed`), and a companion `youtube.channels` reference list for sources and manual lookup (not visited by browser flows).

To add or edit a pack, see `packs/_template.yaml` and [CONTRIBUTING.md](CONTRIBUTING.md), or open an issue using the pack suggestion form.

## Risk & Terms of Use

Automated interaction with Instagram violates Meta's Terms of Use. Slow, single-user pacing reduces burst rate-limit risk but does not prevent checkpoints, action blocks, or restrictions. Do not run on accounts you cannot afford to have challenged or locked.

## Repository layout

- `SKILL.md` — execution rules, hard limits, and state format
- `packs/` — topic packs (`schema_version: 1`)
- `flows/` — run parameters (`measure`, `seed-search`, `handle-sample`, `explore-filter`)
- `scripts/validate.py` — schema and hygiene checks run in CI
- `CONTRIBUTING.md` — inclusion criteria and PR rules
- `LICENSE` — MIT license

## Validation

Requires `uv` (or Python `>=3.11` with `pyyaml>=6.0`):

```sh
uv run scripts/validate.py
```

Pass `--strict-age` to fail instead of warn when `instagram.handles[].last_verified` entries are older than 90 days.
