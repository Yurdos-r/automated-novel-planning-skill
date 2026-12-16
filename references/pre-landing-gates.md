# Pre-Landing Gates

Use this after a chapter draft exists but before accepting it into `chapters/`.

Goal: keep cheap, measurable failures out of the accepted manuscript layer. A draft can be promising and still fail pre-landing. Fix the draft first, then accept it.

## Landing Model

Preferred chapter states:

- draft: temporary manuscript in `drafts/` or `.claude/tmp/`
- pre-landed: draft has passed the gates below
- accepted: manuscript is saved in `chapters/` and is ready for final review and writeback

Do not update `08-dynamic-state.md`, foreshadow ledgers, relationship maps, or writing logs from a draft that has not passed pre-landing gates.

## Gate 0: Size And Completeness

Check:

- chapter has a title or numbered header when the project requires it
- no placeholder markers remain
- no obvious truncation or dangling scene note remains
- net body length meets the project floor
- word count is based on real body text, not line count

Default Chinese web-serial floor:

- red floor: `>= 3000` CJK characters
- natural target: `3500-4500` CJK characters
- yellow zone: `3000-3199`, mark as thin
- over `5000`, check for padding, repeated interiority, or inert environment prose

If the project sets another length target in `09-style-guide.md` or the chapter control card, use that instead and record the active target.

If size fails, repair by adding missing scene pressure, consequence, dialogue, or aftershock. Do not add filler just to reach the number.

## Gate 1: Text Hygiene And AI Pattern Scan

Check:

- English quotes in Chinese prose
- unpaired Chinese quotes
- nonstandard quote style when the project locks one quote style
- repeated adjacent lines or duplicated sentences
- chapter number leakage in body text
- excessive em dashes
- dense "not X but Y" / "not only X but Y" contrast shells
- question sentences ending with a period when the project treats this as punctuation drift
- overly neat summary or theme-translation sentences
- static abstract labels replacing action, distance, voice, or consequence
- fixed motif phrases repeated in the same grammar across recent chapters
- project anti-AI profile risks when a profile exists: allowed type-canon terms used as filler, high-risk shells, repeated action inventory, repeated body reactions, fixed motif syntax, and over-defensive flattening

Use `scripts/chapter_lint.py` before manual review when available.
The script only catches measurable patterns. Apply the project anti-AI profile manually for context-sensitive risks.

Detector-facing lint checks (calibrated on Tencent Zhuque segment scores, then re-checked against 360 human chapters; thresholds are CLI flags):

- `dialogue_ratio`: CJK inside quotes over chapter CJK; B below `--dialogue-warn` (0.25). No C by default (`--dialogue-block` 0): human chapters with 2-6% dialogue score fully human, so more talk is a lever for AI-drafted narration, not a craft floor. Review the narration stretches before adding dialogue.
- `stock_gaze_exit` (B): gaze-landing or exit shells such as "目光落在……身上" or "一头扎进"; absent from all 360 human chapter endings
- `opening_recap` (review hint): the first 300 CJK share three or more 5+ character phrases with the previous chapter's last 800 CJK. Rewrite when it restates situation, accounts or looks; leave it when the chapter simply continues the scene (human consecutive chapters share names and places this way about 25% of the time)
- `narration_stretch_share` and `narration_stretch` (review hints): windows of 400+ CJK with at most 5% dialogue; check whether the narration explains, inventories, or holds a silent close-up, and keep counting or progressing action. 60% of human chapters exceed a 30% share, so the share alone is not a defect

Before adding a new detector-facing check, confirm it on segments that were not used to find it; with a few dozen scored segments, single-feature correlations often vanish on new data.

Sentence-shape checks (adapted from oh-story-claudecode, MIT; narration outside quotes only):

- `trailer_ending` (B): trailer or summary shells in the last three body lines ("殊不知", "才刚刚开始", "命运的齿轮", "这一夜注定"); 1 of 360 human chapters
- `voice_label` (B): voice/tone labels such as "声音不高", "说得很平", "语气平静", including "声音不大……却" contrasts; 13 of 360 human chapters use them, so treat it as a project ban, not a universal defect
- `negation_pair` (hint, 3+ per chapter) and `negation_parade` (hint): "没A，也没B" pairs and "没有X，没有Y……" parades; keep a parade when who or what is missing is the point

Human band (`human_band` hint, `prose_metrics` in the report):

- `prose_metrics` measures narration outside quotes: "着", "的", colloquial connectives and "了一下"-type complements per 1000 CJK, sentence and clause length spread, sentence-length median
- with a band file (`<project>/baseline/human-band.json` or `--baseline`), values outside the corpus P5-P95 are marked; the hint fires only when 3 or more metrics are out at once (3.1% of the 360-chapter corpus the default band was built from)
- build a band with `scripts/human_band.py <out.json> <books or chapter files>... --label "<corpus>"`; prefer a corpus of the project's own genre and era, and record it in the label
- the band says how far a chapter sits from that corpus; it is not a target, and a value outside it is not validated as a detector signal

Detector scores are one input. When the project anti-AI profile defines a multi-source acceptance, use it: a revision counts as an improvement only when at least two independent sources improve and none clearly worsens.

Revising a landed chapter against a segment-level detector (learned on Tencent Zhuque; keep tool-specific steps in the project anti-AI profile):

- save the current chapter under `drafts/superseded/` before changing it, and each variant under `drafts/experiments/`
- change only the segments flagged as suspicious; rewriting segments already judged human tends to raise the score
- the detector re-segments after any edit, and a borderline short segment can flip when it merges into a large human segment, so one better score does not show which edit worked; attribute a cause only when several different variants move the same way, and watch the segment that stays flagged across versions
- split a persistently flagged segment into blocks and test a rewrite of each block before landing one
- when a segment stays flagged after four or more wording-level variants, change how the scene is built (how a character enters, who speaks first, the shape of the conflict), or keep it and record the reason in the control card
- when a variant moves a line, action, or object to another character, check it against the cast, plotline, and dynamic-state records before landing
- after landing, run the project's blind review on the old and new versions of the most-changed passages; a detector drop without another source behind it stays a single-source change, and a blind review that points the other way goes to the user

If this gate finds hard blockers, fix them before saving the manuscript into `chapters/`.

## Gate 5: Paragraph And Rhythm Compliance

Check the active `paragraph_mode` from `09-style-guide.md` and the control card.

For `web-serial-natural`:

- most narrative paragraphs should carry `2-4` sentences
- single-sentence narrative paragraphs need a real pressure job
- three or more consecutive single-sentence narrative paragraphs need a merge check
- one speaker's continuous beat, attached action, and short follow-up usually stay together
- blank lines should mark scene, time, point-of-view, speaker, or pressure turns
- punctuation should support rhythm, not replace action or emotional consequence

For `long-paragraph`:

- allow continuous interiority or literary movement
- still break on speaker change, scene/time shift, point-of-view shift, or major pressure turn
- do not let continuity become inert exposition

## Gate 8+: Control Card And Light Continuity

This gate is a fast intent and continuity check. It does not replace final chapter review.

Compare the draft with the current control card:

- did the scene units or pressure units execute
- did the chapter's core goal actually land
- did the required prior debt get answered or consciously deferred
- did the ending hook match the actual ending
- did `forbidden_drift` stay avoided
- did style, paragraph, dialogue, suspense, or authenticity tasks land when active
- did project-specific anti-AI tasks land when the control card named them

Also check:

- emotional state, relationship state, or plot pressure changed from opening to ending
- characters behave within their current relationship and arc phase
- point of view does not solve core moments by reading inaccessible information
- world rules in play do not contradict `02-worldbuilding.md` or the project calibration file
- foreshadows and roadmap obligations are not skipped, paid off too early, or inflated beyond their pressure level
- any high-pressure intimacy, violence, magic, illness, or rule-break scene preserves agency, boundary, consequence, and follow-through

## Pass / Fail Rules

Pre-landing passes only when all active gates are in the pass band:

- `A`, `A-`, or `B`: may land
- `C` or `D`: must repair and rerun the failed gate

If only one localized hygiene issue remains and the fix is deterministic, fix it directly and rerun that gate.

If Gate 8+ fails because the control card was wrong but the draft is better, record this as a positive deviation, repair the control card and roadmap during writeback, and still verify continuity before landing.

## Output Shape

Record a compact pre-landing note in the review report or writing log:

```markdown
## Pre-Landing Gates
- gate_0_size: pass/fail, metrics
- gate_1_text_hygiene: pass/fail, blockers
- project_anti_ai_profile_ran: yes/no/not_applicable
- gate_5_paragraph_rhythm: pass/fail, blockers
- gate_8_control_continuity: pass/fail, blockers
- chapter_lint_ran: yes/no
- landed_to_chapters: yes/no
```
