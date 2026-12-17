"""Verify scratch timing and assemble sample-accurate final audio for review."""
from array import array
import csv
import io

from . import asset_contracts as C
from .production import load_finite_json
from .store import Problem

SCRATCH_LIMIT = 200 * 1024 * 1024


def projection(screenplay, premise, comic, package, cues):
    start, end = package['start_frame'], package['end_frame']
    shots = []
    for shot in screenplay['shots']:
        a, b = max(start, shot['start_frame']), min(end, shot['end_frame'])
        if a >= b:
            continue
        cue_ids = [cue['line_id'] for cue in cues if cue['start_sample'] < (b - start) * C.SAMPLES_PER_FRAME
                   and (a - start) * C.SAMPLES_PER_FRAME < cue['end_sample']]
        lines = [line['id'] for line in screenplay['lines'] if line['package_id'] == package['id']
                 and line['start_frame'] < b and a < line['end_frame']]
        actions = [action['id'] for action in screenplay['actions'] if action['start_frame'] < b and a < action['end_frame']]
        shots.append(dict(shot_id=shot['id'], global_frames=[a, b], local_frames=[a - start, b - start],
                          comic_page_ids=shot['page_ids'], action_ids=actions, dialogue_ids=lines, cue_ids=cue_ids,
                          camera=shot['camera'], beat_ids=[beat['id'] for beat in screenplay['beats']
                                                         if set(beat['page_ids']) & set(shot['page_ids'])]))
    lines = [{**line, 'local_frames': [line['start_frame'] - start, line['end_frame'] - start]}
             for line in screenplay['lines'] if line['package_id'] == package['id']]
    actions = [{**action, 'local_frames': [max(start, action['start_frame']) - start, min(end, action['end_frame']) - start]}
               for action in screenplay['actions'] if action['start_frame'] < end and start < action['end_frame']]
    return {'fps': 30, 'frame_count': end - start, 'global_frames': [start, end], 'shots': shots, 'lines': lines,
            'actions': actions, 'scratch_cues': cues, 'cast': premise['cast'], 'comic_pages': comic,
            'skill_source_pins': [{key: premise['evidence'][name][key] for key in ('version_id', 'file_index', 'sha256')}
                                  for name in ('hooks', 'titles', 'pairing')],
            'opening': {'hook': next(row for row in premise['hooks'] if row['id'] == premise['selected_hook_id']),
                        'opening_beat': screenplay['beats'][0], 'explanation': screenplay['hook_explanation'],
                        'payoff': screenplay['payoff'], 'is_opening_package': start == 0,
                        'title': next(row for row in premise['titles'] if row['id'] == premise['selected_title_id']),
                        'thumbnail': premise['thumbnail']},
            'direction': {'generation_direction': screenplay['generation_direction'],
                          **{key: package[key] for key in ('title', 'purpose', 'emotion', 'start_state', 'end_state', 'locked', 'flexible')}}}


def scratch_bundle(read, guard):
    """Trust the matching completed AudioService job only after verifying actual media and cues."""
    runtime = load_finite_json(read('source.json'))
    guard(runtime)
    report = load_finite_json(read('timing.json'))
    mix = C.pcm(read('mix.wav'))
    lead = runtime['target_duration'] * C.RATE
    if (any(report.get(key) != value for key, value in runtime.items() if key != 'lines')
            or report.get('sample_rate') != C.RATE or report.get('temporary_only') is not True
            or report.get('source_sha256') != C.sha(C.finite(runtime))
            or report.get('actual_duration') != lead / C.RATE or len(mix) != lead
            or report.get('timing_passed') is not True or report.get('issues') != []):
        raise Problem('Measured scratch timing report disagrees with its verified PCM.', 409)

    lines = runtime['lines']
    ordered = sorted(lines, key=lambda row: (row['start'], row['id']))
    measured = C.items(report.get('lines'), 'Measured scratch lines', len(lines), len(lines))
    csv_text = read('cue-sheet.csv').decode('utf-8-sig')
    reader = csv.DictReader(io.StringIO(csv_text, newline=''))
    if reader.fieldnames != ['id', 'character', 'start', 'end', 'duration', 'slot_end', 'text']:
        raise Problem('Measured scratch cues have an invalid field map.', 409)
    csv_rows = list(reader)
    if len(csv_rows) != len(lines):
        raise Problem('Measured scratch cues must cover canonical dialogue once.', 409)

    active = {}
    total = array('i', [0]) * lead
    result = []
    for line, item, row in zip(ordered, measured, csv_rows):
        wav_name = f"lines/{line['id']}.wav"
        samples = C.pcm(read(wav_name))
        start = round(line['start'] * C.RATE)
        end = start + len(samples)
        if (any(item.get(key) != value for key, value in line.items()) or item.get('file') != wav_name
                or item.get('duration') != len(samples) / C.RATE or item.get('end') != line['start'] + len(samples) / C.RATE
                or row['id'] != line['id'] or row['character'] != line['character'] or row['text'] != line['text']
                or any(float(row[key]) != item[key] for key in ('start', 'end', 'duration', 'slot_end'))
                or end > round(line['slot_end'] * C.RATE) or end > lead or not any(samples)):
            raise Problem('Measured scratch dialogue disagrees with its canonical slot or decoded recording.', 409)
        cast_id = line['character']
        if cast_id not in active:
            active[cast_id] = array('i', [0]) * lead
        track = active[cast_id]
        for index, sample in enumerate(samples, start):
            track[index] += sample
            total[index] += sample
        result.append({'line_id': line['id'], 'cast_id': line['character'], 'start_frame': start // C.SAMPLES_PER_FRAME,
                       'slot_end_frame': round(line['slot_end'] * 30), 'end_frame': C.frame_after(end),
                       'start_sample': start, 'end_sample': end, 'duration_seconds': len(samples) / C.RATE})
    peak = max((max(map(abs, track), default=0) for track in (total, *active.values())), default=0)
    gain = min(1.0, 0.89 * 32767 / peak) if peak else 1.0
    if report.get('mix_gain') != gain or mix != array('h', (round(sample * gain) for sample in total)):
        raise Problem('Measured scratch mix does not match its canonical clips.', 409)
    for cast_id in runtime['characters']:
        stem = C.pcm(read(f'stems/{cast_id}.wav'))
        track = active.get(cast_id)
        if len(stem) != lead or (any(stem) if track is None else stem != array('h', (round(sample * gain) for sample in track))):
            raise Problem('Measured scratch stems do not match the canonical dialogue.', 409)
    job = runtime['jobs'][0]
    job_name = f"jobs/{job['id']}.wav"
    exported = report.get('exported_jobs')
    if (not isinstance(exported, list) or len(exported) != 1 or exported[0].get('audio_file') != job_name
            or C.pcm(read(job_name)) != mix):
        raise Problem('The measured package cue batch disagrees with its registered mix.', 409)
    return result


def audio_decisions(payload, projection):
    C.closed(payload, 'service_selections', 'voices', 'music', 'sound', 'clips', 'cues')
    services = C.items(payload['service_selections'], 'Named audio sources', 0, C.MAX_FILES)
    for row in services:
        C.closed(row, 'id', 'name', 'kind')
        C.sid(row['id'])
        C.exact_text(row['name'], 'Exact named audio source', 160)
        C.enum(row['kind'], ('source_recording', 'external_service'), 'audio source kind')
    C.unique([row['id'] for row in services], 'service IDs')
    service_by_id = {row['id']: row for row in services}
    lines = {row['id']: row for row in projection['lines']}
    cast = {row['character'] for row in lines.values()}
    voices = C.items(payload['voices'], 'Voice decisions', len(cast), len(cast))
    for row in voices:
        C.closed(row, 'cast_id', 'service_id', 'voice_model', 'intent')
        C.sid(row['cast_id'])
        C.sid(row['service_id'])
        C.exact_text(row['voice_model'], 'Exact voice/model or recording identity', 160)
        C.enum(row['intent'], ('supplied',), 'speaking voice intent')
        if row['service_id'] not in service_by_id:
            raise Problem('Every speaking cast member needs a named selected audio source.')
    C.unique([row['cast_id'] for row in voices], 'voice cast IDs')
    voice_by_cast = {row['cast_id']: row for row in voices}
    if set(voice_by_cast) != cast:
        raise Problem('Supply one voice decision for every speaking canonical cast ID.')
    for role in ('music', 'sound'):
        row = C.closed(payload[role], 'intent', 'rationale')
        C.enum(row['intent'], ('supplied', 'omitted'), f'{role} intent')
        C.exact_text(row['rationale'], f'{role} decision rationale')

    clips = C.items(payload['clips'], 'Ordered clips', len(lines), C.MAX_FILES)
    cues = C.items(payload['cues'], 'Audio cues', len(clips), len(clips))
    seen_lines, seen_effects, used_services = set(), set(), set()
    for i, (clip, cue) in enumerate(zip(clips, cues)):
        C.closed(clip, 'clip_id', 'file_ordinal', 'role', 'rights', 'origin', 'line_id', 'cue_id', 'service_id')
        C.sid(clip['clip_id'])
        C.integer(clip['file_ordinal'], 'Ordered audio file ordinal', i, i)
        C.sid(clip['service_id'])
        role = C.enum(clip['role'], ('voice', 'music', 'sound'), 'clip role')
        C.rights(clip['rights'], voice=role == 'voice')
        C.origin(clip['origin'])
        service = service_by_id.get(clip['service_id'])
        if not service or service['name'] != clip['origin']['service']:
            raise Problem('Clip origin must name its selected source or actual external service.')
        used_services.add(clip['service_id'])
        C.closed(cue, 'clip_id', 'start_frame', 'track_id')
        C.sid(cue['clip_id'])
        C.sid(cue['track_id'])
        C.integer(cue['start_frame'], 'Cue start frame', 0, projection['frame_count'] - 1)
        if cue['clip_id'] != clip['clip_id']:
            raise Problem('Cues must match ordered clip IDs.')
        if role == 'voice':
            line_id = C.sid(clip['line_id'])
            line = lines.get(line_id)
            if (not line or line_id in seen_lines or clip['cue_id'] is not None or line['character'] != cue['track_id']
                    or line['local_frames'][0] != cue['start_frame'] or voice_by_cast[line['character']]['service_id'] != clip['service_id']):
                raise Problem('A dialogue clip must implement its original cast, line and approved start frame once.')
            seen_lines.add(line_id)
        else:
            cue_id = C.sid(clip['cue_id'])
            if clip['line_id'] is not None or cue_id in seen_effects or cue['track_id'] != role or payload[role]['intent'] != 'supplied':
                raise Problem('A music or sound clip must belong to its supplied track and a distinct cue.')
            seen_effects.add(cue_id)
    C.unique([clip['clip_id'] for clip in clips], 'audio clip IDs')
    if seen_lines != set(lines):
        raise Problem('Supply a verified clip for every canonical line.')
    for role in ('music', 'sound'):
        if (payload[role]['intent'] == 'supplied') != any(clip['role'] == role for clip in clips):
            raise Problem(f'The {role} decision does not match the supplied clips.')
    if used_services != set(service_by_id):
        raise Problem('Every selected audio source must be used by a supplied clip.')
    return lines


def assemble_final(payload, projection, files):
    lines = audio_decisions(payload, projection)
    clips = payload['clips']
    if len(clips) != len(files):
        raise Problem('Supply exactly the ordered source clips listed in the manifest.')
    decoded = [C.pcm(raw) for raw in files]
    timeline = projection['frame_count'] * C.SAMPLES_PER_FRAME
    latest = max((cue['start_frame'] * C.SAMPLES_PER_FRAME + len(samples)
                  for cue, samples in zip(payload['cues'], decoded)), default=0)
    length = max(timeline, latest)
    tracks = {role: array('i', [0]) * length for role in ('voice', 'music', 'sound')}
    issues, registered_clips, registered_cues, evidence = [], [], [], []
    for clip, cue, samples, raw in zip(clips, payload['cues'], decoded, files):
        index = len(evidence) + 2
        role = clip['role']
        start = cue['start_frame'] * C.SAMPLES_PER_FRAME
        end = start + len(samples)
        measured = C.measurement(samples)
        report_id = clip['line_id'] or clip['cue_id']
        slot_end = lines[report_id]['local_frames'][1] if role == 'voice' else projection['frame_count']
        if end > slot_end * C.SAMPLES_PER_FRAME:
            issues.append(f'{report_id} extends past approved frame {slot_end}; audition retains all samples.')
        if measured['silent']:
            issues.append(f'{report_id} is silent; select audible supplied material or an eligible omission.')
        for position, sample in enumerate(samples, start):
            tracks[role][position] += sample
        evidence.append((f'clip-{index}.wav', raw))
        registered_clips.append({**clip, 'file_index': index, 'sha256': C.sha(raw), 'measurement': measured})
        registered_cues.append({**cue, 'role': role, 'line_id': clip['line_id'], 'cue_id': clip['cue_id'],
                                'start_sample': start, 'end_sample': end, 'end_frame': C.frame_after(end),
                                'slot_end_frame': slot_end, 'duration_seconds': len(samples) / C.RATE,
                                'sha256': C.sha(raw), 'source_file_index': index})
    mix, gain = C.track_mix(list(tracks.values()), length)
    stems = []
    for role, track in tracks.items():
        pcm = array('h', (round(sample * gain) for sample in track))
        raw = C.wav(pcm)
        stems.append({'role': role, 'file_index': len(evidence) + 2, 'sha256': C.sha(raw), 'measurement': C.measurement(pcm)})
        evidence.append((f'{role}-stem.wav', raw))
    pcm = array('h', (round(sample * gain) for sample in mix))
    raw = C.wav(pcm)
    audition = {'file_index': 1, 'sha256': C.sha(raw), 'measurement': C.measurement(pcm),
                'stems': stems, 'mix_gain': gain, 'planned_samples': timeline}
    evidence.insert(0, ('audition.wav', raw))
    cue_source = {'fps': 30, 'sample_rate': C.RATE, 'cues': registered_cues, 'timing_issues': issues}
    cue_raw = C.finite(cue_source)
    audition.update(cue_file_index=len(evidence) + 1, cue_sha256=C.sha(cue_raw))
    evidence.append(('cues.json', cue_raw))
    return {**payload, 'clips': registered_clips, 'cues': registered_cues, 'audition': audition,
            'timing_issues': issues, 'timing_passed': not issues, 'voice_intent': 'supplied' if lines else 'canonical_silence',
            'rights_verification': 'Source declarations with evidence references'}, evidence
