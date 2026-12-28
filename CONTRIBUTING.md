# Contributing

## Pack rules

- Follow `packs/_template.yaml` and keep `schema_version: 1`.
- Use one of `reels`, `posts`, `carousels`, or `mixed` for `format_preference`.
- Do not submit your own account, a client's account, or affiliate/promotional accounts.
- Every handle in `instagram.handles` must include:
  - `handle` (leading `@`, lowercase, valid Instagram username)
  - `last_verified` (`YYYY-MM-DD`, checked within the last 90 days, not in the future)
  - `note` (one concrete sentence explaining what the account posts and why it fits the pack)
- `youtube.channels` is a companion reference/provenance list (not visited by Instagram browser flows). Every entry must include `name`, `url` (`https://www.youtube.com/@handle`, `/c/...`, `/channel/...`, or `/user/...`), `source_repo` (`owner/repo` or `"web-verified"`), and `note`.
- Keep `exclude` focused on organic content categories (`presets`, `memes`, `reaction reposts`, etc.). Do not list `ads`, `sponsored`, or `promotions`—sponsored posts are controlled separately and cannot be trained out via feed nudging.
- Keep packs bounded: at most 30 `instagram.search_queries`, 30 `instagram.hashtags`, 50 `instagram.handles`, and 50 `youtube.channels` per pack, with non-empty `include`, `exclude`, and at least one Instagram seed entry.
- Duplicate entries within a pack (including normalized YouTube URLs, `include`, and `exclude`) will fail CI validation.

## Adding or editing flows

- Do not enable `allow_not_interested: true` by default until desktop web availability is verified.
- Keep flow `name` matching the filename stem (without `.yaml`).
- Keep conservative caps (`max_likes <= 25`, `max_items_inspected <= 60`, `60 <= max_duration_seconds <= 1800`, `1 <= max_consecutive_errors <= 5`, `max_queries <= 10`, `max_handles <= 10`, `max_per_handle <= 10`, dwell range `<= 120s`) and always include `stop_on_checkpoint: true`.
- Set `max_likes: 0` on `measure`.

## Local check

Run before opening a PR:

```sh
uv run scripts/validate.py
```

Pass `--strict-age` to turn 90-day `last_verified` warnings into errors.
