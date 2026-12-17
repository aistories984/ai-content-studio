# Production assets implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Track actual steps; user overrides automatic Git actions.

**Goal:** Complete the reusable active-session item3 software connection from approved screenplay/measured timing to real labeled boards, separate clean references and independently reviewed final-audio choices/imports.
**Architecture:** One focused ProductionAssetsService over existing Store, StoryService/AudioService/FilmService contracts. Trusted receipts bind immutable manifests/media to scene sources; active agents create/import, Studio presents exact review. Preserve all12DirectorStudio obligations with GoogleFlow, no provider calls in the application.
**Tech Stack:** Existing Python3.12/SQLite/FastAPI/Pillow/wave/FFmpeg, React/TypeScript and Playwright; no new dependencies or model worker.
**Spec:** docs/superpowers/specs/2026-11-24-production-assets-design.md. Parent approved R1 design:2026-11-03-flow-video-r1-design.md; ticketR1-007. Read the scoped spec, not old full-repository audits.
**Authorization:** user explicitly chose Production assets now, previously approved R1 active-session agents and BA→PO→Developer→SDET. Reversible local engineering is authorized. User wants specific voice/music service(s); names are pending. Provider-specific execution and real creative/rights/spend decisions remain blocked on those actual inputs, not on software work. No extra user approval for routine implementation choices.

## Global Constraints

- Only item3 this session. Research/item2/temporary audio are accepted; reuse them. Item4Blender, liveFlow, downloads/finalfilm and realpilot acceptance stay unfinished.
- Work in existing feature/flow-video-automation at userHEADbbf8ea4 with previous local edits. All new changes unstaged/uncommitted. No commit/push/PR/merge/discard/cleanup. Snapshot baseline under .superpowers/sdd/2026-11-24-production-assets/before; ignored actual-art/evidence preserved.
- Full12diagram obligations, exact human approvals, leases, source/file hashes, version history, stale invalidation and separate allowances persist. No agent approval tool. No user project mutations during tests.
- Explicit managed-story Flow scope only; manual Flow/Wan/sprite retain existing behavior. Required boards need trusted assets receipts, caller metadata cannot enroll or forge provenance. Supporting refs/requests/finalaudio cannot complete boards.
- Reuse actual approved yt-script/yt-package receipts/opening/pairing in asset handoff; do not rerun or force unrelated skills. Imagegen generation requires exact authorized request and pre-call record; supplied files declared honestly.
- 30fps, half-open shot frames,2–15second packages/max450frames; derive intersections, never round away a crossing shot. Characters remain canonical permanent IDs; absent categories have reasons.
- Safe IDs1–64; finite sourceJSON1MiB;32sourcefiles,25MiB/image,200MiB aggregate submission,100Flowrefs. Fully decode bounded images; no flat/corrupt/review-as-clean or duplicate-slot substitutes. Reuse across scenes is exact-approved identity reuse through a scene-local clean receipt.
- Output-byte claims are not verified success. Returned/unknown attempts block duplicate calls across request revisions; register each output, mark succeeded only after all reserved outputs verified. No retry or provider substitute from callback/import failure.
- Final audio independently reviewed at boards scope; mandatory audio remains measured scratch. Supplied mono48kHz16bitPCM WAV,1600samples/frame. Bind every spoken line exactly once, preserve originals/overruns, derive measured audition/stems/cues, rights/provider/voice/omissions explicit. Never label temporary QA speech as final pilot selection.
- No new item3 JSON/text/export fields echo local paths/tokens/provider credentials. Existing original scratch archive behavior/hashes preserved; historical provenance path limitation disclosed when relevant.

## Review Focus

1. Different scene/late UI fetch/expired lease or changed active screenplay must not publish wrong-source output; test and guard both registration and transactional approval.
2. Same rendered pixels re-encoded, mislabeled clean/review files or an arbitrary approved note/previs must not become a clean Flow input; test role receipt/order/hash checks.
3. Tool result arriving after request revision, one returned batch imported across two roles and repeated result/import calls must preserve one attempt without duplicate generation or partial trust.
4. A shot crossing package boundaries, offscreen narrator and deliberately silent scene must retain exact frame coverage/identity and measured timing, never demand an invented visual speaker.
5. A valid WAV header with truncated PCM, overrun line, missing licensed voice/music decision or tampered derived stem must not pass final-audio review; preserve diagnosis/original bytes.

## Task 1: Asset contracts, shared service and executable handoffs

Files: create studio/production_assets.py, focused studio/asset_contracts.py (or equivalent narrowly named pure module), tests/test_production_assets.py and tests/test_production_assets_api.py. Modify only necessary Store/AudioService/FilmService hooks, studio/agent_tools.py, studio/app.py and production.py; avoid rewriting accepted story or scratch behavior.

Consumes: explicit managed-story enrollment and approved active package map; canonical screenplay/StoryService audio projection; current approved measured AudioService artifact and genuine job/bundle evidence; Store leases/currentness/review/files/optimistic versions; actual selected hook/title/thumbnail evidence; FilmService exact prompt/clean indices/order.
Produces: ProductionAssetsService(store), six shared HTTP/CLI/MCP methods from spec: get_production_assets(project_id,scene_id); save_asset_image_request(project_id,scene_id,source,task_id,token); begin_asset_image_attempt(project_id,scene_id,request_version_id,task_id,token); record_asset_image_attempt(project_id,scene_id,attempt_id,result,task_id,token); register_asset_visuals(project_id,scene_id,source,file_paths,task_id,token); register_final_audio(project_id,scene_id,source,file_paths,task_id,token). HTTP base/api/projects/{project}/production-assets/{scene}, strict JSON image-requests/image-attempts/image-results and multipart visuals/final-audio. No public approval operation.

- [ ] Write focused tests FIRST and record genuineRED for missing trusted asset service/handshake. Reuse labeled technical story fixtures and actual AudioService measured outputs, not fake generic timing flags. Run via `.venv/bin/python -m unittest discover -s tests -p 'test_production_assets*.py' -v`.
- [ ] Implement bounded pure manifest/projection/media contracts, exact role/kind/stage and context fields from spec. Decode/capture images, deterministic native caption strip/contact sheet with original art preserved, exact shot intersections and identity/clean reference map. Supply one complete ordinary fixture/example per six-operation interface for Task2.
- [ ] Implement durable image request/attempt/output-binding and clean/storyboard registration, immutable source files/receipts, exact optimistic revisions and source recheck inside registration/review. Returned-digest JSON stays unverified until every required output is captured; cross-role import, unknown across revisions, consumed terminal result/idempotency and safe failure cases pinned by tests.
- [ ] Implement verified final-audio import/rights/provider/voice intent and sample-accurate audition/stems/cues independently of storyboard completion. No new cloud voice/music adapter. Silence valid only for canonical silent dialogue or explicit music/sound omissions. Preserve overruns as retained unapproved material; never crop/stretch/substitute canonical content.
- [ ] Integrate narrow managed registration/check/submission/approval/stale hooks and scene boards revision/reconciliation leases. Sources bind real measured canonical timing; corrupt/missing mix/cue/stem/source rejects. Test generic forgery/director HTTP bypass, wrong scope/types/booleans/oversized arrays, stale sources/lease, atomic no-partial write and race guards.
- [ ] Restrict managed FilmService ordered refs to approved scene-local clean receipt tuples and board-approved role/order. Test labeled boards, arbitrary note/previs clean-index spoof, reordered refs, changed bytes and positive approved clean handoff. Existing manual/Wan/sprite regressions preserved.
- [ ] Expose strict shared interfaces/progress and portable item3 manifest export, bounded multipart with no browser hostpaths and closed files on failure. API/MCP parity, no approval operation, source/claim tokens absent from state/export, legacy original file hashes preserved.
- [ ] Run focused GREEN and appropriate existing story/audio/film/MCP regressions. Root owns escalated native execution if required; do not launch duplicate pending tools. Save task-1-report.md with changedfiles/signatures/examples/commands/exactresults/remaining concerns, then freeze for scoped spec+quality review.

## Task 2: Production-assets dashboard and normal browser workflow

Files: create src/ProductionAssets.tsx, scripts/check_production_assets.cjs, docs/youtube/PRODUCTION_ASSETS.md; small necessary changes src/main.tsx/src/styles.css/docs/AGENT_INTERFACE.md and interface examples. Consume Task1's actual report/state/source examples before coding; do not guess schemas.
Produces: scene-scoped asset workspace exposing exact source context, readiness/blockers, current/history, image requests/attempts, real labeledboards and clean files/identity/role order/prompt, final-audio choices/rights/omissions/playback/cues and exact-version review links. Active agents author/import through shared interfaces; normal UI uses safe controls, no private lease/path forms. Preserve unverified/manual distinction.

- [ ] Write disposable-server browser RED first. Test normal managed entry after approved timing; not a static mocked-only widget.
- [ ] Implement focused component using generation/selection guards and existing protected request helper. Keep dirty local input and delayed old-scene/project responses from overwriting selection. Exact review clears conflicting filters and targets the requested historical version.
- [ ] Show actual source/clean vs labeled media and readable frame/identity annotations; audio roles visibly temporary vs final, pending provider/rights and exact omissions; board approval independent of unresolved finalaudio. No paidgeneration or implicit human decisions.
- [ ] Shared-interface fixture drives actual requests/multipart import/human reviews, partial returned batches/reload/unknown state, finalaudio supplied/silent/overrun/error and safe scoped source guards. Verify scene switching/history, desktop/mobile/no overflow/pageerrors and no Blender/later stage approval.
- [ ] Write usage/examples with exact installed CLI/MCP/HTTP contracts, supported WAV format/rights, live service adapter limitations, how to resume/import/review and what remains. Build stable frontend and execute new full browser flow; root runs prior regression browsers after freeze.
- [ ] Save task-2-report.md and freeze code/build; independent scoped spec+quality review before Task3 closure.

## Task 3: Real media QA, final review and honest checklist closure

Files: isolated .tools/assets-qa scripts/evidence, existing validation/status/remainingplan/worklogs/backlog; never main studio-data or original .tools/story-qa mutation.

- [ ] Reuse copied real10page QA story and approved current screenplay. Root already created independent copy and real measured temporary Samantha QA audio in3scenes; source `.tools/assets-qa/timing-evidence.json`. Not final pilot choices.
- [ ] Through actual shared operations, create/register/review real clean reference(s) and labeledboards from genuinely authorized imagegen or honestly supplied art. Preserve exact prompts/attempts/returnedfile evidence and original bytes. Do not relabel comicpages as clean files. New imagegen proof requires actual pre-call attempt; mock responses are contract proof only.
- [ ] Verify explicit QA-only authored/licensed PCM imports, rights/voice/music/sound decisions or intentional omissions, measured playback/sync and portable manifest/archive reconstruction. Actual pilot service outputs/approvals remain pending if user has not supplied them; never mark that requirement done from QA.
- [ ] Root runs full Python suite/build/new+prior browser flows, actual media dashboard/read-only desktop/mobile inspection and independent final whole-item review. Address findings with focused regression/review under SDD caps.
- [ ] Update both leftoverwork.md copies, PROJECT_STATUS.md, remainingplan/backlog/validation and both worklogs with implemented scope/evidence/blockers/exactnextstep. Item3 only Done when its defined software acceptance passes; unfinished provider-specific/pilot decisions explicit. If blocked by missing services/media, leave item3 Inprogress/Waiting for input and stop only dependent actions.
- [ ] Keep branch/all files unstaged/uncommitted; preserve ignored review/media evidence; stop before item4.
