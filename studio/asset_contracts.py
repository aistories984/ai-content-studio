"""Portable production asset contracts and deterministic media measurements."""
from array import array
from copy import deepcopy
import hashlib
import io
import json
import re
import struct
import sys
import textwrap
import wave

from PIL import Image, ImageDraw, ImageFont

from .store import Problem, encode, text
from .story_contracts import digest, image_info, integer, items, sid, unique

MAX_JSON = 1024 * 1024
MAX_FILES = 32
MAX_IMAGE = 25 * 1024 * 1024
MAX_SUBMISSION = 200 * 1024 * 1024
MAX_FRAMES = 450
RATE = 48000
SAMPLES_PER_FRAME = RATE // 30
MAX_AUDIO_SAMPLES = RATE * 30
ROLES = {'image_request': 'prompt', 'clean_references': 'reference', 'storyboard': 'storyboard', 'final_audio': 'audio'}
FLOW_ROLES = ('ingredient', 'first_frame', 'last_frame')
FORMATS = {'PNG': '.png', 'JPEG': '.jpg', 'WEBP': '.webp'}
CONTEXT_KEYS = (
    'screenplay_version_id', 'screenplay_sha256', 'package_id', 'scene_revision',
    'direction_hash', 'scratch_audio_version_id', 'scratch_mix_sha256', 'scratch_cues_sha256',
)

PRIVATE_TEXT = re.compile(
    r'(?i)(?:\b(?:file://|https?://[^\s/@]+:[^\s/@]+@|bearer\s+[\w.-]+|'
    r'(?:api[_ -]?key|access[_ -]?token|password|secret|session[_ -]?(?:token|id)|authorization|signature|token|cookie)\s*[:=]\s*\S+|sk-[\w-]{12,})'
    r'|(?:^|[\s"\'(=:\x60])(?:[a-z]:[\\/]|\\\\|(?:~?|\.{1,2})/[^\s/<>]+))'
)


def closed(value, *keys):
    if not isinstance(value, dict) or value.keys() != set(keys):
        raise Problem('Production asset object must contain these exact fields: ' + ', '.join(sorted(keys)) + '.')
    return value


def portable(value, forbidden=()):
    """Reject local locators and private credential text before storing evidence."""
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, dict):
            pending.extend(item.keys())
            pending.extend(item.values())
        elif isinstance(item, (list, tuple)):
            pending.extend(item)
        elif isinstance(item, str):
            if PRIVATE_TEXT.search(item) or any(secret and secret in item for secret in forbidden):
                raise Problem('Use portable source evidence without private paths, tokens or credentials.')
            if any(ord(char) < 32 and char not in '\n\t\r' for char in item):
                raise Problem('Production asset text contains invalid control characters.')
    return value


def finite(value, limit=MAX_JSON):
    try:
        raw = encode(value).encode('utf-8')
        if len(raw) <= limit:
            return raw
    except (ValueError, TypeError, RecursionError, OverflowError):
        pass
    raise Problem('Provide bounded finite production asset JSON.')


def parse_json(raw):
    def object_pairs(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError('Duplicate JSON fields')
        return result

    try:
        value = json.loads(raw, object_pairs_hook=object_pairs)
        finite(value)
        return value
    except (ValueError, UnicodeError, RecursionError):
        raise Problem('Provide valid finite production asset JSON with unique field names.') from None


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def exact_text(value, name, limit=4000, required=True):
    normalized = text(value, name, limit, required)
    if value != normalized:
        raise Problem(f'{name} has leading or trailing whitespace.')
    return normalized


def enum(value, choices, name):
    if not isinstance(value, str) or value not in choices:
        raise Problem(f'Select a supported {name}.')
    return value


def ids(value, name, minimum=0, maximum=100):
    items(value, name, minimum, maximum)
    for key in value:
        sid(key)
    unique(value, name)
    return value


def pin(value, *, flow=False):
    keys = ('version_id', 'file_index', 'sha256')
    closed(value, *keys, *('role',) if flow else ())
    sid(value['version_id'])
    integer(value['file_index'], 'File index', 0, 10000)
    digest(value['sha256'])
    if flow:
        enum(value['role'], FLOW_ROLES, 'Flow reference role')
    return value


def pins(value, minimum=0, maximum=100):
    items(value, 'File pins', minimum, maximum)
    for row in value:
        pin(row)
    unique([(row['version_id'], row['file_index']) for row in value], 'file pins')
    return value


def rights(value, *, voice=False):
    closed(value, 'basis', 'evidence', 'allowed_use', 'credit', 'consent')
    for key in ('basis', 'evidence', 'allowed_use', 'credit', 'consent'):
        exact_text(value[key], f'Rights {key}', required=key not in ('credit', 'consent') or key == 'consent' and voice)
    return value


def origin(value):
    closed(value, 'service', 'asset_id', 'contributor', 'evidence')
    for key in ('service', 'contributor', 'evidence'):
        exact_text(value[key], f'Origin {key}', 1000)
    if value['asset_id'] is not None:
        exact_text(value['asset_id'], 'Nonsecret origin asset ID', 160)
    return value


def source(value, roles, token):
    finite(value)
    portable(value, (token,))
    closed(value, 'schema_version', 'role', 'expected_target', 'context', 'payload')
    integer(value['schema_version'], 'Production asset schema', 1, 1)
    enum(value['role'], roles, 'production asset role')
    if value['expected_target'] is not None:
        closed(value['expected_target'], 'artifact_id', 'expected_version')
        for field in value['expected_target'].values():
            sid(field)
    ctx = closed(value['context'], *CONTEXT_KEYS)
    for name in ('screenplay_version_id', 'scratch_audio_version_id', 'package_id'):
        sid(ctx[name])
    for name in ('screenplay_sha256', 'direction_hash', 'scratch_mix_sha256', 'scratch_cues_sha256'):
        digest(ctx[name])
    integer(ctx['scene_revision'], 'Scene revision', 1, 2147483647)
    return deepcopy(value)


def image_request(payload):
    closed(payload, 'slot_id', 'tool', 'entries', 'style_lock', 'cast_locks', 'rights', 'allowance')
    sid(payload['slot_id'])
    enum(payload['tool'], ('active-session:imagegen', 'supplied-file-import'), 'image tool')
    exact_text(payload['style_lock'], 'Image style lock')
    rows = items(payload['cast_locks'], 'Cast locks', 0, 30)
    for row in rows:
        closed(row, 'id', 'lock')
        sid(row['id'])
        exact_text(row['lock'], 'Cast continuity lock')
    unique([row['id'] for row in rows], 'cast locks')
    rights(payload['rights'])
    allowance = closed(payload['allowance'], 'call_count', 'cost_disclosure', 'external_reference_use')
    calls = int(payload['tool'] == 'active-session:imagegen')
    integer(allowance['call_count'], 'Image invocation count', calls, calls)
    exact_text(allowance['cost_disclosure'], 'Cost and terms')
    exact_text(allowance['external_reference_use'], 'External reference use permission')
    for entry in items(payload['entries'], 'Requested images', 1, MAX_FILES):
        closed(entry, 'output_id', 'asset_role', 'identity_ids', 'shot_ids', 'prompt', 'source_pins', 'format')
        sid(entry['output_id'])
        enum(entry['asset_role'], ('panel_art', 'clean_reference'), 'image output role')
        ids(entry['identity_ids'], 'image identities', maximum=30)
        ids(entry['shot_ids'], 'image shots', 1, 100)
        exact_text(entry['prompt'], 'Exact image prompt', 16000)
        pins(entry['source_pins'], maximum=32)
        enum(entry['format'], FORMATS, 'expected still format')
    unique([entry['output_id'] for entry in payload['entries']], 'output IDs')


def attempt_result(value, token):
    finite(value)
    portable(value, (token,))
    closed(value, 'status', 'evidence', 'correlation', 'returned_files')
    enum(value['status'], ('returned', 'failed', 'unknown'), 'image attempt result')
    exact_text(value['evidence'], 'Attempt evidence')
    if value['correlation'] is not None:
        exact_text(value['correlation'], 'Nonsecret tool correlation', 160)
    for row in items(value['returned_files'], 'Returned files', 0, MAX_FILES):
        closed(row, 'output_id', 'sha256', 'name')
        sid(row['output_id'])
        digest(row['sha256'])
        if not isinstance(row['name'], str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _().-]{0,119}', row['name']) or '..' in row['name']:
            raise Problem('Supply portable returned file names.')
    unique([row['output_id'] for row in value['returned_files']], 'returned output IDs')
    if bool(value['returned_files']) != (value['status'] == 'returned'):
        raise Problem('Only a returned outcome has declared output files.')
    return deepcopy(value)


def request_bindings(value, output_ids):
    for row in items(value, 'Request bindings', 0, MAX_FILES):
        closed(row, 'output_id', 'request_version_id', 'attempt_id')
        sid(row['output_id'])
        sid(row['request_version_id'])
        if row['attempt_id'] is not None:
            sid(row['attempt_id'])
    if [row['output_id'] for row in value] != output_ids:
        raise Problem('Provide one ordered authorization binding per new output.')


def inspect_image(raw):
    try:
        return image_info(raw)
    except Problem as error:
        raise Problem('Use a complete non-flat, opaque PNG, JPEG or WebP still within the review limits.') from error


def label_image(raw, shot, identities):
    with Image.open(io.BytesIO(raw)) as im:
        art = im.convert('RGB')
    # Preserve the original byte-for-byte. The offline review view uses a
    # bounded resolution with a comfortably sized, high contrast caption.
    art.thumbnail((1600, 1200), Image.Resampling.LANCZOS)
    width, height = art.size
    size = max(16, min(26, width // 22))
    font = ImageFont.load_default(size=size)
    first, end = shot['local_frames']
    global_first, global_end = shot['global_frames']
    labels = [f"{shot['shot_id']} | local [{first}, {end})",
              f'Global frames [{global_first}, {global_end})',
              'Identities: ' + (', '.join(identities) if identities else 'none on screen')]
    rows = [line for label in labels for line in textwrap.wrap(label, max(20, (width - 28) // (size - 5)))]
    strip = Image.new('RGB', (width, height + (size + 7) * len(rows) + 22), '#161e2f')
    strip.paste(art)
    draw = ImageDraw.Draw(strip)
    for i, line in enumerate(rows):
        draw.text((14, height + 9 + i * (size + 7)), line, font=font, fill='white')
    buffer = io.BytesIO()
    strip.save(buffer, format='PNG')
    return buffer.getvalue(), [0, 0, width, height]


def pcm(raw):
    """Read a bounded complete RIFF data chunk, including the declared byte length."""
    try:
        if len(raw) < 44 or raw[:4] != b'RIFF' or raw[8:12] != b'WAVE':
            raise ValueError
        if struct.unpack_from('<I', raw, 4)[0] != len(raw) - 8:
            raise ValueError
        offset, declared = 12, None
        while offset < len(raw):
            kind, size = struct.unpack_from('<4sI', raw, offset)
            offset += 8
            if offset + size + size % 2 > len(raw):
                raise ValueError
            if kind == b'data':
                if declared is not None:
                    raise ValueError
                declared = size
            offset += size + size % 2
        if not declared or declared % 2 or declared > MAX_AUDIO_SAMPLES * 2:
            raise ValueError
        with wave.open(io.BytesIO(raw), 'rb') as stream:
            if (stream.getnchannels(), stream.getsampwidth(), stream.getframerate(), stream.getcomptype()) != (1, 2, RATE, 'NONE'):
                raise ValueError
            data = stream.readframes(stream.getnframes())
            if len(data) != declared or stream.getnframes() * 2 != declared:
                raise ValueError
    except (OSError, ValueError, EOFError, wave.Error, struct.error):
        raise Problem('Use complete mono 48 kHz, 16-bit linear PCM WAV clips of up to 30 seconds.') from None
    samples = array('h')
    samples.frombytes(data)
    if sys.byteorder != 'little':
        samples.byteswap()
    return samples


def wav(samples):
    data = io.BytesIO()
    pcm_data = array('h', samples)
    if sys.byteorder != 'little':
        pcm_data.byteswap()
    with wave.open(data, 'wb') as stream:
        stream.setparams((1, 2, RATE, 0, 'NONE', 'not compressed'))
        stream.writeframes(pcm_data.tobytes())
    return data.getvalue()


def measurement(samples):
    return {'samples': len(samples), 'sample_rate': RATE, 'channels': 1, 'bit_depth': 16,
            'duration_seconds': len(samples) / RATE, 'peak_pcm': max(map(abs, samples), default=0),
            'silent': not any(samples)}


def frame_after(sample):
    return (sample + SAMPLES_PER_FRAME - 1) // SAMPLES_PER_FRAME


def track_mix(tracks, length):
    summed = [sum(frame) for frame in zip(*tracks)] if tracks else [0] * length
    peak = max((max(map(abs, track), default=0) for track in [summed, *tracks]), default=0)
    gain = min(1.0, 0.89 * 32767 / peak) if peak else 1.0
    return summed, gain
