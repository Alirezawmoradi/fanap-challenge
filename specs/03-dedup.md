# Spec 03: dedup (resends)

Status: not written yet. This file only collects open points from earlier specs, so they aren't lost; the spec itself goes through the usual questions → spec → approval.

## Open points carried over
- **`strip_invisible` is for comparison keys only, never for display.** It removes ZWNJ (and other invisible characters). That's right for the dedup key, where a resend may differ only by a ZWNJ, but in Persian ZWNJ is part of correct spelling (`می‌شه`). It must never be applied to text shown to Sara: subject, body and draft replies keep their original characters. *(From spec 02 review.)*
- **Unknown `received_at` sorts last.** In `mark_duplicates`, a message whose time is unknown (NaT, spec 02 rule 7) can never be its group's original. Decide whether that's acceptable. *(From spec 02.)*
- **Resends may have `answered_at < received_at`.** They carry the original's `answered_at` (8 rows in the sample, 1 in eval). Ingest keeps both values as they are; the urgency spec must treat these messages as answered. *(From spec 02, rule 11.)*
- **Duplicate `message_id` collides in `analysis.enrich`.** Categories are stored in a dict keyed by `message_id`, so two rows with the same id (spec 02 only warns, rule 9) would overwrite each other's category, and `duplicate_of` could point at an ambiguous id. Not in today's data; decide how dedup/classification key rows (e.g. by row position). *(From spec 02 review.)*
