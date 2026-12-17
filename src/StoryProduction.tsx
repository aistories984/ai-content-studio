import { useEffect, useRef, useState } from "react";
type Json = Record<string, any>;
type Props = {
  project: Json;
  request: (path: string, method?: string, body?: unknown) => Promise<any>;
  onReview: (artifact: string, version: string) => void;
  onRefresh: () => Promise<void>;
};
const names: Record<string, string> = {
  premise: "Premise",
  sample: "Calibration sample",
  comic_pages: "Ten-page comic",
  image_request: "Image request",
  screenplay: "Screenplay",
};
const words = (value: unknown): string =>
  typeof value === "string" ? value : JSON.stringify(value);
export function StoryProduction({
  project,
  request,
  onReview,
  onRefresh,
}: Props) {
  const [state, setState] = useState<Json | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const [direction, setDirection] = useState(""),
    [provenance, setProvenance] = useState(""),
    [confirmed, setConfirmed] = useState(false),
    [copied, setCopied] = useState(false);
  const active = useRef(0),
    submitting = useRef(false);
  useEffect(() => {
    const generation = ++active.current;
    setError("");
    request(`/projects/${project.id}/story`)
      .then((data) => {
        if (active.current === generation) setState(data);
      })
      .catch((e) => {
        if (active.current === generation) setError(e.message);
      });
    return () => {
      active.current++;
    };
  }, [project, request]);
  const data = state?.project_id === project.id ? state : null;
  async function start(e: React.FormEvent) {
    e.preventDefault();
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    const generation = active.current;
    try {
      const result = await request(
        `/projects/${project.id}/story/start`,
        "POST",
        {
          expected_revision: project.revision,
          context: {
            mode: "new_fiction_narrator",
            language: "English",
            direction: direction.trim(),
            provenance: provenance.trim(),
          },
        },
      );
      if (active.current === generation) {
        setState(result);
        await onRefresh();
      }
    } catch (e) {
      if (active.current === generation)
        setError(e instanceof Error ? e.message : String(e));
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }
  const artifacts: Json[] = data?.artifacts || [];
  const latest = artifacts.filter((a) => a.is_latest);
  const nextRole = ["premise", "sample", "comic_pages", "screenplay"].find(
    (role) => !latest.some((a) => a.role === role && a.approved && !a.stale),
  );
  const brief = data && {
    project_id: project.id,
    workflow: "comic-to-flow",
    context: data.context,
    context_sha256: data.context_sha256,
    next: nextRole || "Continue approved package production",
    selected_skills: ["yt-script", "yt-package"],
    required_inputs:
      "Current approved source pins, five hook candidates, ten title candidates, original image provenance, ordered page bytes, screenplay timing and cast",
    intended_outputs:
      "Readable premise and real helper evidence, exact image requests and result ledger, calibration sample, ten comic pages, screenplay and canonical scene audio drafts",
    gates:
      "Human review of each exact version; approve allowance before any attempt. No automatic retry or provider execution.",
    sources: latest.map((a) => ({
      role: a.role,
      version_id: a.version_id,
      sha256: a.sha256,
      approved: a.approved,
      stale: a.stale,
    })),
    blockers: data.blockers,
  };
  return (
    <section className="panel story-production" aria-label="Story production">
      <div className="panel-heading">
        <h3>Story production</h3>
        <button
          className="button secondary"
          onClick={() => {
            void onRefresh();
          }}
        >
          Refresh story
        </button>
      </div>
      {error && (
        <p role="alert" className="alert error">
          {error}
        </p>
      )}
      {!data ? (
        <p>Loading story state…</p>
      ) : (
        <>
          <p className="story-state">
            <strong>{data.label}</strong>
          </p>
          {!data.managed ? (
            <>
              <p>
                Start a project-local new English fiction narrator workflow.
                Enrollment saves this context permanently and keeps casting
                separate.
              </p>
              {data.enrollment_eligible ? (
                <form onSubmit={start} className="story-enrollment">
                  <label>
                    Narrator direction
                    <textarea
                      aria-label="Narrator direction"
                      required
                      value={direction}
                      onChange={(e) => setDirection(e.target.value)}
                      placeholder="Describe the voice, tone and storytelling direction"
                    />
                  </label>
                  <label>
                    Context provenance
                    <textarea
                      aria-label="Context provenance"
                      required
                      value={provenance}
                      onChange={(e) => setProvenance(e.target.value)}
                      placeholder="Record the user decision or supplied source for this direction"
                    />
                  </label>
                  <label className="story-confirm">
                    <input
                      type="checkbox"
                      required
                      checked={confirmed}
                      onChange={(e) => setConfirmed(e.target.checked)}
                    />
                    Use this immutable new English fiction narrator context for
                    this project
                  </label>
                  <button
                    className="button primary"
                    disabled={
                      busy ||
                      !confirmed ||
                      !direction.trim() ||
                      !provenance.trim()
                    }
                  >
                    Start managed story
                  </button>
                </form>
              ) : (
                <p>
                  Create a separate eligible Google Flow project to start
                  managed story production; existing scenes or story approvals
                  cannot be migrated.
                </p>
              )}
            </>
          ) : (
            <>
              <div className="story-context">
                <h4>Project narrator context</h4>
                <p>{data.context.language} · New fiction narrator</p>
                <p>{data.context.direction}</p>
                <p className="hint">
                  Source: {data.context.provenance} · Immutable enrollment;
                  installed voices remain unselected.
                </p>
              </div>
              <div className="story-next">
                <h4>
                  {nextRole
                    ? `Next: ${names[nextRole]}`
                    : "Approved screenplay active"}
                </h4>
                <p>
                  The active session agent authors and imports the source
                  through the guarded shared CLI, MCP or API. Review the saved
                  exact version below. Google Flow remains the selected film
                  provider; video generation is a later gate.
                </p>
                <button
                  className="button secondary"
                  onClick={async () => {
                    try {
                      await navigator.clipboard.writeText(
                        JSON.stringify(brief, null, 2),
                      );
                      setCopied(true);
                    } catch {
                      setError(
                        "Clipboard unavailable; open the stage brief below to copy it.",
                      );
                    }
                  }}
                >
                  {copied ? "Stage brief copied" : "Copy stage brief for agent"}
                </button>
                <details>
                  <summary>Agent handoff and advanced interface</summary>
                  <pre>{JSON.stringify(brief, null, 2)}</pre>
                  <p>
                    Use start_story, save_story_premise,
                    save_story_image_request, begin_story_image_attempt,
                    record_story_image_attempt, register_story_images and
                    save_story_screenplay. Image import accepts ordered
                    multipart file bytes; browser host paths are never accepted.
                    Lease credentials stay in the agent interface. See
                    docs/youtube/STORY_PRODUCTION.md.
                  </p>
                </details>
              </div>
              {!!data.blockers.length && (
                <div className="story-blockers">
                  <h4>Current blockers</h4>
                  <ul>
                    {data.blockers.map((b: string, i: number) => (
                      <li key={i}>{b}</li>
                    ))}
                  </ul>
                </div>
              )}
              <p className="story-active" role="status">
                {data.active_plan
                  ? `Active approved plan: ${data.active_plan.version_id} · ${data.active_plan.data.mapping.length} scene packages`
                  : "No active approved plan. Saving a screenplay draft creates no scenes."}
              </p>
              {latest.length === 0 && (
                <p>
                  No story source saved yet. Give the stage brief to the active
                  session agent to prepare the premise and helper evidence.
                </p>
              )}
              <div className="story-artifacts">
                {latest.map((a) => (
                  <article
                    key={a.version_id}
                    className="story-artifact"
                    aria-label={`${names[a.role]} version ${a.number}`}
                  >
                    <header>
                      <h4>
                        {names[a.role]} · v{a.number}
                      </h4>
                      <span>
                        {a.approved
                          ? "Approved"
                          : a.status.replaceAll("_", " ")}{" "}
                        · {a.stale ? "Stale source" : "Current source"}
                      </span>
                    </header>
                    <p className="hint">{a.version_id}</p>
                    <button
                      className="button secondary"
                      onClick={() => onReview(a.artifact_id, a.version_id)}
                    >
                      Open exact version for review
                    </button>
                    {a.issues.map((issue: string, i: number) => (
                      <p className="callout" key={i}>
                        {issue}
                      </p>
                    ))}
                    {a.source && <StorySource artifact={a} />}
                    <details>
                      <summary>Source files and history</summary>
                      <ul>
                        {a.files.map((f: Json, i: number) => (
                          <li key={i}>
                            <a
                              href={`/api/media/${a.version_id}/${i}?download=true`}
                            >
                              {f.name}
                            </a>{" "}
                            · {f.mime}
                          </li>
                        ))}
                      </ul>
                      {artifacts
                        .filter(
                          (old) =>
                            old.artifact_id === a.artifact_id &&
                            old.version_id !== a.version_id,
                        )
                        .map((old) => (
                          <p key={old.version_id}>
                            v{old.number} · {old.status} ·{" "}
                            {old.approved
                              ? "Current approved version"
                              : "Historical"}{" "}
                            <button
                              className="button text-button"
                              onClick={() =>
                                onReview(old.artifact_id, old.version_id)
                              }
                            >
                              Open v{old.number}
                            </button>
                          </p>
                        ))}
                    </details>
                  </article>
                ))}
              </div>
              <div className="story-ledger">
                <h4>Image attempt ledger</h4>
                {!data.attempts.length && (
                  <p>
                    No generation attempts recorded. Supplied imports retain
                    original provenance without claiming a generation
                    reservation.
                  </p>
                )}
                {data.attempts.map((attempt: Json) => (
                  <article key={attempt.attempt_id}>
                    <p>
                      <strong>{attempt.status}</strong> · {attempt.tool} ·{" "}
                      {attempt.attempt_id}
                    </p>
                    <p>
                      Exact request: {attempt.request_version_id} ·{" "}
                      {attempt.created}
                    </p>
                    {attempt.results.map((r: Json, i: number) => (
                      <div key={i}>
                        <p>
                          {r.status}: {r.evidence}
                        </p>
                        <p>
                          Observed correlation: {r.correlation || "Unknown"}
                        </p>
                        <ul>
                          {r.returned_files.map((f: Json) => (
                            <li key={f.page_id}>
                              {f.page_id} · {f.sha256}
                            </li>
                          ))}
                        </ul>
                      </div>
                    ))}
                  </article>
                ))}
              </div>
              <details>
                <summary>
                  Approved activation history ({data.plans.length})
                </summary>
                {data.plans.map((p: Json) => (
                  <div key={p.id}>
                    <p>
                      {p.version_id} · {p.created}
                    </p>
                    <ul>
                      {p.data.mapping.map((m: Json) => (
                        <li key={m.package_id}>
                          {m.package_id} → {m.scene_id}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </details>
            </>
          )}
        </>
      )}
    </section>
  );
}
function StorySource({ artifact: a }: { artifact: Json }) {
  const s = a.source;
  if (a.role === "premise")
    return (
      <>
        <p>
          <strong>{s.logline}</strong>
        </p>
        <p>
          Audience: {s.audience} · Planned {s.target_seconds}s
        </p>
        <p>
          {s.beginning} → {s.change} → {s.ending}
        </p>
        <p>
          Conflict: {s.conflict} · Emotion: {s.emotional_intent}
        </p>
        <h5>Permanent cast</h5>
        {s.cast.map((c: Json) => (
          <p key={c.id}>
            <strong style={{ color: c.color }}>
              {c.name} ({c.id})
            </strong>{" "}
            · {c.design}
          </p>
        ))}
        <h5>yt-script · scored hook shortlist</h5>
        {s.panels.hooks.map((h: Json, i: number) => (
          <p key={i}>
            {h.hook} · Heuristic {h.verdict} ({h.band})
          </p>
        ))}
        <p>
          Selected hook:{" "}
          {s.hooks.find((h: Json) => h.id === s.selected_hook_id)?.text}
        </p>
        <h5>yt-package · title shortlist</h5>
        {s.panels.titles.map((t: Json, i: number) => (
          <p key={i}>
            {t.title} · Heuristic {t.score} · {t.issues?.map(words).join("; ")}
          </p>
        ))}
        <p>
          Selected title:{" "}
          {s.titles.find((t: Json) => t.id === s.selected_title_id)?.text}
        </p>
        <p>
          Thumbnail: {s.thumbnail.text} · {s.thumbnail.expression} ·{" "}
          {s.thumbnail.framing} · {s.thumbnail.background}
        </p>
        <p className="hint">
          Helper scores are creative heuristics, not audience measurements or
          predictions.
        </p>
        <details>
          <summary>Retained helper receipts</summary>
          {Object.entries(s.evidence).map(([name, receipt]: [string, any]) => (
            <p key={name}>
              {name}:{" "}
              <a
                href={`/api/media/${receipt.version_id}/${receipt.file_index}?download=true`}
              >
                Download exact receipt
              </a>
            </p>
          ))}
        </details>
      </>
    );
  if (a.role === "sample" || a.role === "comic_pages")
    return (
      <div className="story-pages">
        {s.pages.map((p: Json, i: number) => (
          <figure key={p.page_id}>
            <a
              href={`/api/media/${a.version_id}/${p.file_index}`}
              target="_blank"
              rel="noreferrer"
            >
              <img
                src={`/api/media/${a.version_id}/${p.file_index}`}
                alt={`${a.role === "sample" ? "Calibration sample" : `Comic page ${i + 1} of 10`}: ${p.beat}`}
                loading="lazy"
              />
            </a>
            <figcaption>
              <strong>
                {p.page_id} · {i + 1}/{s.pages.length}
              </strong>
              <p>{p.beat}</p>
              <p>{p.continuity}</p>
            </figcaption>
          </figure>
        ))}
        <p>
          Provenance: {s.provenance.mode} · Exact request:{" "}
          {s.request_version_id}
        </p>
      </div>
    );
  if (a.role === "image_request")
    return (
      <>
        <p>
          {s.role} · Tool: {s.tool} · Attempt ceiling: {s.attempt_ceiling}
        </p>
        <p>
          Allowance: {s.allowance.max_cost} {s.allowance.unit} ·{" "}
          {s.allowance.disclosure}
        </p>
        <p>Style: {s.style}</p>
        {Object.entries(s.cast_locks).map(([id, lock]) => (
          <p key={id}>
            {id}: {words(lock)}
          </p>
        ))}
        {s.entries.map((entry: Json) => (
          <div className="story-request" key={entry.page_id}>
            <h5>
              {entry.ordinal}. {entry.page_id} · {entry.beat}
            </h5>
            <p>{entry.prompt}</p>
            <p>Expected: {entry.expected_format}</p>
            <ul>
              {entry.reference_pins.map((pin: Json, i: number) => (
                <li key={i}>
                  <a
                    href={`/api/media/${pin.version_id}/${pin.file_index}`}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Pinned reference {i + 1}
                  </a>{" "}
                  · {pin.sha256}
                </li>
              ))}
            </ul>
          </div>
        ))}
        {s.origin && (
          <p>
            Original provenance:{" "}
            {Object.values(s.origin).map(words).join(" · ")}
          </p>
        )}
        <p className="hint">
          Human approval authorizes only this exact request. The active agent
          must record an attempt before generation and reconcile uncertain
          outcomes before retry.
        </p>
      </>
    );
  if (a.role === "screenplay")
    return (
      <>
        <p>
          Planned {s.planned_seconds}s at {s.fps}fps · {s.shots.length} natural
          shots · {s.packages.length} production packages
        </p>
        <p>Hook: {s.hook_explanation}</p>
        <h5>Screenplay beats</h5>
        {s.beats.map((b: Json) => (
          <div key={b.id} className="story-beat">
            <strong>
              {b.id} · {b.page_ids.join(", ")}
            </strong>
            <p>On screen: {b.on_screen}</p>
            <p>Spoken: {b.spoken || "Deliberately silent beat"}</p>
            <p>{b.purpose}</p>
          </div>
        ))}
        <h5>Narrative scenes</h5>
        {s.narrative_scenes.map((n: Json) => (
          <p key={n.id}>
            {n.id}: {n.entry_state} → {n.exit_state} · {n.purpose} · {n.emotion}{" "}
            · {n.continuity}
          </p>
        ))}
        <h5>Natural shots</h5>
        {s.shots.map((shot: Json) => (
          <p key={shot.id}>
            {shot.id} · frames [{shot.start_frame}, {shot.end_frame}) ·{" "}
            {shot.page_ids.join(", ")} · {shot.camera}
          </p>
        ))}
        <h5>Production packages and dialogue timing</h5>
        {s.packages.map((p: Json) => (
          <div key={p.id} className="story-package">
            <strong>
              {p.id}: {p.title} · frames [{p.start_frame}, {p.end_frame}) ·{" "}
              {(p.end_frame - p.start_frame) / 30}s
            </strong>
            <p>
              {p.start_state} → {p.end_state} · {p.purpose} · {p.emotion}
            </p>
            <p>
              Locked: {p.locked} · Flexible: {p.flexible} · Voice direction:{" "}
              {p.voice_notes}
            </p>
            {s.lines
              .filter((l: Json) => l.package_id === p.id)
              .map((l: Json) => (
                <p key={l.id}>
                  {l.character} · frames [{l.start_frame}, {l.end_frame}): “
                  {l.text}”
                </p>
              ))}
          </div>
        ))}
        <h5>Action slots</h5>
        {s.actions.map((action: Json) => (
          <p key={action.id}>
            frames [{action.start_frame}, {action.end_frame}): {action.label}
          </p>
        ))}
        <p>Payoff: {s.payoff}</p>
        <p>Closing ask: {s.closing_ask}</p>
        <p>Adaptation: {s.adaptation_notes}</p>
        <p>Generation direction: {s.generation_direction}</p>
        <p className="hint">
          Planned timing is not measured audio. Natural shots can cross package
          boundaries. Saving or rejecting a draft leaves the active approved
          plan available.
        </p>
      </>
    );
  return null;
}
