## Summary

<!-- Describe the pack or flow change -->

## Checklist

- [ ] No self-promotion, client, or affiliate accounts included
- [ ] Every added handle includes `last_verified` (`YYYY-MM-DD`, within 90 days) and a concrete `note`
- [ ] Every added YouTube channel includes a valid channel URL and `source_repo` (`owner/repo` or `web-verified`)
- [ ] No `ads`, `sponsored`, or `promotions` entries in `exclude`
- [ ] Flow edits keep `stop_on_checkpoint: true` and stay within conservative caps (`max_likes <= 25`, `max_items_inspected <= 60`, `60 <= max_duration_seconds <= 1800`, `1 <= max_consecutive_errors <= 5`, `max_queries <= 10`, `max_handles <= 10`, `max_per_handle <= 10`)
- [ ] `uv run scripts/validate.py` passes locally
