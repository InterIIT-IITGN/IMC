# Round 5 fixed data boundary, 5 November 2026 IST

Established before numerical inspection. Zero-based price rows: training0..1800,
embargo1801..1899, development1900..2400, reserved holdout2401..3000.
If input lengths differ, loaders must fail rather than silently change splits.
RFQ slices match the100orders/interval kit: training1..180, development191..240;
holdout241..300. No holdout values/statistics/results may inform fitting/tuning.
Only train/dev loaders exist; slice records before numerical parsing. Public
rules/specifications may be compiled in full. File hashes and row counts are
provenance metadata, not price analysis. Existing R4 holdout remains excluded.

The generic organiser replay loader reads the whole CSV and lacks rand parsing;
use only the explicitly bounded Round5adapter. No original-kit preflight has
been run. Full-session length/session count remain unconfirmed: do not silently
inherit R4settings or label short diagnostics as a full competition round.

User steering on5November: leave competition announcements for later; focus on
understanding training data and use kit defaults. Verified CLI defaults:
12intervals, one session, seed42; R5wrapper overrides RFQcount to100. These
are local demo defaults, not a confirmed official evaluation format. The data
study is reports/DATA_STUDY.md and data_study.json. No customer types enabled.
