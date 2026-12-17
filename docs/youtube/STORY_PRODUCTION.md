# Managed comic and screenplay production

Open an eligible Google Flow film project and find **Story production**. Existing projects stay manual until explicitly enrolled. Their label is **Manual story workflow — structured production unverified**. Projects that already have scene packages or approved primary story artifacts need a separate project for managed production.

Enter the new English fiction narrator direction and its provenance, confirm the immutable project-local context, then choose **Start managed story**. This saves storytelling direction, not an installed speech voice. Enrollment cannot be silently changed or disabled; use another project for a different narrator context.

## Work with the active session agent

Choose **Copy stage brief for agent** and give it to the active agent session. The brief contains project/source identifiers, selected skills, required inputs, intended outputs, blockers and human review gates. It contains no private lease credentials. **Refresh story** reloads saved work. The dashboard does not start a model worker, run paid image generation, or author fiction from a browser button.

The agent uses the existing shared CLI, MCP or guarded HTTP API to author and import sources. The normal dashboard does not require JSON or host filesystem paths. Advanced handoff details are collapsed for operators who need them. Read [Agent interface](../AGENT_INTERFACE.md) for exact actions and import boundaries.

The sequence is:

1. The agent prepares a complete premise, permanent cast, five hook candidates and ten title candidates. Actual local `yt-script` hook scoring and `yt-package` title/thumbnail helpers run and their receipts are retained. The workspace shows the top two hooks, top three titles, selected hook/title/thumbnail and exact downloadable evidence. These scores are heuristics, not measured audience metrics or predicted views.
2. Open the exact premise version, read its preview and helper evidence, then use the existing human review controls. Approval allows preparation of image work; saving alone advances no gate.
3. Review the exact calibration image request: prompt, style/cast locks, reference image hashes, expected output, tool identity and allowance. Approval authorizes that request version only. The active agent records an attempt before generation, then records the observed result. Unknown outcomes must be reconciled before retry. One reviewed request permits one attempt; additional attempts require a new reviewed request revision. A supplied-file import instead retains the original generator/prompt/file evidence and does not claim a past generation reservation.
4. Review the actual calibration sample image separately. A sample does not complete the comic gate.
5. Review the ten-page request, then all ten images in reading order. Open images at full size as needed. Technical decoding, minimum size, opacity, hashes and duplicate-pixel checks cannot establish story quality or character continuity; those require human review.
6. Read the screenplay's complete beats, on-screen action, spoken text, narrative scenes, natural shots, package timing, dialogue/action slots, adaptation, payoff and closing ask. It consumes the selected scored hook and all ten approved pages. Natural shots can cross production package boundaries; dialogue slots cannot. Planning uses integer half-open frame intervals at 30fps, and packages span 2–15 whole seconds. Planned runtime and speech estimates are not measured audio duration.
7. Human approval of the exact screenplay atomically activates the scene packages. Saving or rejecting a screenplay draft creates no scenes. A pending/rejected compatible revision leaves the existing approved plan usable. Approved activation history preserves package-to-scene mapping and previous snapshots. Once active, package topology and total runtime require a separate project to change.
8. Open **Scratch audio**. Managed projects load the selected package's canonical dialogue, shots, actions, cast and direction from the approved screenplay. Voices start blank. Choose installed voices only for characters who actually speak; visual-only cast needs no voice. Deliberately silent packages have no dialogue lines and can produce measured silent PCM. Manual projects retain the blank scene template.

Changing packages or refreshing must not replace dirty audio edits. When preserved edits no longer belong to the selected package, generation is disabled; use **Discard edits and load approved scene draft** to replace them explicitly. Delayed responses from an earlier scene are ignored. Managed dialogue/timing/direction changes belong in a screenplay revision; the backend verifies the canonical draft again when rendering.

## Scope and remaining gates

The workspace displays current blockers, source status, exact request and attempt history, pending vs approved screenplay, and activation history. **Open exact version for review** uses the same human review surface as other deliverables. Historical versions remain available from each artifact's source/history disclosure. Approving a new version rechecks its current upstream evidence; stale inputs block downstream work.

Google Flow remains the selected film provider. Story approval and scratch audio do not complete boards, Blender work, video generation, film credits, continuity review, delivery, posting or growth measurement. Image allowances and image attempt history are separate from Flow film allowances. Do not claim end-to-end automation, revenue or viral reach from a story draft or this interface.

## Advanced source and upload contract

Managed writes require a live matching project-stage lease from the agent interface. Use `premise`, `comic` or `script` as appropriate; do not put tokens in story text, prompts, provenance, screenshots or copied briefs. There is no browser claim endpoint or director approval tool.

Every source has `schema_version: 1` and the exact enrolled `context_sha256`. Premise has audience/logline/cast, conflict/beginning/change/ending/emotional intent, target seconds, five hooks with formula IDs and selection, ten titles and selection, thumbnail fields and an optional research pin. The service creates helper evidence and canonical readable attachments; callers cannot fabricate those fields.

Image requests pin approved premise (and sample for ten pages), ordered entries (`page_id`, `ordinal`, `beat`, exact `prompt`, `reference_pins`, `expected_format`), style/cast locks, tool, attempt ceiling and allowance. The tool is `active-session:imagegen` or `supplied-file-import`. The required `origin` field is null for a generated request; supplied imports include its original generator, prompt evidence and file evidence. Image sources pin the exact request version, premise/sample, attempt ID where applicable, ordered pages (`page_id`, `file_index`, `beat`, `continuity`) and provenance. Source/readable attachments occupy file indexes 0 and 1; uploaded page images begin at 2.

Screenplay sources pin premise/sample/comic and include cast IDs, page-linked beats, narrative scenes, natural shots, packages, lines, actions, selected hook/explanation, payoff, closing ask, adaptation notes, planned seconds, fps, expected scene snapshot and generation direction. Compatible revisions also supply `artifact_id` and `expected_version`. Obtain live state rather than reusing example IDs.

Each package must also fit the scratch-audio contract before screenplay registration and again at approval/retrieval: a nonblank title of at most 160 characters, at most 100 dialogue lines, and an exact canonical projection of at most 45,904 serialized UTF-8 bytes, counting a reserved 64-character revision ID. This includes cast names/colors, shots, action labels and generation direction; character counts alone do not establish the byte limit. Nothing is truncated or removed to fit. A failure names the package so the agent can revise the screenplay before review.

The remaining 4,096 bytes of the existing 50,000-byte audio envelope are reserved per package for the aggregate serialized growth from explicit voice selection, optional pacing fields and optional verified PCM recording paths. This is one shared allowance across all characters and lines, including JSON escaping and UTF-8 expansion. Managed audio rejects growth above that allowance before opening a job; shorten voice/path values or omit optional pacing fields. Native voice availability and platform-specific rate rules still apply. Canonical text/timing/direction remain locked, voices remain blank until explicitly selected, and a silent package needs no speech voice. Manual/native/Wan/sprite defaults are unchanged.

For HTTP image import, POST `/api/projects/{project}/story/images` with multipart field `payload` containing JSON `{source, task_id, token}` and repeated `files` containing actual ordered browser-selected file bytes. Do not send a host path as text. The server captures and decodes bytes regardless of filename/MIME. Other story write routes use JSON and the same private task credentials. The existing browser session token remains required for HTTP mutations.

## Complete technical examples

For complete executable source shapes, see [the managed story fixtures](../../tests/test_story.py) and [the staged browser/agent example](../../scripts/check_story.cjs). These use labeled technical art and isolated director decisions; they are not approved production media. An active agent must substitute the actual project context, current source hashes, request versions and private live lease. Do not reuse fixture IDs or place lease credentials in saved content.
