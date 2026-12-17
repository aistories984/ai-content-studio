"""Scene-scoped production assets and exact director review evidence."""
from __future__ import annotations

import json
from pathlib import Path

from . import asset_contracts as C
from .asset_timing import SCRATCH_LIMIT, assemble_final, projection, scratch_bundle
from .asset_visuals import clean_manifest, storyboard_manifest
from .production import load_finite_json
from .store import Problem, direction_hash, encode, ident, now, stage_ids
from .story import StoryService, enrolled, scene_snapshot

TITLES = {'image_request': 'Asset image request', 'clean_references': 'Clean production references',
          'storyboard': 'Labeled scene storyboard', 'final_audio': 'Final audio selection and audition'}
WAITING_IMAGE = ('in_progress', 'returned', 'unknown')


def initialize_schema(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS production_asset_receipts(
            version_id TEXT PRIMARY KEY REFERENCES versions(id), project_id TEXT NOT NULL REFERENCES projects(id),
            scene_id TEXT NOT NULL REFERENCES scenes(id), role TEXT NOT NULL, source_sha256 TEXT NOT NULL,
            input_sha256 TEXT NOT NULL, created TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS production_asset_receipt_scene
            ON production_asset_receipts(project_id,scene_id,role);
        CREATE TABLE IF NOT EXISTS production_asset_requests(
            version_id TEXT PRIMARY KEY REFERENCES production_asset_receipts(version_id), slot_id TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS production_asset_visual_profiles(
            version_id TEXT PRIMARY KEY REFERENCES production_asset_receipts(version_id), data TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS production_asset_supplied_bindings(
            request_version_id TEXT NOT NULL REFERENCES production_asset_requests(version_id), output_id TEXT NOT NULL,
            version_id TEXT NOT NULL REFERENCES production_asset_receipts(version_id), file_index INTEGER NOT NULL,
            sha256 TEXT NOT NULL, PRIMARY KEY(request_version_id,output_id)
        );
        CREATE TABLE IF NOT EXISTS production_asset_attempts(
            id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
            scene_id TEXT NOT NULL REFERENCES scenes(id), request_version_id TEXT NOT NULL REFERENCES versions(id),
            slot_id TEXT NOT NULL, data TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(request_version_id)
        );
        CREATE INDEX IF NOT EXISTS production_asset_attempt_slot
            ON production_asset_attempts(project_id,scene_id,slot_id);
        CREATE TABLE IF NOT EXISTS production_asset_bindings(
            attempt_id TEXT NOT NULL REFERENCES production_asset_attempts(id), output_id TEXT NOT NULL,
            version_id TEXT NOT NULL REFERENCES production_asset_receipts(version_id), file_index INTEGER NOT NULL,
            sha256 TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(attempt_id,output_id)
        );
        """)


def scene_of(project, scene_id):
    scene = next((row for row in project['scenes'] if row['id'] == scene_id), None)
    if scene is None:
        raise Problem('Scene does not belong to this production project.', 404)
    return scene


def find_version(project, version_id):
    for artifact in project['artifacts']:
        for version in artifact['versions']:
            if version['id'] == version_id:
                return artifact, version
    raise Problem('The exact source version does not belong to this production project.', 409)


def file_bytes(store, version, index, limit):
    try:
        info = version['files'][index]
        path = (store.root / info['path']).resolve()
        if not path.is_relative_to(store.root / 'assets') or not path.is_file():
            raise ValueError
        with path.open('rb') as stream:
            raw = stream.read(limit + 1)
        if len(raw) > limit or len(raw) != info['size'] or C.sha(raw) != info['sha256']:
            raise ValueError
        return raw
    except (ValueError, OSError, KeyError, IndexError, TypeError):
        raise Problem('A registered production source file is missing, oversized or changed.', 409) from None


def descriptor_pin(version, index):
    return {'version_id': version['id'], 'file_index': index, 'sha256': version['files'][index]['sha256']}


def receipt_for(db, version_id):
    return db.execute('SELECT * FROM production_asset_receipts WHERE version_id=?', (version_id,)).fetchone()


def guard_registration(db, project, kind, stage, artifact_id, metadata, callback):
    existing = db.execute("""SELECT 1 FROM production_asset_receipts r JOIN versions v ON v.id=r.version_id
                             WHERE v.artifact_id=? LIMIT 1""", (artifact_id,)).fetchone()
    managed = enrolled(db, project)
    if callback is None and (existing or 'production_assets' in metadata or
                             managed and ('clean_reference_indices' in metadata or stage == 'boards' and kind in ('storyboard', 'audio'))):
        raise Problem('Managed production deliverables require a trusted ProductionAssetsService receipt.', 409)


def boards_action(db, project, scene_id):
    if not enrolled(db, project['id']) or not scene_id:
        raise Problem('A boards revision requires an enrolled production scene.', 409)
    scene_of(project, scene_id)
    stage = next(row for row in project['stage_status'] if row['id'] == 'boards')
    stages = stage_ids(project)
    prior_stages = set(stages[:stages.index('boards')])
    inputs, required = [], set()
    for artifact in project['artifacts']:
        key = artifact['approved_version_id']
        if not key or artifact['stage'] not in prior_stages or artifact['scene_id'] not in (None, scene_id):
            continue
        version = next(v for v in artifact['versions'] if v['id'] == key)
        if version['stale']:
            continue
        inputs.append(key)
        if any(item['id'] == artifact['stage'] and item['kind'] == artifact['kind'] for item in project['stage_status']):
            required.add(artifact['stage'])
    if required != prior_stages:
        attempts = db.execute('SELECT data FROM production_asset_attempts WHERE project_id=? AND scene_id=?',
                              (project['id'], scene_id))
        if not any(json.loads(row['data'])['status'] in WAITING_IMAGE for row in attempts):
            raise Problem('Approve current screenplay and measured scratch timing before claiming boards.', 409)
    return {'stage': 'boards', 'name': stage['name'], 'state': 'ready', 'instruction': stage['instruction'],
            'deliverable': stage['deliverable'], 'checks': stage['checks'], 'inputs': inputs, 'scene_id': scene_id}


def managed_board_override(db, project, scene_id, stage):
    return stage == 'boards' and scene_id is not None and bool(enrolled(db, project['id']))


def verify_boards_claim(store, db, project, scene_id):
    try:
        ProductionAssetsService(store)._context(db, project, scene_id)
    except Problem:
        rows = db.execute('SELECT data FROM production_asset_attempts WHERE project_id=? AND scene_id=?',
                          (project['id'], scene_id))
        if not any(json.loads(row['data'])['status'] in WAITING_IMAGE for row in rows):
            raise


class ProductionAssetsService:
    def __init__(self, store):
        self.store = store

    def _lease_fields(self, project, scene, task_id, token):
        C.sid(project)
        C.sid(scene)
        C.sid(task_id)
        if not isinstance(token, str) or not 1 <= len(token) <= 128:
            raise Problem('Supply a valid private boards lease.', 409)

    def _lease(self, db, project, scene, task_id, token):
        if not enrolled(db, project):
            raise Problem('Production asset registration requires explicit managed story enrollment.', 409)
        claim = self.store._check_claim(db, task_id, token, project)
        if claim['stage'] != 'boards' or claim['scene_id'] != scene:
            raise Problem('Use a live boards claim for this exact scene.', 409)
        return claim

    def _private(self, db, value):
        C.portable(value, tuple(row['token'] for row in db.execute('SELECT token FROM tasks')))

    def _context(self, db, p, scene_id):
        if not enrolled(db, p['id']):
            raise Problem('This scene uses the manual production workflow.', 409)
        scene = scene_of(p, scene_id)
        story = StoryService(self.store)
        plan = story._active_plan(db, p['id'])
        if not plan or scene_snapshot(p) != plan['data']['after']:
            raise Problem('Approve a current managed screenplay before producing assets.', 409)
        mapping = next((row for row in plan['data']['mapping'] if row['scene_id'] == scene_id), None)
        if mapping is None:
            raise Problem('Scene is absent from the active approved screenplay.', 409)
        try:
            source, _, script = story._source(db, p, plan['version_id'], 'screenplay', approved=True, latest=False)
            premise = story._pin(db, p, source['premise'], 'premise')
            comic = story._pin(db, p, source['comic'], 'comic_pages')
            story._validate(db, p, find_version(p, script['id'])[0], script, source, 'screenplay')
        except (Problem, ValueError, OSError, TypeError, KeyError):
            raise Problem('The approved screenplay or its comic and selected skill evidence changed.', 409) from None
        package = next(row for row in source['packages'] if row['id'] == mapping['package_id'])
        candidates = [version for a in p['artifacts'] if a['scene_id'] == scene_id and a['stage'] == 'audio' and a['kind'] == 'audio'
                      for version in a['versions'] if a['approved_version_id'] == version['id'] and not version['stale']
                      and version['metadata'].get('temporary_audio') is True and script['id'] in version['inputs']]
        completed = {job['data'].get('version_id') for job in p['jobs'] if job['scene_id'] == scene_id
                     and job['kind'] == 'scratch_audio' and job['status'] == 'completed' and job['data'].get('timing_passed') is True}
        candidates = [version for version in candidates if version['id'] in completed]
        if len(candidates) != 1:
            raise Problem('Approve one current measured AudioService scratch bundle for this scene.', 409)
        scratch = candidates[0]
        try:
            file_map = self._scratch_map(scratch)
            def read(name):
                return file_bytes(self.store, scratch, file_map[name], SCRATCH_LIMIT if name.endswith('.wav') else C.MAX_JSON)
            def canonical(runtime):
                story.guard_audio(db, p['id'], scene_id, runtime)
                if 'original-source.json' in file_map:
                    story.guard_audio(db, p['id'], scene_id, load_finite_json(read('original-source.json')))
            cues = scratch_bundle(read, canonical)
            evidence = [descriptor_pin(scratch, index) for index in range(len(scratch['files']))]
            for pin in evidence:
                file_bytes(self.store, scratch, pin['file_index'], SCRATCH_LIMIT)
        except (Problem, ValueError, OSError, TypeError, KeyError, OverflowError):
            raise Problem('Current measured scratch audio is missing, changed or contradicts the canonical scene. Review a new measured bundle.', 409) from None
        context = {'screenplay_version_id': script['id'], 'screenplay_sha256': script['files'][0]['sha256'],
                   'package_id': package['id'], 'scene_revision': scene['revision'], 'direction_hash': direction_hash(p),
                   'scratch_audio_version_id': scratch['id'], 'scratch_mix_sha256': scratch['files'][file_map['mix.wav']]['sha256'],
                   'scratch_cues_sha256': scratch['files'][file_map['cue-sheet.csv']]['sha256']}
        _, comic_version = find_version(p, source['comic']['version_id'])
        pages = [{'page_id': page['page_id'], 'pin': descriptor_pin(comic_version, page['file_index'])} for page in comic['pages']]
        derived = projection(source, premise, pages, package, cues)
        return context, derived, evidence

    @staticmethod
    def _scratch_map(version):
        mapping = version['metadata'].get('bundle_file_map')
        if not isinstance(mapping, list) or len(mapping) != len(version['files']):
            raise ValueError
        file_map = {}
        for i, entry in enumerate(mapping):
            if type(entry.get('file_index')) is not int or entry['file_index'] != i or entry['relative_path'] in file_map:
                raise ValueError
            file_map[entry['relative_path']] = i
        return file_map

    def _current(self, db, p, scene, expected):
        actual, projection, scratch_evidence = self._context(db, p, scene)
        if expected != actual:
            raise Problem('Scene sources changed. Refresh the exact production asset context.', 409)
        return projection, scratch_evidence

    def _artifact(self, db, p, scene, version_id, role, *, approved=False, latest=False, history_approval=False):
        artifact, version = find_version(p, version_id)
        receipt = receipt_for(db, version_id)
        if not receipt or receipt['project_id'] != p['id'] or (scene is not None and receipt['scene_id'] != scene) or receipt['role'] != role:
            raise Problem('Expected an exact trusted production asset receipt at the matching scene and role.', 409)
        if latest and artifact['latest']['id'] != version_id:
            raise Problem('Use the latest exact production asset revision.', 409)
        if approved and (version['status'] != 'approved' or version['stale'] or
                         not history_approval and artifact['approved_version_id'] != version_id):
            raise Problem('The exact production asset needs current human approval.', 409)
        return raw_manifest(self.store, receipt, artifact, version), artifact, version

    def _pin(self, p, pin, *, allow_unapproved=False):
        a, v = find_version(p, pin['version_id'])
        if v['stale'] or not allow_unapproved and a['approved_version_id'] != v['id']:
            raise Problem('Reference pins require the exact current approved source.', 409)
        raw = file_bytes(self.store, v, pin['file_index'], SCRATCH_LIMIT)
        if C.sha(raw) != pin['sha256']:
            raise Problem('The approved source file does not match its exact pin.', 409)
        return raw

    def _request_contract(self, p, projection, payload):
        C.image_request(payload)
        shots = {shot['shot_id'] for shot in projection['shots']}
        cast = {row['id'] for row in projection['cast']}
        locked = {row['id'] for row in payload['cast_locks']}
        if not locked <= cast:
            raise Problem('Cast continuity locks must use permanent premise cast IDs.')
        for entry in payload['entries']:
            if not set(entry['shot_ids']) <= shots or not (set(entry['identity_ids']) & cast) <= locked:
                raise Problem('Image outputs must target scene shots and retain a lock for every canonical cast identity.')
            for pin in entry['source_pins']:
                self._pin(p, pin)

    def _target(self, db, p, scene, source):
        role, target = source['role'], source['expected_target']
        if target is None:
            if role in ('storyboard', 'final_audio'):
                row = db.execute('SELECT 1 FROM production_asset_receipts WHERE project_id=? AND scene_id=? AND role=?',
                                 (p['id'], scene, role)).fetchone()
                if row:
                    raise Problem('Use the exact latest artifact revision when replacing this production deliverable.', 409)
            if role == 'image_request':
                slot = source['payload']['slot_id']
                for _, v in self._latest_roles(db, p, scene, role):
                    if self._request_slot(db, v['id']) == slot:
                        raise Problem('Revise the exact existing image request for this scene slot.', 409)
            return
        artifact, version = find_version(p, target['expected_version'])
        receipt = receipt_for(db, version['id'])
        if (not receipt or receipt['scene_id'] != scene or receipt['role'] != role
                or artifact['id'] != target['artifact_id'] or artifact['latest']['id'] != version['id']):
            raise Problem('Revision does not match the exact latest production artifact and role.', 409)
        if role == 'image_request' and self._request_slot(db, version['id']) != source['payload']['slot_id']:
            raise Problem('Revision must preserve its reserved scene slot.', 409)

    def _request_slot(self, db, version):
        record = db.execute('SELECT slot_id FROM production_asset_requests WHERE version_id=?', (version,)).fetchone()
        return record['slot_id'] if record else None

    def _latest_roles(self, db, p, scene, role):
        for a in p['artifacts']:
            if a['scene_id'] == scene and a['stage'] == 'boards' and a['kind'] == C.ROLES[role] and a['latest'] is not None:
                receipt = receipt_for(db, a['latest']['id'])
                if receipt and receipt['role'] == role:
                    yield a, a['latest']

    def _capture(self, file_paths, limit):
        files = C.items(file_paths, 'Ordered imported files', 0, C.MAX_FILES)
        result, total = [], 0
        for path in files:
            try:
                if not isinstance(path, str) or len(path) > 4096 or not Path(path).is_absolute() or not Path(path).is_file():
                    raise ValueError
                with Path(path).open('rb') as stream:
                    raw = stream.read(min(limit, C.MAX_SUBMISSION - total) + 1)
            except (ValueError, OSError):
                raise Problem('Choose a readable explicit local source file.') from None
            total += len(raw)
            if not raw or len(raw) > limit or total > C.MAX_SUBMISSION:
                raise Problem('Review media exceeds the per-file or aggregate import bound.')
            result.append(raw)
        return result

    def _attempt_row(self, db, project, scene, attempt_id):
        C.sid(attempt_id)
        row = self.store.required(db, 'production_asset_attempts', attempt_id)
        if row['project_id'] != project or row['scene_id'] != scene:
            raise Problem('Image attempt does not belong to the exact production scene.', 409)
        return row, json.loads(row['data'])

    def _attempt_state(self, db, row, data=None):
        data = data if data is not None else json.loads(row['data'])
        bindings = [dict(out) for out in db.execute("""SELECT output_id,version_id,file_index,sha256,created
                                                      FROM production_asset_bindings WHERE attempt_id=? ORDER BY rowid""", (row['id'],))]
        return {'attempt_id': row['id'], 'scene_id': row['scene_id'], 'slot_id': row['slot_id'],
                'request_version_id': row['request_version_id'], 'created': row['created'], 'status': data['status'],
                'reserved_output_ids': data['output_ids'], 'reserved_count': len(data['output_ids']),
                'verified_count': len(bindings), 'bindings': bindings, 'returned_files': data['returned_files'],
                'correlation': data['correlation'], 'results': data['results']}

    def save_asset_image_request(self, project_id, scene_id, source, task_id, token):
        return self._register(project_id, scene_id, source, [], ('image_request',), task_id, token)

    def begin_asset_image_attempt(self, project_id, scene_id, request_version_id, task_id, token):
        self._lease_fields(project_id, scene_id, task_id, token)
        C.sid(request_version_id)
        with self.store.db(True) as db:
            self._lease(db, project_id, scene_id, task_id, token)
            p = self.store._project(db, project_id)
            manifest, _, _ = self._artifact(db, p, scene_id, request_version_id, 'image_request', approved=True, latest=True)
            self._current(db, p, scene_id, manifest['context'])
            payload = manifest['payload']
            if payload['tool'] != 'active-session:imagegen':
                raise Problem('An explicitly supplied image request consumes zero generation attempts.', 409)
            for row in db.execute('SELECT * FROM production_asset_attempts WHERE project_id=? AND scene_id=? AND slot_id=?',
                                  (project_id, scene_id, payload['slot_id'])):
                if row['request_version_id'] == request_version_id or json.loads(row['data'])['status'] in WAITING_IMAGE:
                    raise Problem('The request or scene slot already has an attempt. Reconcile it before any new call.', 409)
            attempt_id = ident('asset_attempt')
            data = {'status': 'in_progress', 'output_ids': [entry['output_id'] for entry in payload['entries']],
                    'returned_files': [], 'correlation': None, 'results': []}
            db.execute('INSERT INTO production_asset_attempts VALUES(?,?,?,?,?,?,?)',
                       (attempt_id, project_id, scene_id, request_version_id, payload['slot_id'], encode(data), now()))
            row, _ = self._attempt_row(db, project_id, scene_id, attempt_id)
            return self._attempt_state(db, row, data)

    def record_asset_image_attempt(self, project_id, scene_id, attempt_id, result, task_id, token):
        self._lease_fields(project_id, scene_id, task_id, token)
        result = C.attempt_result(result, token)
        with self.store.db(True) as db:
            self._lease(db, project_id, scene_id, task_id, token)
            self._private(db, result)
            row, data = self._attempt_row(db, project_id, scene_id, attempt_id)
            if any(all(entry.get(key) == value for key, value in result.items()) for entry in data['results']):
                return self._attempt_state(db, row, data)
            if data['status'] not in WAITING_IMAGE or (data['returned_files'] and result['status'] != 'returned'):
                raise Problem('This image attempt has retained output or terminal evidence that cannot be overwritten.', 409)
            if len(data['results']) >= 100:
                raise Problem('Image attempt evidence has reached the retained reconciliation limit.', 409)
            declarations = {entry['output_id']: entry for entry in data['returned_files']}
            requested_order = data['output_ids']
            submitted = [entry['output_id'] for entry in result['returned_files']]
            if submitted != [key for key in requested_order if key in submitted]:
                raise Problem('Return only reserved output IDs in the original request order.', 409)
            if data['correlation'] and result['correlation'] not in (None, data['correlation']):
                raise Problem('Reconciliation cannot change the original tool correlation.', 409)
            for item in result['returned_files']:
                if item['output_id'] in declarations and declarations[item['output_id']] != item:
                    raise Problem('Reconciliation cannot overwrite a declared image digest or name.', 409)
                declarations[item['output_id']] = item
            data.update(status=result['status'], returned_files=[declarations[k] for k in requested_order if k in declarations],
                        correlation=result['correlation'] or data['correlation'])
            data['results'].append({**result, 'recorded': now()})
            db.execute('UPDATE production_asset_attempts SET data=? WHERE id=?', (encode(data), attempt_id))
            return self._attempt_state(db, row, data)

    def register_asset_visuals(self, project_id, scene_id, source, file_paths, task_id, token):
        return self._register(project_id, scene_id, source, file_paths, ('clean_references', 'storyboard'), task_id, token)

    def register_final_audio(self, project_id, scene_id, source, file_paths, task_id, token):
        return self._register(project_id, scene_id, source, file_paths, ('final_audio',), task_id, token)

    def _clean_ref(self, db, p, scene, pin):
        source, _, version = self._artifact(db, p, scene, pin['version_id'], 'clean_references', approved=True)
        entry = next((row for row in source['payload']['entries'] if row['file_index'] == pin['file_index']), None)
        if not entry or entry['sha256'] != pin['sha256'] or ('role' in pin and entry['allowed_flow_role'] != pin['role']):
            raise Problem('Flow and reuse require an exact approved clean file and eligible role.', 409)
        raw = self._pin(p, pin)
        return source, entry, raw

    def _visual_material(self, db, p, scene, source, projection, files):
        role, payload = source['role'], source['payload']
        approved, historical_art, authorization = [], [], []

        def verify_source(pin):
            self._pin(p, pin)
            approved.append(pin)

        def verify_output(binding, entry, expected_role, image, file_index):
            request, _, _ = self._artifact(db, p, scene, binding['request_version_id'], 'image_request', approved=True,
                                           history_approval=binding['attempt_id'] is not None)
            if request['context'] != source['context']:
                raise Problem('Image authorization belongs to a different scene source revision.', 409)
            requested = next((row for row in request['payload']['entries'] if row['output_id'] == entry['output_id']), None)
            if requested is None or (requested['asset_role'], requested['identity_ids'], requested['shot_ids'], requested['format']) != (
                    expected_role, entry['identity_ids'], entry['shot_ids'], image['format']):
                raise Problem('Artwork role, identity, shot use and format must match the exact authorized output.', 409)
            generated = request['payload']['tool'] == 'active-session:imagegen'
            if generated != bool(binding['attempt_id']):
                raise Problem('Generated outputs require their exact recorded attempt; supplied outputs consume no call.', 409)
            if expected_role == 'clean_reference':
                if entry['rights'] != request['payload']['rights'] or generated and entry['provenance']['service'] != request['payload']['tool']:
                    raise Problem('Clean origin and rights must agree with the approved image request.')
            approved.extend(requested['source_pins'])
            authorization.append({**binding, 'file_index': file_index, 'sha256': image['sha256']})

        def verify_reuse(entry, definitions, image):
            pin = entry['reuse_pin']
            original, origin, _ = self._clean_ref(db, p, None, pin)
            old_definitions = [stable_identity(row) for row in original['payload']['identity_defs'] if row['id'] in origin['identity_ids']]
            new_definitions = [stable_identity(row) for row in definitions if row['id'] in entry['identity_ids']]
            if (entry['identity_ids'] != origin['identity_ids'] or new_definitions != old_definitions
                    or image['sha256'] != origin['sha256'] or entry['provenance'] != origin['provenance']
                    or entry['rights'] != origin['rights']):
                raise Problem('Reuse must preserve exact approved clean bytes, permanent identities, continuity, provenance and rights.', 409)
            approved.append(pin)

        def verify_refs(groups):
            identities, uses = {}, {}
            hashes = {}
            for pin in [pin for group in groups.values() for pin in group]:
                manifest, entry, _ = self._clean_ref(db, p, scene, pin)
                if manifest['context'] != source['context']:
                    raise Problem('Approved clean references must match the current scene source context.', 409)
                key = entry['pixel_sha256']
                if key in hashes and hashes[key] != (pin['version_id'], pin['file_index']):
                    raise Problem('Duplicate decoded clean imagery cannot stand in for different approved references.')
                hashes[key] = (pin['version_id'], pin['file_index'])
                approved.append({k: pin[k] for k in ('version_id', 'file_index', 'sha256')})
                for definition in manifest['payload']['identity_defs']:
                    identity = definition['id']
                    if identity in entry['identity_ids']:
                        if identity in identities and stable_identity(identities[identity]) != stable_identity(definition):
                            raise Problem('An identity cannot change its permanent definition across referenced files.')
                        identities[identity] = definition
                        uses.setdefault(identity, set()).update(entry['shot_ids'])
            return {key: row['class'] for key, row in identities.items()}, uses

        def verify_art(pin, entry):
            upstream, version = find_version(p, pin['version_id'])
            story_role = version.get('metadata', {}).get('story', {}).get('role')
            if story_role in ('sample', 'comic_pages'):
                comic, _, _ = StoryService(self.store)._source(db, p, version['id'], story_role, approved=True, latest=False)
                shot = next(shot for shot in projection['shots'] if shot['shot_id'] == entry['shot_ids'][0])
                page = next((page for page in comic['pages'] if page['file_index'] == pin['file_index']), None)
                if page is None or story_role == 'comic_pages' and page['page_id'] not in shot['comic_page_ids']:
                    raise Problem('Pinned comic artwork must belong to an approved page used by the panel shot.')
                approved.append(pin)
                return self._pin(p, pin)
            existing, _, _ = self._artifact(db, p, scene, pin['version_id'], 'storyboard', approved=True)
            art = next((panel for panel in existing['payload']['panels'] if panel['artwork']['file_index'] == pin['file_index']), None)
            if not art or art['shot_id'] != entry['shot_ids'][0] or art['artwork']['sha256'] != pin['sha256']:
                raise Problem('Pin only approved original storyboard artwork for the same scene and shot.', 409)
            identity_ids = art['cast_ids'] + art['location_ids'] + art['prop_ids']
            if identity_ids != entry['identity_ids']:
                raise Problem('Pinned original artwork must retain its reviewed on-screen identities.', 409)
            historical_art.append(pin)
            return self._pin(p, pin)

        if role == 'clean_references':
            normalized, media = clean_manifest(payload, projection, files, verify_source, verify_output, verify_reuse)
        else:
            normalized, media = storyboard_manifest(payload, projection, files, verify_refs, verify_output, verify_art)
        return normalized, media, approved, historical_art, authorization

    def _compare_visuals(self, db, p, manifest, version_id=None):
        role, payload = manifest['role'], manifest['payload']
        if role not in ('clean_references', 'storyboard'):
            return
        is_clean = role == 'clean_references'
        new_items = payload['entries'] if is_clean else [panel['artwork'] for panel in payload['panels']]
        new_pixels = {row['pixel_sha256'] for row in new_items}
        if not is_clean:
            new_pixels.update(panel['label']['pixel_sha256'] for panel in payload['panels'])
        prior_board_pixels, prior_clean = set(), []
        for row in db.execute("""SELECT r.version_id,r.role,p.data FROM production_asset_receipts r
                                 JOIN production_asset_visual_profiles p ON p.version_id=r.version_id
                                 WHERE r.project_id=?""", (p['id'],)):
            if row['version_id'] == version_id:
                continue
            prior = json.loads(row['data'])
            if row['role'] == 'storyboard':
                prior_board_pixels.update(prior['pixels'])
            else:
                _, version = find_version(p, row['version_id'])
                prior_clean.append((prior, version['status'] == 'approved'))
        if not is_clean:
            if any(entry['pixel_sha256'] in new_pixels for prior, _ in prior_clean for entry in prior['entries']):
                raise Problem('Clean reference pixels cannot be imported as original or labeled board art.')
            uploaded = [panel['artwork'] for panel in payload['panels'] if panel['artwork']['input_pin'] is None]
            if version_id is None and any(row['pixel_sha256'] in prior_board_pixels for row in uploaded):
                raise Problem('Use an eligible pinned original for a previously registered board image.')
            return
        # Comic receipts carry decoded hashes for page and sample review art.
        for receipt in db.execute("SELECT * FROM story_receipts WHERE project_id=? AND role IN ('sample','comic_pages')", (p['id'],)):
            _, version = find_version(p, receipt['version_id'])
            try:
                comic = load_finite_json(file_bytes(self.store, version, 0, C.MAX_JSON))
            except Problem:
                continue  # This old review document cannot participate in current source pins.
            if any(row['pixel_sha256'] in new_pixels for row in comic['image_data']):
                raise Problem('Managed review artwork cannot be relabeled as a clean reference.')
        if new_pixels & prior_board_pixels:
            raise Problem('Original board and labeled review artwork cannot be relabeled as clean references.')
        new_defs = {row['id']: stable_identity(row) for row in payload['identity_defs']}
        for prior, approved in prior_clean:
            if approved and any(row['id'] in new_defs and row != new_defs[row['id']] for row in prior['identities']):
                raise Problem('Permanent clean identity definition and continuity locks changed. Use the original approved definition.')
            for previous in prior['entries']:
                for row in new_items:
                    if previous['pixel_sha256'] != row['pixel_sha256']:
                        continue
                    if row['reuse_pin'] is None or row['identity_ids'] != previous['identity_ids'] or row['sha256'] != previous['sha256']:
                        raise Problem('Reuse identical clean pixels only by pinning exact approved bytes for the same identity.')

    def _validate_bindings(self, db, p, scene, manifest, registered_version=None):
        for binding in manifest['evidence']['authorizations']:
            request_id, attempt_id, output_id = (binding[key] for key in ('request_version_id', 'attempt_id', 'output_id'))
            request, _, _ = self._artifact(db, p, scene, request_id, 'image_request', approved=True,
                                           history_approval=attempt_id is not None)
            if request['context'] != manifest['context']:
                raise Problem('Image authorization is outside the exact captured scene source context.', 409)
            if attempt_id is None:
                committed = db.execute('''SELECT version_id,file_index,sha256 FROM production_asset_supplied_bindings
                                          WHERE request_version_id=? AND output_id=?''', (request_id, output_id)).fetchone()
                if registered_version is None and committed:
                    raise Problem('This supplied image output has already been verified. Use its exact pinned original.', 409)
                if registered_version is not None and (not committed or tuple(committed) != (registered_version, binding['file_index'], binding['sha256'])):
                    raise Problem('The verified supplied image output binding is missing or changed.', 409)
                continue
            row, data = self._attempt_row(db, p['id'], scene, attempt_id)
            claimed = next((item for item in data['returned_files'] if item['output_id'] == output_id), None)
            committed = db.execute('SELECT version_id,file_index,sha256 FROM production_asset_bindings WHERE attempt_id=? AND output_id=?',
                                   (attempt_id, output_id)).fetchone()
            if row['request_version_id'] != request_id or not claimed or claimed['sha256'] != binding['sha256']:
                raise Problem('Captured image bytes do not match the declared output of the exact reserved attempt.', 409)
            if registered_version is None:
                if committed or data['status'] != 'returned':
                    raise Problem('This returned output is already bound or the call is unresolved. Reconcile the existing attempt.', 409)
            elif not committed or tuple(committed) != (registered_version, binding['file_index'], binding['sha256']):
                raise Problem('The exact verified image output binding is missing or changed.', 409)

    def _bind_verified(self, db, version, authorization):
        for binding in authorization:
            attempt_id = binding['attempt_id']
            if attempt_id is None:
                db.execute('INSERT INTO production_asset_supplied_bindings VALUES(?,?,?,?,?)',
                           (binding['request_version_id'], binding['output_id'], version, binding['file_index'], binding['sha256']))
                continue
            db.execute('INSERT INTO production_asset_bindings VALUES(?,?,?,?,?,?)',
                       (attempt_id, binding['output_id'], version, binding['file_index'], binding['sha256'], now()))
        for key in {row['attempt_id'] for row in authorization if row['attempt_id'] is not None}:
            row = self.store.required(db, 'production_asset_attempts', key)
            data = json.loads(row['data'])
            count = db.execute('SELECT COUNT(*) FROM production_asset_bindings WHERE attempt_id=?', (key,)).fetchone()[0]
            if count == len(data['output_ids']):
                data.update(status='succeeded', succeeded_at=now())
                db.execute('UPDATE production_asset_attempts SET data=? WHERE id=?', (encode(data), key))

    def _register(self, project, scene, source, file_paths, roles, task_id, token):
        self._lease_fields(project, scene, task_id, token)
        source = C.source(source, roles, token)
        role = source['role']
        if role == 'image_request':
            C.image_request(source['payload'])
        limit = C.MAX_AUDIO_SAMPLES * 2 + 65536 if role == 'final_audio' else C.MAX_IMAGE
        with self.store.db() as db:
            self._lease(db, project, scene, task_id, token)
        files = self._capture(file_paths, limit)
        input_hash = C.sha(C.finite({'source_sha256': C.sha(C.finite(source)), 'files': [C.sha(raw) for raw in files]}))
        with self.store.db() as db:
            p = self.store._project(db, project)
            self._private(db, source)
            projection, scratch_pins = self._current(db, p, scene, source['context'])
            existing = db.execute("""SELECT * FROM production_asset_receipts
                                     WHERE project_id=? AND scene_id=? AND role=? AND input_sha256=?""",
                                  (project, scene, role, input_hash)).fetchone()
            if existing:
                a, v = find_version(p, existing['version_id'])
                if a['latest']['id'] == v['id'] and not v['stale']:
                    return saved_response(a, v, raw_manifest(self.store, existing, a, v, files=False))
                raise Problem('This exact import is already retained in production history. Refresh the current version.', 409)
            self._target(db, p, scene, source)
            approved, historical, auth = [], [], []
            if role == 'image_request':
                payload, media = source['payload'], []
                self._request_contract(p, projection, payload)
                approved = [pin for entry in payload['entries'] for pin in entry['source_pins']]
            elif role == 'final_audio':
                payload, media = assemble_final(source['payload'], projection, files)
            else:
                payload, media, approved, historical, auth = self._visual_material(db, p, scene, source, projection, files)
            evidence = {'scratch_pins': scratch_pins, 'approved_pins': dedup_pins(approved),
                        'pinned_artwork': historical, 'authorizations': auth}
            manifest = {**source, 'project_id': project, 'scene_id': scene, 'payload': payload, 'evidence': evidence,
                        'registered_media': [{'file_index': i, 'name': name, 'size': len(blob), 'sha256': C.sha(blob)}
                                             for i, (name, blob) in enumerate(media, 1)]}
            self._private(db, manifest)
            raw = C.finite(manifest)
            self._compare_visuals(db, p, manifest)
            self._validate_bindings(db, p, scene, manifest)
            upstream = {source['context'][key] for key in ('scratch_audio_version_id', 'screenplay_version_id')}
            # Core prior inputs are authoritative. Optional prior receipts can
            # still travel with the existing claim without changing file roles.
            inputs = list(boards_action(db, p, scene)['inputs'])
            if upstream - set(inputs):
                raise Problem('Review current required source artifacts before registering production assets.', 409)
            inputs += [pin['version_id'] for pin in evidence['approved_pins']]
            inputs += [entry['request_version_id'] for entry in auth if entry['attempt_id'] is None]
            inputs = list(dict.fromkeys(inputs))
            if len(inputs) > 100:
                raise Problem('Production manifest uses too many distinct artifact versions.')
        metadata = {'production_assets': {'schema_version': 1, 'role': role, 'source_file_index': 0,
                                          'source_sha256': C.sha(raw), 'package_id': source['context']['package_id']}}
        prompt, review_metadata = media_review_fields(role, payload)
        metadata.update(review_metadata)
        write = {'title': TITLES[role], 'kind': C.ROLES[role], 'stage': 'boards', 'scene_id': scene,
                 'content': TITLES[role], 'prompt': prompt, 'inputs': inputs, 'metadata': metadata,
                 'task_id': task_id, 'task_token': token, 'inherit_files': False}
        if source['expected_target']:
            write.update(source['expected_target'])

        def guard(db, p):
            self._lease(db, project, scene, task_id, token)
            self._private(db, manifest)
            _, current_scratch = self._current(db, p, scene, source['context'])
            if current_scratch != scratch_pins:
                raise Problem('Measured scratch files changed during production import.', 409)
            self._target(db, p, scene, source)
            if not set(boards_action(db, p, scene)['inputs']) <= set(inputs):
                raise Problem('Production sources changed during import.', 409)
            for pin in evidence['approved_pins'] + evidence['pinned_artwork']:
                self._pin(p, pin)
            self._compare_visuals(db, p, manifest)
            self._validate_bindings(db, p, scene, manifest)

        def receipt(db, artifact_id, version_id):
            db.execute('INSERT INTO production_asset_receipts VALUES(?,?,?,?,?,?,?)',
                       (version_id, project, scene, role, C.sha(raw), input_hash, now()))
            if role == 'image_request':
                db.execute('INSERT INTO production_asset_requests VALUES(?,?)', (version_id, payload['slot_id']))
            if role in ('clean_references', 'storyboard'):
                db.execute('INSERT INTO production_asset_visual_profiles VALUES(?,?)',
                           (version_id, encode(visual_profile(role, payload))))
            row = self.store.required(db, 'versions', version_id)
            version = {**json.loads(row['data']), 'id': version_id}
            artifact = self.store.required(db, 'artifacts', artifact_id)
            raw_manifest(self.store, receipt_for(db, version_id), artifact, version)
            self._bind_verified(db, version_id, auth)
            self._validate_bindings(db, p, scene, manifest, registered_version=version_id)
            if payload.get('timing_passed', True):
                value = json.loads(row['data'])
                value['submitted'] = True
                db.execute('UPDATE versions SET data=? WHERE id=?', (encode(value), version_id))
                self.store.event(db, project, 'review', f'Submitted {TITLES[role]} for exact human review', 'production assets')

        saved = self.store.add_version(project, write, [('production-asset.json', raw), *media], actor='production assets',
                                       guard=guard, _asset_receipt=receipt)
        status = 'in_review' if payload.get('timing_passed', True) else 'draft'
        return {**saved, 'role': role, 'status': status, 'review_required': True, 'human_review_required': True,
                'timing_issues': payload.get('timing_issues', [])}

    def get_production_assets(self, project_id, scene_id):
        C.sid(project_id)
        C.sid(scene_id)
        with self.store.db() as db:
            p = self.store._project(db, project_id)
            scene_of(p, scene_id)
            return self._read(db, p, scene_id)

    def _read(self, db, p, scene):
        managed = bool(enrolled(db, p['id']))
        context, projected, blockers = None, None, []
        if managed:
            try:
                context, projected, _ = self._context(db, p, scene)
                self._private(db, projected)
            except Problem as error:
                context, projected = None, None
                blockers.append(str(error))
        else:
            blockers.append('Manual production scene. Structured asset evidence is unverified.')
        artifacts, requests, attempts = [], [], []
        for a in p['artifacts']:
            if a['scene_id'] != scene or a['stage'] != 'boards':
                continue
            for v in a['versions']:
                receipt = receipt_for(db, v['id'])
                if not receipt and a['kind'] != 'storyboard':
                    continue
                issue, mf = [], None
                role = receipt['role'] if receipt else 'legacy_storyboard'
                if receipt:
                    try:
                        mf = raw_manifest(self.store, receipt, a, v)
                        self._private(db, mf)
                    except Problem:
                        issue.append('Registered production files or receipt changed.')
                elif managed:
                    issue.append('Legacy board is readable and requires a trusted managed replacement.')
                if v['stale']:
                    issue.append('Current source or file integrity changed.')
                if mf:
                    issue.extend(mf['payload'].get('timing_issues', []))
                descriptors = [file_descriptor(file, i, mf) if receipt else
                               {'file_index': i, 'role': 'unverified', 'name': f'Historical file {i + 1}',
                                'mime': file['mime'], 'size': file['size'], 'sha256': file['sha256']}
                               for i, file in enumerate(v['files'])]
                row = {'artifact_id': a['id'], 'version_id': v['id'], 'number': v['number'], 'role': role,
                       'status': v['status'], 'stale': v['stale'], 'current': a['latest']['id'] == v['id'],
                       'approved': a['approved_version_id'] == v['id'], 'created': v['created'], 'files': descriptors,
                       'manifest': mf, 'issues': issue}
                artifacts.append(row)
                if role == 'image_request':
                    requests.append(row)
        for row in db.execute('SELECT * FROM production_asset_attempts WHERE project_id=? AND scene_id=? ORDER BY rowid DESC', (p['id'], scene)):
            attempts.append(self._attempt_state(db, row))
        unresolved = list(dict.fromkeys(attempt['slot_id'] for attempt in attempts if attempt['status'] in WAITING_IMAGE))
        if unresolved:
            blockers.append('Reconcile the listed unresolved image slots before another call for those slots.')
        def ready(role):
            return context is not None and any(a['role'] == role and a['approved'] and not a['stale'] and a['manifest'] for a in artifacts)
        board_ready, audio_ready = ready('storyboard'), ready('final_audio')
        if managed and not board_ready:
            blockers.append('Current complete labeled boards and clean references await production or exact director review.')
        if managed and not audio_ready:
            blockers.append('Final audio needs explicit source, rights and intent decisions with an approved measured audition.')
        return {'project_id': p['id'], 'scene_id': scene, 'managed': managed, 'context': context, 'projection': projected,
                'artifacts': artifacts, 'requests': requests, 'attempts': attempts, 'unresolved_slot_ids': unresolved,
                'blockers': blockers, 'boards_ready': board_ready, 'final_audio_ready': audio_ready,
                'affected_scene_ids': [scene] if any(a['stale'] for a in artifacts) else []}

    def progress(self, project_id):
        """Provide a concise scene handoff alongside the dedicated exact read surface."""
        with self.store.db() as db:
            p = self.store._project(db, project_id)
            ready = {}
            for artifact in p['artifacts']:
                approved = artifact['approved_version_id']
                if not approved or artifact['stage'] != 'boards':
                    continue
                version = next(row for row in artifact['versions'] if row['id'] == approved)
                if not version['stale'] and (receipt := receipt_for(db, approved)):
                    ready.setdefault(artifact['scene_id'], set()).add(receipt['role'])
            slots = {}
            for row in db.execute('SELECT scene_id,slot_id,data FROM production_asset_attempts WHERE project_id=?', (project_id,)):
                if json.loads(row['data'])['status'] in WAITING_IMAGE:
                    slots.setdefault(row['scene_id'], set()).add(row['slot_id'])
            return [{'scene_id': scene['id'], 'boards_ready': 'storyboard' in ready.get(scene['id'], ()),
                     'final_audio_ready': 'final_audio' in ready.get(scene['id'], ()),
                     'unresolved_slot_ids': sorted(slots.get(scene['id'], ()))} for scene in p['scenes']]

    def portable_manifest(self, project_id):
        with self.store.db() as db:
            p = self.store._project(db, project_id)
            return {'schema_version': 1, 'project_id': project_id,
                    'scenes': [self._read(db, p, scene['id']) for scene in p['scenes']]}


def media_review_fields(role, payload):
    if role == 'storyboard':
        ordered = [f"{mode} {i + 1}: {pin['role']} {pin['version_id']}/{pin['file_index']}"
                   for mode, entries in payload['ordered_flow_references'].items() for i, pin in enumerate(entries)]
        identity_order = ', '.join(key for cls in ('character', 'location', 'prop') for key in payload['identity_usage'][cls])
        return payload['exact_motion_prompt'], {'reference_map': '\n'.join(['On-screen identities: ' + identity_order, *ordered])}
    if role == 'clean_references':
        return '', {'clean_reference_indices': [row['file_index'] for row in payload['entries']]}
    if role == 'final_audio':
        return '', {'duration': payload['audition']['measurement']['duration_seconds'],
                    'audition_file_index': payload['audition']['file_index'], 'timing_passed': payload['timing_passed']}
    return '', {}


def stable_identity(value):
    return {key: value[key] for key in ('id', 'class', 'description', 'continuity_lock')}


def visual_profile(role, payload):
    if role == 'clean_references':
        return {'identities': [stable_identity(row) for row in payload['identity_defs']],
                'entries': [{key: row[key] for key in ('pixel_sha256', 'sha256', 'identity_ids')} for row in payload['entries']]}
    return {'pixels': [panel[key]['pixel_sha256'] for panel in payload['panels'] for key in ('artwork', 'label')]}


def dedup_pins(pins):
    return list({(pin['version_id'], pin['file_index'], pin['sha256']): pin for pin in pins}.values())


def file_descriptor(file, index, manifest):
    role = 'manifest' if index == 0 else 'evidence'
    if manifest:
        payload = manifest['payload']
        if manifest['role'] == 'clean_references' and index:
            role = 'clean_reference'
        elif manifest['role'] == 'storyboard':
            if any(panel['artwork']['file_index'] == index for panel in payload['panels']):
                role = 'panel_art'
            if any(panel['labeled_file_index'] == index for panel in payload['panels']):
                role = 'labeled_panel'
        elif manifest['role'] == 'final_audio' and index:
            audition = payload['audition']
            role = next((f'{stem["role"]}_stem' for stem in audition['stems'] if stem['file_index'] == index), 'source_clip')
            if index == audition['file_index']:
                role = 'audition'
            if index == audition['cue_file_index']:
                role = 'cues'
    return {'file_index': index, 'role': role, 'name': file['name'], 'mime': file['mime'], 'size': file['size'],
            'sha256': file['sha256'], 'archive_path': file['path']}


def saved_response(artifact, version, manifest):
    return {'artifact_id': artifact['id'], 'version_id': version['id'], 'number': version['number'],
            'role': manifest['role'], 'status': version['status'], 'review_required': True, 'human_review_required': True,
            'timing_issues': manifest['payload'].get('timing_issues', [])}


def raw_manifest(store, receipt, artifact, version, *, files=True, cache=None):
    env = version['metadata'].get('production_assets', {})
    key = receipt['source_sha256']
    try:
        if (artifact['project_id'] != receipt['project_id'] or artifact['scene_id'] != receipt['scene_id']
                or artifact['stage'] != 'boards' or artifact['kind'] != C.ROLES[receipt['role']] or version['id'] != receipt['version_id']):
            raise ValueError
        raw = file_bytes(store, version, 0, C.MAX_JSON)
        if C.sha(raw) != key:
            raise ValueError
        manifest = load_finite_json(raw)
        expected = {'schema_version': 1, 'role': receipt['role'], 'source_file_index': 0, 'source_sha256': key,
                    'package_id': manifest['context']['package_id']}
        if (env != expected or manifest['project_id'] != receipt['project_id'] or manifest['scene_id'] != receipt['scene_id']
                or manifest['role'] != receipt['role']
                or manifest['context']['scene_revision'] != version['scene_revision']
                or manifest['context']['direction_hash'] != version['direction_hash']):
            raise ValueError
        review_prompt, review_meta = media_review_fields(receipt['role'], manifest['payload'])
        if version['prompt'] != review_prompt or any(version['metadata'].get(key) != value for key, value in review_meta.items()):
            raise ValueError
        if files:
            for i in range(1, len(version['files'])):
                verify_file_pin(store, version, descriptor_pin(version, i), cache)
        return manifest
    except (ValueError, TypeError, KeyError, IndexError, Problem):
        raise Problem('Production asset source or trusted file evidence changed.', 409) from None


def verify_file_pin(store, version, pin, cache=None):
    key = (version['id'], pin['file_index'], pin['sha256'])
    if cache is not None and key in cache:
        return
    if descriptor_pin(version, pin['file_index']) != pin:
        raise Problem('Pinned production file digest changed.', 409)
    file_bytes(store, version, pin['file_index'], SCRATCH_LIMIT)
    if cache is not None:
        cache.add(key)


def managed_version_stale(store, db, project, artifact, version, versions, file_cache):
    receipt = receipt_for(db, version['id'])
    if not receipt:
        return (artifact['kind'] in ('storyboard', 'audio') and artifact['stage'] == 'boards'
                or 'production_assets' in version['metadata'])
    try:
        mf = raw_manifest(store, receipt, artifact, version, cache=file_cache)
        active = db.execute('SELECT version_id FROM story_plans WHERE project_id=? ORDER BY rowid DESC LIMIT 1', (project,)).fetchone()
        if not active or active['version_id'] != mf['context']['screenplay_version_id']:
            return True
        for pin in mf['evidence']['scratch_pins'] + mf['evidence']['approved_pins'] + mf['evidence']['pinned_artwork']:
            verify_file_pin(store, versions[pin['version_id']], pin, file_cache)
        if any(versions[pin['version_id']]['status'] != 'approved' for pin in mf['evidence']['pinned_artwork']):
            return True
        for binding in mf['evidence']['authorizations']:
            request = versions[binding['request_version_id']]
            if request['status'] != 'approved':
                return True
            verify_file_pin(store, request, descriptor_pin(request, 0), file_cache)
            if binding['attempt_id'] is not None:
                verified = db.execute('SELECT version_id,file_index,sha256 FROM production_asset_bindings WHERE attempt_id=? AND output_id=?',
                                      (binding['attempt_id'], binding['output_id'])).fetchone()
            else:
                verified = db.execute('''SELECT version_id,file_index,sha256 FROM production_asset_supplied_bindings
                                         WHERE request_version_id=? AND output_id=?''',
                                      (binding['request_version_id'], binding['output_id'])).fetchone()
            if not verified or tuple(verified) != (version['id'], binding['file_index'], binding['sha256']):
                return True
        return False
    except (Problem, ValueError, IndexError, KeyError, TypeError, OSError):
        return True


def validate_asset_review(store, db, p, a, v, *, approving=False):
    if not enrolled(db, p['id']):
        return
    receipt = receipt_for(db, v['id'])
    if not receipt:
        if a['kind'] in ('storyboard', 'audio') and a['stage'] == 'boards' or 'production_assets' in v['metadata']:
            raise Problem('Managed storyboards require a trusted scene-local ProductionAssetsService receipt.', 409)
        # A downstream artifact pins the final selection if one was approved
        # when its original upstream snapshot was captured.
        for source in v['inputs']:
            trusted = receipt_for(db, source)
            if trusted:
                upstream_a, upstream_v = find_version(p, source)
                raw_manifest(store, trusted, upstream_a, upstream_v)
        return
    if v['stale'] or approving and a['latest']['id'] != v['id']:
        raise Problem('Review the exact latest production asset against current scene sources.', 409)
    manifest = raw_manifest(store, receipt, a, v)
    service = ProductionAssetsService(store)
    _, scratch = service._current(db, p, a['scene_id'], manifest['context'])
    if manifest['evidence']['scratch_pins'] != scratch:
        raise Problem('Current scratch evidence changed since production registration.', 409)
    for pin in manifest['evidence']['approved_pins']:
        service._pin(p, pin)
    for pin in manifest['evidence']['pinned_artwork']:
        upstream, source = find_version(p, pin['version_id'])
        if upstream['kind'] != 'storyboard' or source['status'] != 'approved':
            raise Problem('Pinned original board artwork was withdrawn from approval.', 409)
        verify_file_pin(store, source, pin)
    service._validate_bindings(db, p, a['scene_id'], manifest, registered_version=v['id'])
    if approving:
        service._compare_visuals(db, p, manifest, v['id'])
    if manifest['role'] == 'final_audio' and not manifest['payload']['timing_passed']:
        raise Problem(' '.join(manifest['payload']['timing_issues']), 409)


def validate_film_references(store, db, p, scene, mode, refs, versions):
    if not enrolled(db, p['id']):
        return
    board_ids = [key for key in versions if (receipt := receipt_for(db, key)) and receipt['role'] == 'storyboard']
    if len(board_ids) != 1:
        raise Problem('Flow preparation requires the current trusted board for this scene.', 409)
    assets = ProductionAssetsService(store)
    manifest, _, _ = assets._artifact(db, p, scene, board_ids[0], 'storyboard', approved=True)
    approved = manifest['payload']['ordered_flow_references'].get(mode, [])
    if [{key: pin[key] for key in ('version_id', 'file_index', 'role')} for pin in approved] != refs or not approved:
        raise Problem('Flow references must exactly match the selected mode and approved board file roles in order.', 409)
    for pin in approved:
        if pin['version_id'] not in versions:
            raise Problem('Flow clean reference is missing from the approved scene package.', 409)
        assets._clean_ref(db, p, scene, pin)
