# Director Studio — agent interface

Any agent with local shell access can use the CLI. MCP clients can use the same typed tools. Both enforce the same gates and use the same SQLite project records as the dashboard.

Flow film package/accounting operations and their HTTP equivalents are documented in [Flow film usage](FLOW_FILM_WORKFLOW.md). There are now32 shared agent operations; human idea selection and package/spend decisions remain dashboard-only. A reservation or result observation never clicks Generate or verifies an original download.

## Research before project creation

The [Research → ideas operator guide](youtube/RESEARCH.md) describes public-source collection, report JSON and the human selection boundary. These four shared CLI/MCP operations use the same database as the dashboard, without needing a project or production lease:

| Tool | Arguments and result |
| --- | --- |
| `create_research_request` | `payload:{query,categories:[],language,time_window}` → durable pending request |
| `list_research_requests` | No arguments → full requests newest first |
| `get_research_request` | `research_id` → request, reports newest first, selections |
| `save_research_report` | `research_id,payload` → updated request with immutable validated report and actual swipe helper output |

CLI example: `.venv/bin/python -m studio.cli save_research_report --json-file .tools/research-report-request.json`, whose file contains `{"research_id":"research_REPLACE","payload":{...}}`. All clients must share `DIRECTOR_DATA`. The active agent session uses its available public web tools; the service does not fetch sources, scrape, launch background research or independently measure views.

HTTP equivalents: GET/POST `/api/research`, GET `/api/research/{id}`, POST `/api/research/{id}/reports`. Writes retain director-session protection. POST `/api/research/{id}/select` is director-only and requires `{report_id,idea_id,payload:{audience,style,creator_voice?}}`; there is no agent selection operation. Optional explicit `topic`, `format`, `target_seconds` adjustments are accepted in this payload and retained. Human selection atomically creates or reopens the same Flow project and immutable source link; it does not approve stages, spend or publish.

`get_production_handoff` includes `research:{request,report,idea,selection,is_current}` or `null`. `evidence` contains both existing artifact receipts (`version_id,status,receipt`) and research outputs (`source:"research",research_id,report_id,report_sha256,idea_id,evidence_status,result,is_current`). Research entries have no artifact receipt. Treat unranked results as unranked even when a helper output exists; changed tool/skill sources remain historical and block new selection. Project export preserves the exact pin in `research.json`.

Native temporary audio adds `get_speech_capabilities()` and synchronous `render_scratch_audio(project_id,scene_id,source,task_id,token)`. Select an installed voice explicitly; claim the matching ready audio scene after the screenplay is approved. The renderer revalidates source versions/files, direction, scene and target version around rendering and inside registration/submission transactions. It retains mix/stems/lines, cues, SRT, source/timing/evidence and measured engine metadata. Passing timing submits for human review, never approves or finishes the task. Overruns preserve all speech and return needs_changes. An explicit absolute PCM recording may be supplied to this leased agent operation; HTTP director generation rejects local recording paths and remains an asynchronous job. Request sources and logs must not contain lease tokens.

GET `/api/audio-voices` returns platform/engine, installed `{id,name,language}` voices, availability/issues and `temporary_only:true`. POST `/api/projects/{project}/audio` retains `{scene_id,source}` and queued job response under director-session protection. CLI agent rendering is synchronous so work is not abandoned when a short-lived CLI process exits. Native speech has no cloud or credit operation and is separate from final voice acceptance.

## CLI

On macOS/Linux use `.venv/bin/python` instead of the Windows interpreter path below. For example, `.venv/bin/python -m studio.cli list_projects`. All clients must share the same `DIRECTOR_DATA`. YouTube skill selection and supporting-artifact handoffs are documented in [the combined playbook](youtube/WORKFLOW.md).

Run from this repository:

```powershell
.venv\Scripts\python.exe -m studio.cli list_projects
.venv\Scripts\python.exe -m studio.cli get_workflow
.venv\Scripts\python.exe -m studio.cli get_next_action --json-file request.json
```

Example `request.json`:

```json
{"project_id":"project_REPLACE","scene_id":null}
```

Use a real ID from `list_projects`. Prefer JSON files to nested shell quoting. Results are JSON on stdout; failures are JSON on stderr with exit code 1. Do not commit request files containing lease tokens.

## MCP configuration

Configure this stdio server in the agent client of your choice. This is a configuration example; it has not changed your global client settings.

```json
{
  "mcpServers": {
    "director-studio": {
      "command": "C:\\projects\\ai-approval-workflow-dash\\.venv\\Scripts\\python.exe",
      "args": ["-m", "studio.mcp_server"],
      "env": {
        "PYTHONPATH": "C:\\projects\\ai-approval-workflow-dash",
        "DIRECTOR_DATA": "C:\\projects\\ai-approval-workflow-dash\\studio-data"
      }
    }
  }
}
```

For another machine, change the paths. A compatible Python environment must contain `requirements-lock.txt` dependencies. No API key is required for local project coordination. Avoid logging tool arguments containing task tokens.

## Tools

| Tool | Purpose |
| --- | --- |
| `create_production_project` | Validated Flow film brief with format, duration, audience and style |
| `get_production_handoff` | Eligible stage, selected skills, current/historical tool receipts and blockers |
| `run_youtube_tool` | Run one allowlisted local YouTube helper under a live lease; save draft evidence |
| `list_projects` | Project IDs, stages and review counts |
| `get_project` | Direction, scenes, versions, reviews, timeline and work status |
| `get_workflow` | Project's stage definitions and checks; pass `project_id` or `workflow_id` for sprite mode |
| `list_workflows` | Available film and game-sprite workflow modes |
| `get_next_action` | Permitted stage, instructions, approved inputs and feedback |
| `claim_task` | Exclusive 15-minute task lease |
| `heartbeat` | Renew a still-valid lease |
| `get_artifact` | Exact version and registered local file paths |
| `register_artifact` | Copy produced files and save a new immutable version |
| `validate_artifact` | Structural, integrity and dependency checks |
| `submit_for_review` | Put a claimed version into the director's queue |
| `finish_task` | Complete a submitted handoff, or explicitly release the task |
| `save_scene` | Plan/revise package direction after the comic gate |
| `prepare_generation` | Export an approved Wan package or Google Flow browser task for the selected mode |
| `reserve_flow_attempt` | Reserve one reviewed Flow generation/credit allowance locally; no external request |
| `record_flow_result` | Record observed browser status/evidence; reconcile an existing attempt without a retry |
| `extract_sprites` | Pack an approved downloaded clip locally and register sheet/atlas/preview/QC |
| `export_project` | Portable ZIP of records and source files |

There is no approve, provider API submission, automatic cloud upload or Generate-button tool. Google Flow execution uses an agent's supported browser/computer-control capabilities under the exact approved task; read the [sprite workflow](SPRITE_WORKFLOW.md). Reservations and result receipts are local coordination records.

## Example handoff

1. Call `get_next_action(project_id)`. If it says `awaiting_review`, report the waiting version and stop production at that gate.
2. Call `claim_task(project_id, agent_name="writing-agent")`. Project stages normalize `scene_id` to null. For scene stages, select the intended scene ID.
3. Produce the premise and register:

```json
{
  "project_id": "project_REPLACE",
  "payload": {
    "title": "Premise — option A",
    "kind": "premise",
    "stage": "premise",
    "content": "A complete readable premise goes here.",
    "prompt": "The exact writing/generation prompt goes here.",
    "inputs": [],
    "task_id": "task_FROM_CLAIM",
    "task_token": "TOKEN_FROM_CLAIM"
  },
  "file_paths": []
}
```

4. Call `validate_artifact(version_id)` and resolve issues. For a later stage, copy all pinned inputs returned by the task. Register files using explicit absolute paths, in reading/reference order. Media duration is measured on import.
5. Call `submit_for_review(version_id, task_id, token)` then `finish_task(task_id, token)`.
6. Tell the director which project and version are ready in the dashboard. Approval belongs to the director; do not alter SQLite to bypass it.

To revise an artifact, set `artifact_id`, `expected_version` to the current latest version ID, and include its complete new content/prompt/metadata/inputs. Existing files are inherited unless replaced by uploads or `inherit_files` is false. If inputs changed, reconcile them explicitly; a new version with old input IDs remains stale.

## Existing local audio tool

```powershell
.venv\Scripts\python.exe scripts/scratch_audio.py examples/timing-demo.json
```

Read the report and listen before requesting review. Register `mix.wav` first, then matching-length stems and cue/report files. Include `metadata.timing_passed`, `metadata.timing`, and the exact source script. The browser's Scratch audio dialog performs this local sequence as a background job.

## Extending the production system

Use `studio/agent_tools.py` for the shared implementation and expose new tools through `TOOLS`. Do not make the CLI and MCP separate business logic. Keep backend tests around dependency invalidation, leases and approvals. Add cloud job retries only after the reservation/receipt protocol in `WORKFLOW_SPEC.md` exists. An API timeout can be a successful paid submission with an unknown response.

## Managed story interface

For an explicitly enrolled Google Flow project, primary premise/comic/script artifacts must use the managed service; generic `register_artifact` cannot bypass its receipts or activation checks. The dashboard enrolls, shows readable evidence/media, copies a nonsecret stage brief and opens exact versions for human review. Authoring and image execution remain with the active agent session through the shared functions below. No new browser model worker or claim endpoint exists.

| Shared CLI / MCP action | Arguments beyond the project ID | Result / boundary |
| --- | --- | --- |
| `start_story` | `context`, `expected_revision`, `task_id`, `token` | Immutable project-local new English fiction narrator enrollment; matching premise lease required for agent use |
| `get_story` | none | Managed/manual label, sources, exact request/attempt/result histories, blockers, scene snapshot and active plan |
| `save_story_premise` | `source`, `task_id`, `token` | Premise source plus real hook/title/thumbnail helper receipts, submitted for human review |
| `save_story_image_request` | `source`, `task_id`, `token` | Exact sample/ten-page prompts, references, tool and allowance for human authorization |
| `begin_story_image_attempt` | `request_version_id`, `task_id`, `token` | Persists `in_progress` before active-agent generation; makes no model call |
| `record_story_image_attempt` | `attempt_id`, `result`, `task_id`, `token` | Appends honest `succeeded`, `failed` or `unknown` evidence and observed correlation/file hashes |
| `register_story_images` | `source`, `file_paths`, `task_id`, `token` | Captures/decodes actual ordered sample or ten-page image bytes and submits review source |
| `save_story_screenplay` | `source`, `task_id`, `token` | Validates full page-to-frame screenplay draft; human approval alone activates packages |
| `get_story_audio_draft` | `scene_id` | Canonical current approved package source, `speech_required` and `voice_selection_required`; voices blank |

Use `claim_task(project_id, agent_name, stage="premise"|"comic"|"script")` for matching managed authoring/revisions. Renew or finish the existing claim through `heartbeat` / `finish_task`. Do not request or store a second lease merely for a review click. The director reviews the exact saved version in the dashboard; there is no agent approval tool. Preserve credentials privately; never expose them in product forms or source/evidence.

Managed HTTP reads are GET `/api/projects/{project}/story` and GET `/api/projects/{project}/story/audio-draft?scene_id=...`. Writes are POST under that same `/story/` prefix:

- `start`: `{context, expected_revision}` for explicit human enrollment, optionally both `task_id` and `token` for a matching agent lease.
- `premise`, `image-requests`, `screenplay`: `{source, task_id, token}`.
- `image-attempts`: `{request_version_id, task_id, token}`.
- `image-results`: `{attempt_id, result, task_id, token}`.
- `images`: multipart `payload` JSON `{source, task_id, token}` plus repeated ordered `files` with actual bytes. Browser host path strings are not accepted. Shared CLI/MCP `file_paths` are agent-side absolute paths, not browser upload paths.

All HTTP mutations retain the existing session-token protection. Service-created source JSON, readable review text, narrator-context attachments and helper receipts are immutable evidence. Use exact live IDs/hashes and the latest source snapshot; example IDs are not reusable. Human request approval precedes generation/import authorization. Unknown outcomes across request revisions block retries. Supplied imports retain original provenance and cannot claim retroactive model reservations. The image ledger is separate from Flow film credits.

Pending/rejected compatible screenplays leave the active approved plan available. Human approval atomically validates and activates package scenes; topology/runtime changes need another project. For audio, get the canonical current approved scene draft and change only allowed voice/rate controls. Only spoken characters need installed casting; zero-line packages are deliberate silence. Backend checks at audio preparation and commit prevent script/timing/direction substitution and stale-plan rendering.

The relevant combined skills are `yt-script` and `yt-package`: five hook and ten title candidates feed actual retained local helper execution, and the selected hook is consumed by the screenplay. Heuristic scores are not creator history or measured audience performance. See the [story production guide](youtube/STORY_PRODUCTION.md) for source shapes, normal operator flow, approval gates and remaining Director Studio obligations.
