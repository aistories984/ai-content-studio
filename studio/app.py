from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from .bootstrap import seed
from .media import inspect_media
from .store import Store, Problem, ROOT, WORKFLOW, WORKFLOWS, workflow_for, encode, direction_hash
from . import production, skill_runner
from .film import FilmService, fields as film_fields
from .audio import AudioService, get_speech_capabilities

store = Store()
DIRECTOR_TOKEN = secrets.token_urlsafe(32)


@asynccontextmanager
async def lifespan(app):
    if os.environ.get("DIRECTOR_NO_SEED") != "1":
        seed(store)
    # An interrupted local synthesis is safe to repeat explicitly. Never infer a remote job failed.
    with store.db(True) as db:
        db.execute("UPDATE jobs SET status='interrupted' WHERE kind IN ('scratch_audio','sprite_pack') AND status IN ('queued','running')")
    yield


app = FastAPI(title="Director Studio", version="0.1.0", lifespan=lifespan)


@app.exception_handler(Problem)
async def problem_handler(request, error):
    return JSONResponse({"detail": str(error)}, status_code=error.status)


@app.middleware("http")
async def local_boundary(request: Request, call_next):
    host = request.url.hostname
    if host not in ("127.0.0.1", "localhost", "testserver"):
        return JSONResponse({"detail": "Director Studio is a local application."}, status_code=403)
    origin = request.headers.get("origin")
    if origin and urlparse(origin).hostname not in ("127.0.0.1", "localhost", "testserver"):
        return JSONResponse({"detail": "Cross-origin requests are disabled."}, status_code=403)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if not secrets.compare_digest(request.headers.get("x-director-token", ""), DIRECTOR_TOKEN):
            return JSONResponse({"detail": "Refresh the studio to restore the director session."}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/session")
def session():
    return {"token": DIRECTOR_TOKEN, "workflow": WORKFLOW, "workflows": list(WORKFLOWS.values()), "local_only": True, "version": "0.2.0", "provider": {"name": "Alibaba Cloud Model Studio", "model": "wan3.0-video", "mode": "package_export", "paid_submission_enabled": False}, "sprite_provider": {"name": "Google Flow", "model": "Gemini Omni Flash 1.1", "mode": "browser_ui", "api_enabled": False}}


async def research_body(request: Request):
    from .research import MAX_JSON
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_JSON:
            raise Problem("Research JSON must be at most 1 MB.")
        raw.extend(chunk)
    value = production.load_finite_json(bytes(raw))
    if not isinstance(value, dict):
        raise Problem("Research body must be an object.")
    return value


@app.get("/api/research")
def list_research():
    from .research import ResearchService
    return ResearchService(store).list_requests()


@app.post("/api/research")
async def create_research(request: Request):
    from .research import ResearchService
    return await asyncio.to_thread(ResearchService(store).create_request, await research_body(request))


@app.get("/api/research/{research_id}")
def get_research(research_id: str):
    from .research import ResearchService
    return ResearchService(store).get_request(research_id)


@app.post("/api/research/{research_id}/reports")
async def save_research(research_id: str, request: Request):
    from .research import ResearchService
    return await asyncio.to_thread(ResearchService(store).save_report, research_id, await research_body(request))


@app.post("/api/research/{research_id}/select")
async def select_research(research_id: str, request: Request):
    from .research import ResearchService, fields
    body = await research_body(request)
    fields(body, {"report_id", "idea_id", "payload"}, {"report_id", "idea_id", "payload"})
    from .store import text
    report_id = text(body["report_id"], "Report ID", 100, True)
    idea_id = text(body["idea_id"], "Idea ID", 100, True)
    return await asyncio.to_thread(ResearchService(store).select_idea, research_id, report_id, idea_id, body["payload"])



@app.get("/api/projects/{project}/story")
def story_state(project: str):
    from .story import StoryService
    return StoryService(store).get_story(project)


@app.post("/api/projects/{project}/story/start")
async def story_start(project: str, request: Request):
    from .story import StoryService
    from .story_contracts import fields
    body = await research_body(request)
    fields(body, {"context", "expected_revision", "task_id", "token"}, {"context", "expected_revision"})
    if ("task_id" in body) != ("token" in body):
        raise Problem("Supply both task_id and token.")
    return await asyncio.to_thread(StoryService(store).start_story, project, body["context"], body["expected_revision"], body.get("task_id"), body.get("token"))


@app.post("/api/projects/{project}/story/premise")
@app.post("/api/projects/{project}/story/image-requests")
@app.post("/api/projects/{project}/story/image-attempts")
@app.post("/api/projects/{project}/story/image-results")
@app.post("/api/projects/{project}/story/screenplay")
async def story_write(project: str, request: Request):
    from .story import StoryService
    from .story_contracts import fields
    body = await research_body(request)
    operation = request.url.path.rsplit("/", 1)[1]
    methods = {"premise": ("save_story_premise", "source"), "image-requests": ("save_story_image_request", "source"),
               "image-attempts": ("begin_story_image_attempt", "request_version_id"), "image-results": ("record_story_image_attempt", "attempt_id"),
               "screenplay": ("save_story_screenplay", "source")}
    method, key = methods[operation]
    keys = {key, "task_id", "token"} | ({"result"} if operation == "image-results" else set())
    fields(body, keys, keys)
    arguments = [project, body[key]] + ([body["result"]] if operation == "image-results" else []) + [body["task_id"], body["token"]]
    return await asyncio.to_thread(getattr(StoryService(store), method), *arguments)


@app.post("/api/projects/{project}/story/images")
async def story_images(project: str, request: Request):
    import tempfile
    from .story import StoryService
    from .story_contracts import fields, MAX_JSON
    if not request.headers.get("content-type", "").startswith("multipart/form-data"):
        raise Problem("Use multipart payload JSON and ordered files; browser host paths are not accepted.")
    form = await request.form(max_files=10, max_fields=1, max_part_size=MAX_JSON)
    try:
        if set(form) - {"payload", "files"} or len(form.getlist("payload")) != 1:
            raise Problem("Supply one payload and ordered files only.")
        raw = form.get("payload", "")
        if not isinstance(raw, str) or len(raw.encode()) > MAX_JSON: raise Problem("Invalid image payload.")
        body = production.load_finite_json(raw)
        fields(body, {"source", "task_id", "token"}, {"source", "task_id", "token"})
        work = store.root / "work"
        work.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="story-upload-", dir=work) as folder:
            paths = []
            for i, upload in enumerate(form.getlist("files")):
                if not hasattr(upload, "read"): raise Problem("Upload image bytes as files.")
                data = await upload.read(25 * 1024 * 1024 + 1)
                if len(data) > 25 * 1024 * 1024: raise Problem("Each image must be at most 25 MB.")
                path = Path(folder) / f"upload-{i}"
                path.write_bytes(data)
                paths.append(str(path))
            return await asyncio.to_thread(StoryService(store).register_story_images, project, body["source"], paths, body["task_id"], body["token"])
    finally:
        await form.close()



@app.get("/api/projects/{project}/production-assets/{scene}")
def production_assets_state(project: str, scene: str):
    from .production_assets import ProductionAssetsService
    return ProductionAssetsService(store).get_production_assets(project, scene)


async def bounded_asset_stream(request, limit):
    consumed = 0
    async for chunk in request.stream():
        consumed += len(chunk)
        if consumed > limit:
            raise Problem("Production asset upload exceeds the request limit.", 413)
        yield chunk


@app.post("/api/projects/{project}/production-assets/{scene}/image-requests")
@app.post("/api/projects/{project}/production-assets/{scene}/image-attempts")
@app.post("/api/projects/{project}/production-assets/{scene}/image-results")
async def production_assets_json(project: str, scene: str, request: Request):
    from .asset_contracts import MAX_JSON, closed, parse_json, portable
    from .production_assets import ProductionAssetsService
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise Problem("Use a JSON production asset request.")
    raw = bytearray()
    async for chunk in bounded_asset_stream(request, MAX_JSON):
        raw.extend(chunk)
    body = parse_json(raw)
    service = ProductionAssetsService(store)
    methods = {"image-requests": (service.save_asset_image_request, ("source",)),
               "image-attempts": (service.begin_asset_image_attempt, ("request_version_id",)),
               "image-results": (service.record_asset_image_attempt, ("attempt_id", "result"))}
    method, keys = methods[request.url.path.rsplit("/", 1)[1]]
    closed(body, *keys, "task_id", "token")
    portable([body[key] for key in keys], (DIRECTOR_TOKEN,))
    return await asyncio.to_thread(method, project, scene, *(body[key] for key in keys), body["task_id"], body["token"])


@app.post("/api/projects/{project}/production-assets/{scene}/visuals")
@app.post("/api/projects/{project}/production-assets/{scene}/final-audio")
async def production_assets_upload(project: str, scene: str, request: Request):
    import tempfile
    from python_multipart.exceptions import MultipartParseError
    from starlette.datastructures import UploadFile
    from starlette.formparsers import MultiPartException, MultiPartParser
    from .asset_contracts import (MAX_AUDIO_SAMPLES, MAX_FILES, MAX_IMAGE, MAX_JSON, MAX_SUBMISSION,
                                  closed, parse_json, portable)
    from .production_assets import ProductionAssetsService

    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "multipart/form-data":
        raise Problem("Use a multipart manifest and ordered file bytes.")
    audio = request.url.path.endswith("/final-audio")
    per_file = MAX_AUDIO_SAMPLES * 2 + 65536 if audio else MAX_IMAGE

    class AssetMultipart(MultiPartParser):
        current_size = 0
        file_bytes = 0
        complete = False

        def on_part_begin(self):
            self.current_size = 0
            super().on_part_begin()

        def on_part_data(self, data, start, end):
            if self._current_part.file is not None:
                self.current_size += end - start
                self.file_bytes += end - start
                if self.current_size > per_file or self.file_bytes > MAX_SUBMISSION:
                    raise MultiPartException("Production asset file limit exceeded.")
            super().on_part_data(data, start, end)

        def on_header_field(self, data, start, end):
            if len(self._current_partial_header_name) + end - start > 128:
                raise MultiPartException("Oversized multipart header.")
            super().on_header_field(data, start, end)

        def on_header_value(self, data, start, end):
            if len(self._current_partial_header_value) + end - start > 4096:
                raise MultiPartException("Oversized multipart header.")
            super().on_header_value(data, start, end)

        def on_header_end(self):
            if len(self._current_part.item_headers) >= 16:
                raise MultiPartException("Oversized multipart header list.")
            super().on_header_end()

        def on_end(self):
            self.complete = True

    parser = AssetMultipart(request.headers, bounded_asset_stream(request, MAX_SUBMISSION + MAX_JSON + 2 * 1024 * 1024),
                            max_files=MAX_FILES, max_fields=1, max_part_size=MAX_JSON)
    form = None
    try:
        form = await parser.parse()
        if not parser.complete or set(form) - {"manifest", "files"} or len(form.getlist("manifest")) != 1:
            raise Problem("Supply one multipart manifest and ordered files only.")
        raw = form.get("manifest")
        uploads = form.getlist("files")
        if not isinstance(raw, str) or len(raw.encode()) > MAX_JSON or any(not isinstance(upload, UploadFile) for upload in uploads):
            raise Problem("Provide JSON manifest text and binary files.")
        body = closed(parse_json(raw), "source", "task_id", "token")
        portable(body["source"], (DIRECTOR_TOKEN,))
        work = store.root / "work"
        work.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="asset-upload-", dir=work) as folder:
            paths = []
            for i, upload in enumerate(uploads):
                path = Path(folder) / f"upload-{i}"
                with path.open("wb") as target:
                    while chunk := await upload.read(1024 * 1024):
                        target.write(chunk)
                paths.append(str(path))
            service = ProductionAssetsService(store)
            method = service.register_final_audio if audio else service.register_asset_visuals
            return await asyncio.to_thread(method, project, scene, body["source"], paths, body["task_id"], body["token"])
    except (MultiPartException, MultipartParseError):
        raise Problem("Malformed multipart body or production asset upload limit exceeded.") from None
    finally:
        if form is not None:
            await form.close()
        else:
            for temporary in parser._files_to_close_on_error:
                temporary.close()


@app.get("/api/projects/{project}/story/audio-draft")
def story_audio_draft(project: str, scene_id: str):
    from .story import StoryService
    return StoryService(store).get_story_audio_draft(project, scene_id)


@app.get("/api/projects")
def projects():
    return store.list_projects()


@app.post("/api/projects")
def create_project(payload: dict):
    # Sandbox bypass is only available on the imported lab, never on a user-created film.
    return store.create_project({**payload, "demo": False})


@app.post("/api/production/projects")
def create_production_project(payload: dict):
    return production.create_project(store, payload)


@app.get("/api/projects/{project}/production")
def get_production_handoff(project: str, scene_id: str | None = None):
    return production.get_handoff(store, project, scene_id)


@app.post("/api/projects/{project}/youtube-tool")
def run_youtube_tool(project: str, payload: dict):
    return skill_runner.run_tool(store, project, payload.get("tool_name"), payload.get("arguments"),
                                 payload.get("task_id"), payload.get("token"))


@app.get("/api/projects/{project}")
def project_detail(project: str):
    return store.project(project)


@app.get("/api/projects/{project}/film")
def film_state(project: str):
    return FilmService(store).get_state(project)


@app.post("/api/projects/{project}/film/capabilities")
def film_capability(project: str, body: dict):
    film_fields(body, {"payload", "task_id", "token"})
    return FilmService(store).record_capability(project, body.get("payload"), body.get("task_id"), body.get("token"))


@app.post("/api/projects/{project}/film/packages")
def film_package(project: str, body: dict):
    film_fields(body, {"scene_id", "payload", "task_id", "token"})
    return FilmService(store).prepare_package(project, body.get("scene_id"), body.get("payload"), body.get("task_id"), body.get("token"))


@app.post("/api/projects/{project}/film/budget")
def film_budget(project: str, body: dict):
    return FilmService(store).set_budget(project, body)


@app.post("/api/film/packages/{package}/review")
def film_review(package: str, body: dict):
    return FilmService(store).review_package(package, body)


@app.post("/api/film/packages/{package}/allowance")
def film_allowance(package: str, body: dict):
    return FilmService(store).approve_allowance(package, body)


@app.post("/api/film/packages/{package}/reserve")
def film_reserve(package: str, body: dict):
    film_fields(body, {"task_id", "token"})
    return FilmService(store).reserve_attempt(package, body.get("task_id"), body.get("token"))


@app.post("/api/film/attempts/{attempt}/result")
def film_result(attempt: str, body: dict):
    film_fields(body, {"payload", "task_id", "token"})
    return FilmService(store).record_result(attempt, body.get("payload"), body.get("task_id"), body.get("token"))


@app.patch("/api/projects/{project}")
def update_project(project: str, payload: dict):
    return store.update_project(project, payload)


@app.post("/api/projects/{project}/scenes")
def create_scene(project: str, payload: dict):
    return {"id": store.save_scene(project, payload)}


@app.patch("/api/projects/{project}/scenes/{scene}")
def update_scene(project: str, scene: str, payload: dict):
    return {"id": store.save_scene(project, payload, scene)}


@app.get("/api/projects/{project}/next")
def next_action(project: str, scene_id: str | None = None):
    return store.next_action(project, scene_id)


@app.post("/api/projects/{project}/artifacts")
async def artifact(project: str, request: Request):
    form = await request.form(max_files=30, max_part_size=200*1024*1024)
    try:
        payload = json.loads(str(form.get("payload", "{}")))
    except ValueError:
        raise Problem("Invalid artifact JSON.")
    uploads = []
    for file in form.getlist("files"):
        if not hasattr(file, "read"):
            continue
        data = await file.read(200*1024*1024 + 1)
        if len(data) > 200*1024*1024:
            raise Problem("Each file must be 200 MB or smaller.")
        uploads.append((file.filename, data))
    await form.close()
    result = await asyncio.to_thread(store.add_version, project, payload, uploads)
    version = store.get_version(result["version_id"])["version"]
    if uploads:
        for i, file in enumerate(version["files"]):
            if file["mime"].startswith(("video/", "audio/")):
                path, _ = store.file_path(result["version_id"], i)
                try:
                    measured = await asyncio.to_thread(inspect_media, path)
                    # Inspection is part of import, before this new version is exposed for review.
                    with store.db(True) as db:
                        value = json.loads(store.required(db, "versions", result["version_id"])["data"])
                        value["metadata"].update(measured)
                        import hashlib
                        value.pop("hash", None)
                        value["hash"] = hashlib.sha256(encode(value).encode()).hexdigest()
                        db.execute("UPDATE versions SET data=? WHERE id=?", (encode(value), result["version_id"]))
                except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as error:
                    result["inspection_warning"] = str(error)
                break
    return result


@app.get("/api/versions/{version}/checks")
def checks(version: str):
    return store.checks(version)


@app.post("/api/versions/{version}/submit")
def submit(version: str):
    return store.submit(version, "director")


@app.post("/api/versions/{version}/review")
def review(version: str, payload: dict):
    return store.review(version, payload.get("decision"), payload.get("note", ""), payload.get("anchor"))


@app.get("/api/media/{version}/{index}")
def media(version: str, index: int, download: bool = False):
    path, info = store.file_path(version, index)
    inline = info["mime"].startswith(("image/", "video/", "audio/")) or info["mime"] == "application/pdf"
    return FileResponse(path, media_type=info["mime"], filename=info["name"], content_disposition_type="inline" if inline and not download else "attachment")


@app.put("/api/projects/{project}/timeline")
def timeline(project: str, payload: dict):
    if not isinstance(payload.get("expected_revision"), int):
        raise Problem("Include the project's expected_revision.")
    return store.save_timeline(project, payload.get("entries"), payload["expected_revision"])


@app.get("/api/projects/{project}/export")
def export(project: str):
    path = store.export_project(project)
    return FileResponse(path, filename=path.name, media_type="application/zip")


@app.get("/api/projects/{project}/generation/{scene}")
def generation(project: str, scene: str):
    return store.generation_package(project, scene)


@app.get("/api/audio-template")
def audio_template():
    return json.loads((ROOT / "examples/timing-demo.json").read_text(encoding="utf-8"))


@app.get("/api/audio-voices")
def audio_voices():
    return get_speech_capabilities()


def run_audio(prepared):
    try:
        AudioService(store).execute(prepared)
    except Problem:
        pass  # The shared service records safe failure and retains all local output.


@app.post("/api/projects/{project}/audio")
def audio(project: str, payload: dict):
    prepared = AudioService(store).prepare_director(project, payload.get("scene_id"), payload.get("source"))
    threading.Thread(target=run_audio, args=(prepared,), daemon=True).start()
    return {"job_id": prepared.job_id, "status": "queued"}


def run_sprite_pack(job, project, scene_id, source_version_id, settings):
    store.update_job(job, "running", {"message": "Extracting and packing the approved source clip locally"})
    try:
        result = store.pack_sprite_artifact(project, scene_id, source_version_id, settings, output=store.root / "work" / job)
        store.update_job(job, "completed" if result["qc"]["passed"] else "needs_changes", result)
    except Exception as error:
        store.update_job(job, "failed", {"message": str(error)[:2000], "outputs_preserved": True})


@app.post("/api/projects/{project}/sprites")
def sprites(project: str, payload: dict):
    p = store.project(project)
    if workflow_for(p)["id"] != "sprite-to-flow":
        raise Problem("Choose a sprite project.")
    scene_id, source_id = payload.get("scene_id"), payload.get("source_version_id")
    action = store.next_action(project, scene_id)
    source = store.get_version(source_id)
    if action["stage"] != "sprite_sheet" or action["state"] != "ready" or source_id not in action["inputs"] or source["project_id"] != project:
        raise Problem("Choose a current approved Flow source clip at the sprite-sheet stage.", 409)
    if not isinstance(payload.get("settings", {}), dict) or len(encode(payload.get("settings", {}))) > 10000:
        raise Problem("Provide a small sprite settings object.")
    with store.db() as db:
        if db.execute("SELECT 1 FROM jobs WHERE project_id=? AND scene_id=? AND kind='sprite_pack' AND status IN ('queued','running')", (project, scene_id)).fetchone():
            raise Problem("Sprite extraction is already running for this animation.", 409)
    job = store.create_job(project, "sprite_pack", scene_id)
    threading.Thread(target=run_sprite_pack, args=(job, project, scene_id, source_id, payload.get("settings", {})), daemon=True).start()
    return {"job_id": job, "status": "queued"}


@app.get("/api/docs/{name}")
def document(name: str):
    files = {"production": ROOT / "docs/youtube/WORKFLOW.md", "spec": ROOT / "docs/WORKFLOW_SPEC.md", "agents": ROOT / "docs/AGENT_INTERFACE.md", "wan": ROOT / "docs/WAN_AND_AUDIO.md", "sprites": ROOT / "docs/SPRITE_WORKFLOW.md"}
    if name not in files or not files[name].exists():
        raise Problem("Document not found.", 404)
    return {"content": files[name].read_text(encoding="utf-8")}


if (ROOT / "dist/assets").exists():
    app.mount("/assets", StaticFiles(directory=ROOT / "dist/assets"), name="assets")


@app.get("/{path:path}")
def frontend(path: str):
    if path.startswith("api/"):
        raise Problem("API route not found.", 404)
    if path == "favicon.svg":
        return FileResponse(ROOT / "public/favicon.svg")
    index = ROOT / "dist/index.html"
    if not index.exists():
        return JSONResponse({"detail": "Run npm run build, then start the studio."}, status_code=503)
    return FileResponse(index)
