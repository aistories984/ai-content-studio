# Comic and screenplay implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans. Track actual steps below; no automatic Git actions.

**Goal:** Complete item 2's reusable active-session premise → calibrated ten-page comic → approved-comic screenplay → timed scenes/audio-draft connection, with actual art evidence and separate director decisions.
**Architecture:** Explicit immutable managed-story enrollment on eligible Google Flow films. Focused StoryService/contracts own structured evidence, requests/attempts, images and screenplay plans; small Store transaction hooks enforce managed registration/review and activate scene plans only on human approval. Existing manual/Wan/sprite workflows remain compatible and visibly unverified for this new path.
**Tech stack:** Existing Python, SQLite, FastAPI, Pillow, fixed YouTube helpers, React/TypeScript and Playwright. Active agent uses built-in imagegen; no app model worker or new provider SDK.
**Spec:** docs/superpowers/specs/2026-11-08-story-production-design.md, approved R1 design and R1-006.
**Authorization:** User explicitly asks finishing item2; existing R1 active-session implementation direction is authorized. User selected new English fiction narrator. Exact production art/request approvals remain director-owned. No extra permission gate for reversible engineering.

## Global constraints

- Preserve all twelve Director Studio obligations, Google Flow selection and exact-version human creative/spending gates.
- Use director-studio, yt-script, yt-package, hooks.json and catalog. Reuse actual selected research; no fabricated metrics/voice history.
- Project-local new English fiction-narrator context; do not create a global voice profile or silently set installed speech casting.
- Active agent writes/generates; app coordinates. Built-in imagegen produces actual art; existing files may be imported with honest provenance. Never claim an earlier external generation was reserved by a later database attempt.
- Explicit immutable managed enrollment only before approved story stages/scenes. Legacy/manual readable and marked structured production unverified, never silently migrated.
- Managed required primary artifacts cannot bypass service receipts through generic add/register/review. Notes/manual workflows remain compatible. No fake metadata establishes managed evidence.
- Leased agent mutations; strict bounded finite payloads, safe IDs, exact source/file/helper/context/research pins and latest-version guards rechecked atomically. Tokens/private host paths must not be saved/exported.
- Exact image requests authorized through human review, separate from Flow credits. Begin attempt before generation, unknown outcomes block retries. Supplied-file imports labeled honestly. Sample approval does not complete comic.
- Ten ordered, fully decoded, nonflat/nontransparent, distinct-pixel readable-size PNG/JPEG/WebP pages. Technical decoding cannot prove semantic quality; human reviews real pages.
- Screenplay frames are half-open integers at30fps; shots and packages separately cover timeline; package lengths2..15whole seconds. All ten page IDs used. Dialogue stays within one package; no silent trimming. Planned speech estimate150wpm is not measured audio.
- Screenplay drafts/rejections leave active scenes intact. Human approval atomically creates/updates complete scene mapping/history. Stable ordered package IDs after first plan; explicit topology conflicts instead of silent scene deletion.
- Compatible script revisions may invalidate approved downstream work; preserve history/IDs/film cost ledger. Reject stale scene snapshots and active work, not approved downstream alone.
- Native audio receives approved screenplay dialogue/timing with explicit blank voice selection and dirty-edit/async guards. Managed render verifies canonical screenplay/draft; manual blank-source behavior preserved.
- Feature branch feature/flow-video-automation, baseline userHEADbbf8ea4. Leave all changes unstaged/uncommitted; no push/PR/merge/discard/cleanup.
- Tests isolated from user projects. Real generated QA art is not approved pilot output. User owns exact pilot creative decisions and future Flow allowance.

## Review focus

1. Forged receipt/metadata, unrelated helper results or changed local source files must never enable managed approval or next-stage production.
2. Ten MIME filenames, repeated/flat pixels and source-path substitution must not pass as a real comic.
3. A rejected draft, stale scene snapshot, concurrent approval or failure midway through package activation must never partly mutate scenes or approve a wrong version.
4. Approved downstream work must become stale on compatible script revision without deleting history or bypassing spending commitments.
5. Missing installed voice, blank optional direction, dirty audio source, delayed project/scene responses and old manual projects must remain usable/honest.

## Task 1: Managed story core, shared interfaces and source-to-audio contracts

Files: create studio/story.py, studio/story_contracts.py, tests/test_story.py and tests/test_story_api.py (split focused tests if clarity benefits); modify studio/store.py, studio/production.py, studio/agent_tools.py, studio/app.py, studio/audio.py and tests/test_agent_mcp.py only as required.
Consumes: existing Store artifact/lease/check/review/scene semantics, existing skill_runner.run_tool and receipt verifier, ResearchService project pins and AudioService guarded source.
Produces: exact StoryService interfaces from spec plus narrow Store hooks; add all agent wrappers except approval; HTTP contracts and example source shapes written to task report for UI.

Binding interfaces:
- start_story(project_id, context, expected_revision, task_id=None, token=None) and get_story(project_id).
- save_story_premise(project_id, source, task_id, token).
- save_story_image_request(project_id, source, task_id, token).
- begin_story_image_attempt(project_id, request_version_id, task_id, token).
- record_story_image_attempt(project_id, attempt_id, result, task_id, token).
- register_story_images(project_id, source, file_paths, task_id, token).
- save_story_screenplay(project_id, source, task_id, token).
- get_story_audio_draft(project_id, scene_id).
- Agent start mutation requires a live matching premise lease; director enrollment can use protected HTTP without inventing approval. Every other agent mutation requires exact current matching stage lease.
- Use source envelope {artifact_id?,expected_version?,...structured content}; source files/receipts and returned story state are strict server-generated. Select one minimal documented JSON shape for each role from spec, enforce it and put full fixtures/examples in developer report. UI consumes actual shape, never guesses.
- GET /api/projects/{id}/story; POST /api/projects/{id}/story/start; POST /api/projects/{id}/story/premise; /image-requests; /image-attempts; /image-results; /images (multipart controlled uploads); /screenplay. GET /api/projects/{id}/story/audio-draft?scene_id=... . Strict exact-ID envelopes, finite bounded JSON. Director image-request authorization uses existing human artifact review, never agent approve endpoint.
- Save operations register and may submit passing artifacts for human review; return review_required explicitly. Never approve or mark creative stages complete. State/renderers expose pending vs approved current versions.
- Context, structured source JSON, actual helper receipts and readable documents retained as immutable attachments. Readiness includes current approved pins, stage-specific requests/attempts/versions, active scene map and blockers. Export story-production.json without tokens/host paths.
- Narrow Store integration must bind managed service receipts atomically with version registration; validate managed artifact and exact sources during generic checks/review, revalidate inside approval transaction; reject arbitrary new/manual scene mutations that detach managed mapping. Do not rewrite legacy fixtures to bypass guards.
- Five hooks must match actual helper input/result; ten titles plus selected title/thumbnail pairing use existing helpers and retained verified receipts. Show top2hook/top3title panels, chosen formulation and heuristic boundary.
- Image generation attempts/request authorization held separate from later Flow paid ledger. Record failed/unknown outcomes and block unsafe retries; strict request revision/source guards. Imported QA assets may be declared supplied/imported with original generator/prompt evidence, not retroactive generation-reservation claims.
- Scene activation at human script approval only; stable IDs, before/after history and exact expected snapshots, same-version reapproval idempotent. Approved downstream version staleness required.
- Scene-local audio drafts preserve actual canonical dialogue/action/shot intersections, target length, permanent character/color IDs, fps30; voice empty until explicitly cast. Existing AudioService must fail on a substituted managed script/direction/scene draft while permitting voice and documented rate choices.

Steps:
- [x] Read spec/targeted contracts and write meaningful RED service/API tests before implementation.
- [x] Implement enrollment, managed artifact integrity/receipt guards and actual helper-backed premise.
- [x] Implement persisted exact image requests/authorization/attempts, sample and ten-page actual-file registration with source/provenance checks.
- [x] Implement screenplay contract/rendering, atomic on-review plan activation/revision/staleness and editable canonical audio drafts/guard.
- [x] Wire shared HTTP/CLI/MCP/export/production handoff and update exact tool-count test.
- [x] Run focused tests and full existing Python regression with installed ffmpeg/ffprobe PATH. Cover all five Review Focus classes, wrong IDs/claims/pins, rollback/currentness and legacy compatibility.
- [x] Write task-1-report.md with exact JSON examples, signatures/routes/returned shape, RED/GREEN evidence, test logs and concerns. No Git actions.

## Task 2: Story production UI, audio handoff and full browser evidence

Files: create src/StoryProduction.tsx, scripts/check_story.cjs, docs/youtube/STORY_PRODUCTION.md; modify src/main.tsx, src/styles.css and docs/AGENT_INTERFACE.md.
Consumes: Task1 actual service report/state/API and existing project review/media controls.
Produces: eligible Flow project can explicitly start managed story; displays ordered state/real artifacts/helper evidence/requests/attempts/active plan; operator can submit/import authored JSON and generated image files through shared guarded APIs, review exact versions and reach nonblank screenplay audio drafts.

- [x] Write real disposable-server Playwright RED before product code.
- [x] Add guided-story workspace alongside ProductionHandoff, clear manual/unverified vs managed state, project-local voice/context editor and explicit start action. No silent enrollment of existing projects.
- [x] Expose structured source authoring/import examples and current-stage actions, sources/helper panels, exact image request authorization and real attempt states. Reuse human review controls; no paid/image call launched by dashboard. Do not ask user to inspect internals unless needed for active-agent handoff.
- [x] Show calibration sample and ten ordered readable pages, complete screenplay with on-screen/dialogue/shot/package timing, pending vs approved plan and real blockers. File upload accepts controlled browser files, not host path text.
- [x] Load managed audio drafts in existing audio modal, keep voice unselected, preserve dirty edits and guard stale project/scene fetches. Manual projects retain previous blank source.
- [x] Build stable frontend then run full story browser flow: start/request/premise/helper evidence→human premise approval→authorized sample import/approval→authorized ten real test-page import→human comic approval→script draft (no scenes)→human script approval→scenes→nonempty audio draft/explicit voice. All later gates remain incomplete.
- [x] Cover rejected/pending script, changed source/currentness, duplicate actions, malformed inputs, default/blank required fields, async refresh/scene switches, desktop/mobile/no pageerrors. Use labeled image fixtures, no user data/paid calls.
- [x] Run prior browser regressions and write task-2-report.md with RED/GREEN/build/screenshots/commands/limitations. Save plain usage docs. No Git actions.

## Task 3: Real art connection proof, final review and both trackers

Root owns actual imagegen QA assets and documentation/status; use service APIs after Task1/2 stable.
- [x] Generate/retain real ten-page QA comic artwork using built-in imagegen with exact prompts and original bytes; inspect readability, ordering and character continuity. Already-generated art imports must be honestly labeled; do not invent earlier request authorizations.
- [x] Use isolated labeled QA project and concrete review decisions to import actual sample/pages, register actual authored premise/helper results and adapted screenplay; demonstrate scene/audio drafts, hashes and source chain. Never label QA approvals as user's pilot decisions.
- [x] Verify final full Python/build/relevant browser evidence and independent scoped/final integration review; fix important findings with regressions.
- [x] Update BOTH leftoverwork.md copies and PROJECT_STATUS.md, remaining plan, work logs, backlog and validation. Item2 Done only for the verified active-session software path; disclose locked postapproval package topology and other material limits. Real pilot creative gates remain unapproved.
- [x] Leave all changes local, unstaged/uncommitted, preserve logs/ledgers/art and stop before item3.

