# Writing Log Rules

The writing log is audit-only.

Allowed fields per entry:

- chapter identifier
- drafting timestamp
- mode used
- documents updated
- brief summary of each update
- whether temporary assumptions were used
- whether benchmark check ran
- failed benchmark items
- whether pre-landing gates ran
- whether chapter lint ran
- pre-landing blockers fixed
- formal chapter review rating
- whether canon writeback was allowed
- rewrite pass number
- third-pass cause summary
- whether a retrieval slice was used
- what forgotten-element action was taken
- whether a project anti-AI profile was applied or updated
- what authenticity pass level ran
- whether post-authenticity mini recheck ran
- whether the chapter was in marathon mode
- whether the workflow auto-advanced to the next chapter
- whether the main fix was outline, character, pace, or theme related

Forbidden uses:

- do not treat the log as the source of continuity
- do not read it instead of `08-dynamic-state.md`
- do not store unresolved story truth only in the log

Recommended entry shape:

```markdown
## Chapter 12
- drafted_at: 2026-03-18 22:10
- mode: serialized
- benchmark_check_ran: yes
- failed_benchmark_items:
  - chapter 12 first draft: hook too weak, arc movement unclear
- pre_landing_gates_ran: yes
- chapter_lint_ran: yes
- pre_landing_blockers_fixed:
  - unpaired quote in draft
- formal_chapter_review_rating: B
- canon_writeback_allowed: yes
- rewrite_pass: 1
- retrieval_slice_used: yes
- forgotten_element_action: pressure reminder for missing brother line
- project_anti_ai_profile: applied, no update
- acceptance (only when the profile defines a multi-source acceptance; one line per source, "not done" when skipped):
  - hard_floor: lint B question_period x2, both false positives
  - human_band: 3 metrics out (connectives low, "着" high, clause spread low); read, not changed
  - blind_reading: not done
  - detectors: not done
  - readers: not published
- authenticity_pass_level: medium
- post_authenticity_mini_recheck_ran: yes
- marathon_mode: no
- auto_advanced_to_next_chapter: no
- primary_fix_origin: pace
- updated_files:
  - 08-dynamic-state.md: recorded betrayal, new debt, next chapter carryover
  - 06-foreshadow-ledger.md: planted ring clue
  - 07-chapter-roadmap.md: moved confrontation to chapter 14
- temporary_assumptions:
  - witness timeline left provisional
- third_pass_cause_summary:
  - not needed
```
