"""Validate clean identity and storyboard contracts, and compose labeled artwork."""
from . import asset_contracts as C
from .store import Problem

IDENTITY = {'character': 'cast_ids', 'location': 'location_ids', 'prop': 'prop_ids'}


def clean_manifest(payload, projection, files, verify_source, verify_output, verify_reuse):
    C.closed(payload, 'identity_defs', 'entries', 'request_bindings')
    definitions = C.items(payload['identity_defs'], 'Clean identity definitions', 1, 30)
    cast = {row['id'] for row in projection['cast']}
    shots = {row['shot_id'] for row in projection['shots']}
    for row in definitions:
        C.closed(row, 'id', 'class', 'description', 'continuity_lock', 'source_pins')
        C.sid(row['id'])
        C.enum(row['class'], IDENTITY, 'identity class')
        if (row['class'] == 'character') != (row['id'] in cast):
            raise Problem('Character identities must preserve the canonical premise cast IDs.')
        C.exact_text(row['description'], 'Identity description')
        C.exact_text(row['continuity_lock'], 'Identity continuity lock')
        for pin in C.pins(row['source_pins'], 1, 32):
            verify_source(pin)
    C.unique([row['id'] for row in definitions], 'identity definition IDs')
    entries = C.items(payload['entries'], 'Clean references', 1, C.MAX_FILES)
    if len(entries) != len(files):
        raise Problem('Upload one ordered original file per clean reference entry.')
    for i, entry in enumerate(entries):
        C.closed(entry, 'output_id', 'file_ordinal', 'identity_ids', 'shot_ids', 'allowed_flow_role', 'provenance', 'rights', 'reuse_pin')
        C.sid(entry['output_id'])
        C.integer(entry['file_ordinal'], 'Ordered clean image ordinal', i, i)
        C.ids(entry['identity_ids'], 'Reference identities', 1, 30)
        C.ids(entry['shot_ids'], 'Reference shots', 1, 100)
        C.enum(entry['allowed_flow_role'], C.FLOW_ROLES, 'Flow reference role')
        C.origin(entry['provenance'])
        C.rights(entry['rights'])
        if entry['reuse_pin'] is not None:
            C.pin(entry['reuse_pin'])
        if not set(entry['shot_ids']) <= shots:
            raise Problem('Clean references must name local natural shots.')
    C.unique([row['output_id'] for row in entries], 'clean output IDs')
    C.unique([(tuple(sorted(row['identity_ids'])), tuple(sorted(row['shot_ids'])), row['allowed_flow_role'])
              for row in entries], 'clean identity/shot/role slots')
    if {key for row in entries for key in row['identity_ids']} != {row['id'] for row in definitions}:
        raise Problem('Define every clean identity once and associate it with a reference.')
    C.request_bindings(payload['request_bindings'], [row['output_id'] for row in entries if row['reuse_pin'] is None])
    bindings = {row['output_id']: row for row in payload['request_bindings']}
    rendered, out = [], []
    for i, (entry, raw) in enumerate(zip(entries, files), 1):
        image = C.inspect_image(raw)
        canonical = {**entry, 'file_index': i, **image}
        if entry['reuse_pin'] is None:
            verify_output(bindings[entry['output_id']], entry, 'clean_reference', image, i)
        else:
            verify_reuse(entry, definitions, image)
        out.append(canonical)
        rendered.append((f'clean-{i}{C.FORMATS[image["format"]]}', raw))
    C.unique([entry['pixel_sha256'] for entry in out], 'decoded clean reference pixels')
    return {**payload, 'entries': out, 'rights_verification': 'Source declarations with evidence references'}, rendered


def storyboard_manifest(payload, projection, files, verify_refs, verify_output, verify_pinned_art):
    C.closed(payload, 'exact_motion_prompt', 'opening_visual_promise', 'skill_source_pins', 'panels', 'identity_usage',
             'ordered_flow_references', 'request_bindings')
    C.exact_text(payload['exact_motion_prompt'], 'Exact reviewed film motion prompt', 20000)
    C.exact_text(payload['opening_visual_promise'], 'Opening visual promise', 4000)
    C.pins(payload['skill_source_pins'], 3, 3)
    if payload['skill_source_pins'] != projection['skill_source_pins']:
        raise Problem('Pin the existing approved hook, title and thumbnail pairing receipts in order.', 409)
    shots = projection['shots']
    panels = C.items(payload['panels'], 'Complete storyboard panels', len(shots), len(shots))
    usage = C.closed(payload['identity_usage'], *IDENTITY, 'absent')
    absent = C.closed(usage['absent'], *IDENTITY)
    references = C.closed(payload['ordered_flow_references'], 'ingredients', 'frames')
    C.items(references['ingredients'], 'Ordered Flow ingredient references', 0, 100)
    C.items(references['frames'], 'Ordered Flow frame references', 0, 2)
    if not 1 <= sum(map(len, references.values())) <= 100:
        raise Problem('Provide an eligible ordered clean reference list for a Flow input mode.')
    for mode, entries in references.items():
        for row in entries:
            C.pin(row, flow=True)
        C.unique([(row['version_id'], row['file_index']) for row in entries], 'Flow reference files')
        roles = [row['role'] for row in entries]
        if mode == 'ingredients' and any(role != 'ingredient' for role in roles) or mode == 'frames' and roles not in ([], ['first_frame'], ['first_frame', 'last_frame']):
            raise Problem('Flow frame references must start with first_frame and use the exact eligible role and order.')
    identities, shots_for_identity = verify_refs(references)

    for cls, field in IDENTITY.items():
        C.ids(usage[cls], f'{cls} use', maximum=30)
        reasons = C.exact_text(absent[cls], f'Absent {cls} reason', 1000, required=not usage[cls])
        if usage[cls] and reasons:
            raise Problem('Only a category with no on-screen identities has an absence reason.')
        if any(identities.get(key) != cls for key in usage[cls]):
            raise Problem('Every on-screen identity needs a current approved clean definition.')
    ordered = []
    counts = {cls: [] for cls in IDENTITY}
    for panel, shot in zip(panels, shots):
        C.closed(panel, 'shot_id', 'global_frames', 'local_frames', 'artwork', 'comic_page_ids', *IDENTITY.values(),
                 'action_ids', 'dialogue_ids', 'cue_ids', 'blocking', 'eye_line', 'screen_direction', 'composition')
        for name in ('local_frames', 'global_frames'):
            C.items(panel[name], name, 2, 2)
            for frame in panel[name]:
                C.integer(frame, name)
        for name in ('shot_id', 'global_frames', 'local_frames', 'comic_page_ids', 'action_ids', 'dialogue_ids', 'cue_ids'):
            if panel[name] != shot[name]:
                raise Problem('Panels must cover each canonical shot intersection and its comic, dialogue and action links in order.')
        for name in ('blocking', 'eye_line', 'screen_direction', 'composition'):
            C.exact_text(panel[name], f'Panel {name}', 3000)
        for cls, field in IDENTITY.items():
            C.ids(panel[field], f'Panel {cls} identities', maximum=30)
            for key in panel[field]:
                if key not in usage[cls] or shot['shot_id'] not in shots_for_identity.get(key, ()):
                    raise Problem('On-screen panel identities require eligible scene and shot usage on approved clean references.')
                if key not in counts[cls]:
                    counts[cls].append(key)
        art = C.closed(panel['artwork'], 'output_id', 'file_ordinal', 'input_pin')
        C.sid(art['output_id'])
        if art['input_pin'] is None:
            C.integer(art['file_ordinal'], 'Ordered artwork ordinal', len(ordered), len(ordered))
            ordered.append(art['output_id'])
        else:
            C.pin(art['input_pin'])
            if art['file_ordinal'] is not None:
                raise Problem('Choose uploaded or pinned original artwork for each panel.')
    C.unique([panel['artwork']['output_id'] for panel in panels], 'panel output IDs')
    if any(usage[cls] != counts[cls] for cls in counts):
        raise Problem('Scene identity use must match the panel identities in first-use order.')
    if len(ordered) != len(files):
        raise Problem('Upload exactly the new source artwork in panel order.')
    C.request_bindings(payload['request_bindings'], ordered)
    bindings = {row['output_id']: row for row in payload['request_bindings']}
    pixel_hashes, result, rendered = [], [], []
    derived_total = 0
    for panel, shot in zip(panels, shots):
        art = panel['artwork']
        panel_identities = [key for field in IDENTITY.values() for key in panel[field]]
        entry = {'output_id': art['output_id'], 'identity_ids': panel_identities, 'shot_ids': [panel['shot_id']]}
        raw = files[art['file_ordinal']] if art['input_pin'] is None else verify_pinned_art(art['input_pin'], entry)
        source_index = len(rendered) + 1
        image = C.inspect_image(raw)
        if art['input_pin'] is None:
            verify_output(bindings[art['output_id']], entry, 'panel_art', image, source_index)
        label, rectangle = C.label_image(raw, shot, panel_identities)
        derived_total += len(label)
        if derived_total > C.MAX_SUBMISSION:
            raise Problem('Labeled review artwork exceeds the aggregate output bound.')
        label_digest = C.inspect_image(label)
        pixel_hashes += [image['pixel_sha256'], label_digest['pixel_sha256']]
        rendered.extend([(f'panel-art-{source_index}{C.FORMATS[image["format"]]}', raw), (f'labeled-panel-{source_index}.png', label)])
        result.append({**panel, 'beat_ids': shot['beat_ids'], 'artwork': {**art, 'file_index': source_index, **image},
                       'labeled_file_index': source_index + 1, 'panel_rectangle': rectangle, 'label': label_digest})
    C.unique(pixel_hashes, 'decoded storyboard image pixels')
    return {**payload, 'panels': result, 'opening_evidence': projection['opening']}, rendered
