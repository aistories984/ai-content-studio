# AI Content Studio — project status board

Last updated: November 24, 2026.

**Daily result:** use both this board and [leftoverwork.md](leftoverwork.md). **1. Research → ideas and 2. Comic and screenplay — Done for the selected active-session workflow.** Item 2 finished November 24 after implementation, real-art QA, automated checks and independent final signoff. **Current focus: 3. Production assets — In progress.** Items 3–9 and the real-video acceptance gate remain unfinished.

**Purpose:** one reusable studio that researches promising ideas, uses the YouTube skills and the full AI Director Studio process to create videos for different channels, and helps us measure audience growth, costs and revenue.

**Current position:** the local foundation, Research → ideas, managed comic/screenplay connection, film packages, credit controls, review screens and native temporary-dialogue connection are built. Research uses the active agent's public web tools; saving a dashboard request does not start background discovery. The complete idea → real Google Flow video → final delivery process is unfinished. Release 1 ends with a finished local video and upload materials; you upload manually.

## How to read and update this board

| Status | Meaning |
| --- | --- |
| Done | The specific item in that row is implemented and verified within its stated scope. |
| In progress | Some supporting functionality exists; the remaining work is listed. This does not mean an agent is currently running. |
| Pending | The required connection or functionality is not built yet. |
| Waiting for input | The next dependent action needs a tool choice, real input, access or approval. |

After meaningful work, update the affected row, date and next action here, then update [WORK_LOG.md](WORK_LOG.md) and the detailed [remaining build plan](REMAINING_BUILD_PLAN.md). Mark an item Done only with evidence. Keep unfinished parts separate rather than marking an entire workflow complete because its supporting tools work.

## Build checklist

| ID | What we are building | Status | What is done / what remains |
| --- | --- | --- | --- |
| B01 | Combine Director Studio and YouTube skills | Done | Both sources, skill files, supporting tools and licenses are together. |
| B02 | Preserve the Director Studio SOP | Done | All twelve obligations are mapped; Google Flow is the selected generation provider. This is workflow structure, not a finished video. |
| B03 | Short/long project brief | Done | Topic, audience, style, format and duration are validated and saved. |
| B04 | Combined skill selection and handoff | Done | All eleven YouTube skills are considered, with applicable/deferred reasons and current/historical output evidence. |
| B05 | Six executable YouTube helper tools | Done | Hook, title, edit, chapter, retention and outlier-analysis tools run and save verifiable receipts. |
| B06 | Shared dashboard / HTTP / CLI / MCP | Done | Implemented features share service rules; 41 agent operations, with no agent idea-selection or approval operation. |
| B07 | Research → saved ideas → production brief | Done | Active-session public research, immutable dated reports, actual swipe input/output/resource hashes, original suggestions, human selection, exact brief/handoff/export pins, reload and retries verified. Example with two ideas saved; continuous monitoring stays later scope. |
| B07a | Full premise authoring and creative approval | Done — software | Explicit narrator context and managed premise with actual five-hook/ten-title/pairing helper evidence; exact human review and downstream consumption verified. Pilot creative decisions remain open. |
| B08 | Real ten-page comic creation | Done — active-session workflow | Exact authorized image requests/attempts and real decoded sample/ten-page import, provenance, order/hash checks, actual-art QA display and independent review verified. Pilot art still needs human approval. |
| B09 | Full screenplay and shot packages | Done — software | Approved-comic adaptation, natural shots, frame-based packages, atomic scene activation/history and bounded canonical dialogue drafts verified. Package IDs/order and total runtime lock after activation; pilot approval remains open. |
| B10 | Temporary dialogue, measured audio, tracks and cues | Done | Explicit installed-voice selection, real native Mac speech or supplied agent recordings, measured mix/stems/SRT/cues, guarded source/revision checks and human review are connected and tested. Mac native execution verified; Windows boundary tests mocked. |
| B10a | Final production voice, music and sound mix | Waiting for input | Final voice/style and other audio assets still need selection and approval. QA speech is not the pilot's approved final narration. |
| B11 | Storyboards and clean references | In progress | Versioned import, source pins and review exist; connect actual boards/reference creation. |
| B12 | Blender previs | In progress | Editable-file/preview import and review exist; real Blender creation/execution remains. |
| B13 | Immutable film generation packages | Done | Exact prompts, ordered approved references, settings, source/file hashes and capability observations are saved. Observations do not establish live browser access. |
| B14 | Local credit and recovery controls | Done | Separate human package/spend decisions, cumulative caps, atomic reservations and unknown-result accounting are tested. No paid request is sent. |
| B15 | Package/spend review screens and audit exports | Done | Review exact inputs, cap/allowance/history, refresh saved state, and export film records without lease secrets. |
| B16 | Live Flow capability inspection | Waiting for input | Need supported browser access and direct user sign-in; verify actual account/model/input/duration/output/cost support. |
| B17 | Guarded Google Flow film generation | Pending | Connect the visible browser to the approved package/reservation, single submission, observation and recovery. |
| B18 | Original video download and verification | Pending | Retrieve actual takes, verify complete decodable files, retain original bytes/hashes and correlate provider evidence. A reported download is not a verified file. |
| B19 | Real take-review connection | In progress | Artifact review exists; connect verified originals, generation receipts and scene continuity review. |
| B20 | Final film rendering | In progress | Rough-cut timeline/review/export exist; render the complete MP4 with approved takes, audio, captions and credits. |
| B21 | Manual-upload delivery bundle | In progress | Writing skills exist; connect title/thumbnail, description, eligible chapters/Shorts and archive to the finished video. |
| B22 | Local regression and independent code review | Done | November 24: 239 tests/no skips in 92.493 sec, build, six browser flows and actual-art UI PASS. Final scoped spec/quality review accepted all audio-contract fixes; no open Important/Critical item 2 findings. This is software readiness, not real-video acceptance. |
| B23 | Real twelve-step pilot acceptance | Waiting for input | Depends on production tools/assets, live browser/execution, approved creative versions, exact spending allowance and final playback. |
| B24 | Proposed third repository | Waiting for input | Need its URL and capability review before deciding integration. Nothing downloaded or integrated. |

## Twelve-step production chart

This is the required route. It shows software readiness, not approval of real pilot artifacts. Every creative/spending gate remains human-owned.

```mermaid
flowchart TD
    A["01 Project brief — Done"] --> B["02 Premise and ideas — Active-session software done"]
    B --> C["03 Ten-page comic — Active-session software done"]
    C --> D["04 Full screenplay — Active-session software done"]
    D --> E["05 Scratch audio and timing — Local connection done"]
    E --> F["06 Boards and references — In progress"]
    F --> G["07 Blender previs — In progress"]
    G --> H["08 Pin generation package — Local package built; live compatibility pending"]
    H --> I["09 Approve paid request — Local review and credit controls built"]
    I --> J["10 Google Flow generation — Pending"]
    J --> K["11 Review scene takes — Verification connection pending"]
    K --> L["12 Edit and deliver — Final rendering pending"]

    classDef done fill:#dcfce7,stroke:#15803d,color:#14532d
    classDef partial fill:#fef3c7,stroke:#b45309,color:#78350f
    classDef pending fill:#f1f5f9,stroke:#64748b,color:#0f172a
    class A,B,C,D,E,I done
    class F,G,H,K,L partial
    class J pending
```

Golden rule: preserve all twelve obligations, exact-version approvals, source pins, leased handoffs, prior versions and stale-work invalidation. No silent approvals, provider substitutions or paid retries. Use relevant YouTube skills with actual saved outputs consumed downstream.

## After Release 1

| What we want later | Status | Work required |
| --- | --- | --- |
| Separate channel profiles | Pending | Save each channel's niche, audience, language, voice, style and formats; isolate assets/context. |
| Multiple YouTube / TikTok / Instagram accounts | Pending | Authorized account connections and explicit destination isolation. |
| Automatic upload and scheduling | Pending | Platform adapters, permissions, reviewed publishing decisions, duplicate prevention and receipts. |
| Continuous trend monitoring and notifications | Pending | Recurring research jobs and saved opportunity updates. |
| Comments, retention and channel-audit feedback | Pending | Skills exist; connect actual channel data and feed results into future production. |
| Business performance tracking | Pending | Measure production cost/time, reach, conversions and attributable revenue. |
| Unattended operation | Pending | Worker, scheduling, monitoring and interruption recovery after the active-session flow is proven. |

## Pilot and inputs still needed

**Selected:** a 24-second illustrated Short about a robot learning to garden, in English. This is one test project and does not restrict future channels or niches.

| Input | Status |
| --- | --- |
| Topic, Short format, 24-second duration, illustrated style, English | Done — user selected |
| New English fiction-narrator context mode | Done — user selected; specific pilot tone/casting still needs review |
| Audience, exact voice direction and quality expectations | Waiting for input |
| Image/page route | Active-agent imagegen or supplied-file import connected; exact pilot art awaits human approval |
| Final voice/music/sound and Blender tools or supplied assets | Waiting for input |
| Supported signed-in Flow browser and actual capability observations | Waiting for input |
| Exact creative artifacts, upload permission and credit/attempt allowance | Waiting for input — approve concrete versions/settings before generation |
| Final delivery specifications/location | Waiting for input |

Never store passwords, login codes, cookies or lease tokens in this board. Viral reach and income are objectives to measure, not guaranteed outcomes.

## What we do next

1. Review the local item 2 changes and the [story guide](docs/youtube/STORY_PRODUCTION.md). Active agents author/import; Studio displays exact media and review decisions. No real pilot version was approved for you.
2. On the next work session, start item 3 only: labeled storyboards and clean character/location references, then explicit final voice/music/sound inputs. Reuse the completed story/timing/audio contracts.
3. Continue Blender, live Flow preflight/generation, verified original downloads, final film/delivery and real twelve-obligation acceptance in order.

Fresh November 24 evidence: 239 tests/no skips in 92.493 sec, build, six browser flows, real-art display and final independent scoped signoff. Changes stay local, unstaged and uncommitted. Full automation and the actual pilot remain unfinished.

Development process: BA requirements → PO acceptance criteria → Developer implementation → SDET verification. Work stays on a local feature branch; the user reviews, commits, creates the PR and merges unless explicitly authorizing a specific action later.

Evidence: [combined validation](docs/COMBINED_VALIDATION.md), [local review](docs/sdlc/05-LOCAL-REVIEW.md), [Flow film contracts](docs/FLOW_FILM_WORKFLOW.md). Detailed tickets and technical dependencies remain in [REMAINING_BUILD_PLAN.md](REMAINING_BUILD_PLAN.md).

Editor maintenance, November 6: Python workspace defaults now point at the verified project `.venv` containing FastAPI/TestClient. If VS Code cached another interpreter, use **Python: Select Interpreter** and choose the project `.venv`. This is an editor configuration fix; it does not change production automation status.

### November 10, 2026 — Resumed item 2

- Preserved all local work and real ten-page QA artwork. Backend review found two remaining correctness/boundary issues; fixing and reviewing them comes before the dashboard and final checks. Item2 remains In progress, items3–9 unfinished. No new pilot approval, credit spend or Git publication.

### November 12, 2026 — Final item 2 integration checks

- Exact historical-version review under a conflicting artifact search was reproduced, fixed and accepted by the independent reviewer.
- Fresh 227 Python tests, build, six browser flows and actual ten-page artwork display passed.
- Final review found one grouped screenplay→audio mismatch: title, per-package dialogue count and UTF-8 size limits must agree before approval. One combined fix is in progress; item2 stays In progress until its verification and review pass. Items3–9 remain unfinished.
- All changes stay local, unstaged and uncommitted. No user pilot approval or Flow generation.

### November 24, 2026 — Comic and screenplay completed

- **Status:** item 2 Done for the selected active-session software workflow. Item 1 remains Done; items 3–9 remain unfinished. No work on item 3 was started.
- **Built and reviewed:** project-local narrator context; premise with retained actual `yt-script` hook and `yt-package` title/pairing outputs; authorized sample and ten real comic pages; approved-comic screenplay; timed natural shots and 2–15-second packages; atomic human-approved scene activation, revision history and canonical scene-local audio drafts. Dashboard shows media/evidence and exact-version review; active agents author/import through the shared interfaces.
- **Final fix:** screenplay save and approval now reject packages that would violate downstream audio title, line-count or UTF-8 limits. Exact content is preserved. One shared projection/validator reserves 4,096 serialized bytes per package for aggregate explicit casting/pacing/recording-path growth; unusually long controls receive an actionable error. Original final reviewer accepted all three cases with spec/quality PASS and no new findings.
- **Fresh checks:** 239 Python tests, no skips, 92.493 seconds; production build; all six isolated browser flows; retained ten-page actual-art display and three canonical dialogue drafts on desktop/mobile. Evidence: `docs/COMBINED_VALIDATION.md`, story plan and SDD reports. Existing Starlette/httpx deprecation warning remains nonblocking and unsuppressed.
- **Limits:** after first screenplay approval, ordered package IDs and total runtime stay fixed; incompatible revisions require a new project. Technical QA decisions are not real pilot creative approvals. Final voices/music/boards/Blender, live Flow/download/render and real-video acceptance remain unfinished.
- **Runtime/Git:** Studio reopened at http://127.0.0.1:8767 without seeding; both existing projects preserved, no active jobs, 41 agent operations. All changes remain local, unstaged/uncommitted on `feature/flow-video-automation`, user HEAD `bbf8ea4`; no provider call, credit spend, upload or Git publication.
- **Exact next step:** item 3, Production assets. Reuse the accepted story/timing/audio contracts; first define and implement labeled boards and clean character/location references plus explicit final voice/music/sound choices. Preserve all twelve Director Studio obligations. Do not rebuild item 2 or regenerate saved QA art.

### November 24, 2026 — Whole-project roadmap discussion

- Reviewed the current handoff, both trackers and remaining R1/later-release scope at the user's request. No code changes, new goals, tests or production actions in this discussion.
- Items 1–2 are Done for active-session software; items 3–9 remain unfinished. Some supporting review/import/credit tools already exist within unfinished rows. Actual pilot creative decisions remain open.
- Immediate next work is item 3, Production assets: labeled boards, separate clean character/location references, explicit final voice/music/sound inputs and reviewed timing/source links. No item 3 implementation started.
- First-release completion requires the real 24-second English robot-gardening pilot through all twelve Director Studio obligations, actual Flow takes and verified final delivery; upload stays manual. Full long-term scope also needs channel profiles, multiple accounts, publishing/scheduling, ongoing trend research, feedback/business metrics and unattended operation.
- Keep the user-owned local Git workflow; use relevant YouTube skills and preserve approval/spend controls. No completion percentage assigned because the remaining items have different effort and live dependencies.

### November 24, 2026 — Production assets started

- User explicitly selected item3. Reviewing existing screenplay/audio/boards/reference/film contracts and preparing the scoped implementation design; no product code or real media generated yet. Item2 remains Done; items4–9 remain unfinished.
- User wants a specific voice/music service; requested service names, never credentials. Provider execution/final pilot choices stay pending; reversible shared contracts/import/review work can continue.
- Preserved feature branch/userHEAD/all local work and baseline snapshots. No staging/commit/push/PR/merge, user project approval or paid generation. Resume from .superpowers/sdd/2026-11-24-production-assets/progress.md.
