"""Pure scratch-source checks shared by authoring and audio execution.

No voice discovery, file reads, jobs or story-service dependencies belong here.
"""
import json
from scripts import scratch_audio as scratch
from .store import Problem, encode, text

MAX_SOURCE_BYTES = 50000
MANAGED_CONTROL_BYTES = 4096


def validate_source(source, *, draft=False):
    """Return finite serialized JSON; drafts alone permit unselected voices."""
    try:
        raw = encode(source)
        if not isinstance(source, dict) or len(raw.encode('utf-8')) > MAX_SOURCE_BYTES:
            raise ValueError('Provide a scratch audio source under 50 KB.')
        # Validate the same frozen JSON snapshot returned to the consumer.
        source = json.loads(raw)
        scratch.validate(source, allow_blank_voices=draft)
        text(source.get('title'), 'Audio title', 160, True)
        return raw
    except (ValueError, KeyError, TypeError, OverflowError) as error:
        raise Problem(str(error)) from error
