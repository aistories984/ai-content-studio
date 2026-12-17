"""Bounded pure contracts for managed comic/screenplay production.

Frame intervals are half open; technical image checks never establish art quality.
"""
from __future__ import annotations
import hashlib
import io
import re
import warnings
from PIL import Image, ImageStat, UnidentifiedImageError
from .audio_contracts import MAX_SOURCE_BYTES, MANAGED_CONTROL_BYTES, validate_source
from .store import Problem, encode, text

MAX_JSON = 1024 * 1024

def bounded(value):
    try:
        raw = encode(value).encode()
        if len(raw) > MAX_JSON: raise ValueError()
    except (ValueError, TypeError, RecursionError, OverflowError) as error:
        raise Problem('Story source must be finite JSON under 1 MB.') from error
    return value

def fields(value, allowed, required=()):
    if not isinstance(value,dict) or set(value)-set(allowed) or set(required)-set(value):
        raise Problem('Story object has missing or unknown fields: '+', '.join(sorted(set(required)-set(value) if isinstance(value,dict) else required)))
    return value

def sid(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,63}',value):
        raise Problem('Story IDs must be safe permanent identifiers.')
    return value

def integer(value,name,low=0,high=432000):
    if type(value) is not int or not low<=value<=high:
        raise Problem(f'{name} must be an integer between {low} and {high}.')
    return value

def digest(value):
    if not isinstance(value,str) or not re.fullmatch('[0-9a-f]{64}',value): raise Problem('Expected SHA-256 hash.')
    return value

def sha(value): return hashlib.sha256(encode(value).encode()).hexdigest()

def items(value,name,low=1,high=1000):
    if not isinstance(value,list) or not low<=len(value)<=high: raise Problem(f'{name} needs {low}–{high} entries.')
    return value

def unique(values,name):
    if len(values)!=len(set(values)): raise Problem(f'Duplicate {name}.')

def pin(value):
    fields(value,{'version_id','sha256'},{'version_id','sha256'}); sid(value['version_id']); digest(value['sha256']); return value

def cast(value):
    items(value,'cast',1,30)
    for c in value:
        fields(c,{'id','name','color','design'},{'id','name','color','design'}); sid(c['id'])
        for k in ('name','design'): text(c[k],k,4000,True)
        if not isinstance(c['color'],str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',c['color']): raise Problem('Permanent cast colors must use #RRGGBB.')
    unique([c['id'] for c in value],'cast IDs')

def premise_source(source,context_hash,formula_ids):
    keys={'schema_version','context_sha256','audience','logline','cast','conflict','beginning','change','ending','emotional_intent','target_seconds','hooks','selected_hook_id','titles','selected_title_id','thumbnail','research_pin'}
    fields(source,keys,keys); bounded(source)
    if type(source['schema_version']) is not int or source['schema_version']!=1 or source['context_sha256']!=context_hash: raise Problem('Wrong story schema/context hash.',409)
    for k in ('audience','logline','conflict','beginning','change','ending','emotional_intent'): text(source[k],k,10000,True)
    integer(source['target_seconds'],'target_seconds',2,14400); cast(source['cast'])
    for name,count in [('hooks',5),('titles',10)]:
        items(source[name],name,count,count)
        for candidate in source[name]:
            required={'id','text','formula_id'} if name=='hooks' else {'id','text'}
            fields(candidate,required,required); sid(candidate['id']); text(candidate['text'],name,300 if name=='titles' else 1000,True)
            if '\n' in candidate['text'] or '\r' in candidate['text'] or candidate['text']!=candidate['text'].strip(): raise Problem('Candidates must be exact single-line text.')
            if name=='hooks': sid(candidate['formula_id'])
            if name=='hooks' and candidate['formula_id'] not in formula_ids: raise Problem('Unknown hook formula ID.')
        unique([c['id'] for c in source[name]],name+' IDs'); unique([c['text'].casefold() for c in source[name]],name+' text')
        if source['selected_hook_id' if name=='hooks' else 'selected_title_id'] not in [c['id'] for c in source[name]]: raise Problem('Choose a submitted candidate ID.')
    fields(source['thumbnail'],{'expression','framing','text','background'},{'expression','framing','text','background'})
    for k,v in source['thumbnail'].items(): text(v,'thumbnail '+k,4000,True)
    if len(source['thumbnail']['text'].split())>3: raise Problem('Thumbnail text needs at most three words.')

def image_info(raw):
    if not isinstance(raw,bytes) or len(raw)>25*1024*1024: raise Problem('Review images must be at most 25 MB.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as im:
                if im.format not in ('PNG','JPEG','WEBP') or getattr(im,'n_frames',1)!=1: raise ValueError('Use single-frame PNG/JPEG/WebP images.')
                w,h=im.size
                if min(w,h)<256 or max(w,h)>8192 or w*h>24000000: raise ValueError('Review image dimensions must be 256–8192 with at most 24 million pixels.')
                fmt=im.format; im.load()
                rgba=im.convert('RGBA')
                if rgba.getchannel('A').getextrema()!=(255,255): raise ValueError('Review pages must be opaque.')
                rgb=rgba.convert('RGB')
                if max(ImageStat.Stat(rgb).stddev)<2: raise ValueError('Flat placeholder image rejected.')
                return {'sha256':hashlib.sha256(raw).hexdigest(),'pixel_sha256':hashlib.sha256(f'{w}x{h}:'.encode()+rgb.tobytes()).hexdigest(),'width':w,'height':h,'format':fmt}
    except (ValueError,OSError,UnidentifiedImageError,Image.DecompressionBombError,Image.DecompressionBombWarning) as error:
        raise Problem('Unreadable review image: '+str(error)) from error

def interval(value,total):
    a=integer(value.get('start_frame'),'start_frame',0,total); b=integer(value.get('end_frame'),'end_frame',1,total)
    if a>=b: raise Problem('Frame interval must have positive length.')
    return a,b

def screenplay_source(s,premise,pages,intake_seconds):
    required={'schema_version','context_sha256','premise','sample','comic','cast_ids','beats','narrative_scenes','shots','packages','lines','actions','selected_hook_id','hook_explanation','payoff','closing_ask','adaptation_notes','planned_seconds','fps','expected_scenes','generation_direction'}
    fields(s,required,required); bounded(s)
    if type(s['schema_version']) is not int or s['schema_version']!=1 or type(s['fps']) is not int or s['fps']!=30: raise Problem('Screenplay schema 1 and exactly 30 fps required.')
    total=integer(s['planned_seconds'],'planned_seconds',2,14400)*30
    if s['cast_ids']!=[c['id'] for c in premise['cast']]: raise Problem('Preserve permanent cast IDs and order.')
    if s['selected_hook_id']!=premise['selected_hook_id']: raise Problem('Change hook candidates through a revised premise with actual scores.')
    for k in ('hook_explanation','payoff','closing_ask','adaptation_notes','generation_direction'): text(s[k],k,10000,k!='generation_direction')
    page_ids=set(pages); used=set()
    items(s['beats'],'beats',1,1000)
    for b in s['beats']:
        fields(b,{'id','page_ids','on_screen','spoken','purpose'},{'id','page_ids','on_screen','spoken','purpose'}); sid(b['id'])
        items(b['page_ids'],'beat pages',1,10)
        for page_id in b['page_ids']: sid(page_id)
        if not set(b['page_ids'])<=page_ids: raise Problem('Unknown comic page in beat.')
        for page_id in b['page_ids']: sid(page_id)
        used.update(b['page_ids'])
        for k in ('on_screen','spoken','purpose'): text(b[k],k,10000,k!='spoken')
    unique([b['id'] for b in s['beats']],'beat IDs')
    if used!=page_ids: raise Problem('Every comic page must contribute to a screenplay beat.')
    items(s['narrative_scenes'],'narrative scenes',1,1000)
    for n in s['narrative_scenes']:
        fields(n,{'id','entry_state','exit_state','purpose','emotion','continuity'},{'id','entry_state','exit_state','purpose','emotion','continuity'}); sid(n['id'])
        for k in ('entry_state','exit_state','purpose','emotion','continuity'): text(n[k],k,4000,True)
    narrative=[n['id'] for n in s['narrative_scenes']]; unique(narrative,'narrative IDs')
    for group in ('shots','packages'):
        items(s[group],group,1,7200); cursor=0
        for v in s[group]:
            base={'id','start_frame','end_frame'}
            extra={'page_ids','narrative_scene_id','camera'} if group=='shots' else {'title','purpose','emotion','start_state','end_state','locked','flexible','voice_notes'}
            fields(v,base|extra,base|extra); sid(v['id']); a,b=interval(v,total)
            if a!=cursor: raise Problem(f'{group} must cover the timeline without gaps or overlaps.')
            cursor=b
            if group=='packages':
                if not 60<=b-a<=450 or (b-a)%30: raise Problem('Packages require 2–15 whole seconds at 30 fps.')
                for k in extra: text(v[k],k,4000,k not in ('locked','flexible','voice_notes'))
            else:
                items(v['page_ids'],'shot pages',1,10)
                for page_id in v['page_ids']: sid(page_id)
                sid(v['narrative_scene_id'])
                if not set(v['page_ids'])<=page_ids or v['narrative_scene_id'] not in narrative: raise Problem('Unknown shot page/narrative scene.')
                text(v['camera'],'camera',4000,True)
        unique([v['id'] for v in s[group]],group+' IDs')
        if cursor!=total: raise Problem(f'{group} must match planned total runtime.')
    packages={p['id']:p for p in s['packages']}
    items(s['lines'],'dialogue',0,1000)
    for line in s['lines']:
        fields(line,{'id','character','package_id','start_frame','end_frame','text'},{'id','character','package_id','start_frame','end_frame','text'}); sid(line['id']); a,b=interval(line,total)
        text(line['text'],'dialogue',4000,True)
        sid(line['package_id']); sid(line['character'])
        p=packages.get(line['package_id'])
        if line['character'] not in s['cast_ids'] or not p: raise Problem('Unknown dialogue cast/package ID.')
        if not p['start_frame']<=a<b<=p['end_frame']: raise Problem('Dialogue crosses package boundary; split/rephrase/replan before registering.')
    unique([l['id'] for l in s['lines']],'line IDs')
    normalize=lambda value:' '.join(value.split())
    if [l['start_frame'] for l in s['lines']]!=sorted(l['start_frame'] for l in s['lines']): raise Problem('Canonical dialogue must be in chronological order.')
    if normalize(' '.join(b['spoken'] for b in s['beats']))!=normalize(' '.join(l['text'] for l in s['lines'])): raise Problem('Readable beat spoken text must match chronological canonical dialogue exactly.')
    selected=next(h['text'] for h in premise['hooks'] if h['id']==s['selected_hook_id'])
    if s['lines'] and not normalize(s['lines'][0]['text']).startswith(normalize(selected)): raise Problem('Opening spoken dialogue must consume the exact selected scored hook.')
    if not s['lines'] and normalize(selected) not in normalize(s['beats'][0]['on_screen']): raise Problem('A silent film must display the selected hook in its opening on-screen beat.')
    items(s['actions'],'actions',0,1000)
    for action in s['actions']:
        fields(action,{'id','start_frame','end_frame','label'},{'id','start_frame','end_frame','label'}); sid(action['id']); interval(action,total); text(action['label'],'action',4000,True)
    unique([a['id'] for a in s['actions']],'action IDs')
    items(s['expected_scenes'],'expected scenes',0,7200)
    for package in s['packages']:
        audio_draft(s,premise['cast'],package)
    words=sum(len(re.findall(r"\b[\w']+\b",l['text'])) for l in s['lines'])
    return {'spoken_word_count':words,'estimated_spoken_seconds':words/150*60,'planned_seconds':s['planned_seconds'],'intake_seconds':intake_seconds,'runtime_delta_seconds':s['planned_seconds']-intake_seconds}

def audio_draft(source,cast,package,revision='V'*64):
    """Exact package projection, checked before save, approval and retrieval.

    Budget the longest safe revision ID even before the version exists. Reserve
    aggregate serialized growth for later explicit casting/pacing/PCM paths.
    Neither reservation changes canonical content or selects a scratch voice.
    """
    sid(revision)
    start,end=package['start_frame'],package['end_frame']; duration=(end-start)//30
    draft={'schema_version':1,'sequence_id':package['id'],'title':package['title'],'revision':revision,'target_duration':duration,'fps':30,'characters':{c['id']:{'name':c['name'],'color':c['color'],'voice':'','rate':0} for c in cast},'shots':[],'jobs':[{'id':package['id'],'start':0,'end':duration}],'lines':[],'actions':[],'generation_prompt':source['generation_direction']}
    for shot in source['shots']:
        a,b=max(start,shot['start_frame']),min(end,shot['end_frame'])
        if a<b: draft['shots'].append({'id':shot['id'],'start':(a-start)/30,'end':(b-start)/30,'camera':shot['camera']})
    for line in source['lines']:
        if line['package_id']==package['id']: draft['lines'].append({'id':line['id'],'character':line['character'],'start':(line['start_frame']-start)/30,'slot_end':(line['end_frame']-start)/30,'text':line['text']})
    for action in source['actions']:
        a,b=max(start,action['start_frame']),min(end,action['end_frame'])
        if a<b: draft['actions'].append({'start':(a-start)/30,'end':(b-start)/30,'label':action['label']})
    try:
        raw=validate_source(draft,draft=True)
        size=len(raw.encode('utf-8')) + 64-len(revision)
        if size + MANAGED_CONTROL_BYTES > MAX_SOURCE_BYTES:
            raise Problem(f'Canonical audio needs {size} UTF-8 bytes including revision headroom; at most {MAX_SOURCE_BYTES-MANAGED_CONTROL_BYTES} are available after reserving {MANAGED_CONTROL_BYTES} bytes for explicit voice/pacing/recording controls.')
    except Problem as error:
        raise Problem(f"Package {package['id']} audio draft: {error} Revise the screenplay package before registration/approval.") from error
    return draft

def render_premise(s):
    out=[s['logline'],f"Audience: {s['audience']}",f"Conflict: {s['conflict']}",f"Beginning: {s['beginning']}",f"Change: {s['change']}",f"Ending: {s['ending']}",f"Emotional intent: {s['emotional_intent']}",f"Target: {s['target_seconds']} seconds",'Cast:']
    out.extend(f"{c['id']} / {c['name']} / {c['color']}: {c['design']}" for c in s['cast'])
    out+=['Five hooks:']+[f"{h['id']} ({h['formula_id']}): {h['text']}" for h in s['hooks']]
    out+=['Ten titles:']+[f"{t['id']}: {t['text']}" for t in s['titles']]
    out+=[f"Selected hook: {s['selected_hook_id']}; selected title: {s['selected_title_id']}",encode(s['thumbnail']), 'Heuristic scores do not predict views.',encode(s.get('panels',{})),'Ship it, or change it?']
    return '\n\n'.join(out)

def render_screenplay(s):
    out=[f"SCREENPLAY — {s['planned_seconds']} seconds / 30 fps",f"Hook {s['selected_hook_id']}: {s['hook_explanation']}"]
    for b in s['beats']: out.append(f"{b['id']} / {', '.join(b['page_ids'])}\n[ON SCREEN: {b['on_screen']}]\n{b['spoken']}\nPurpose: {b['purpose']}")
    out+=['CANONICAL SPOKEN LINES']+[f"{l['id']} / {l['character']} / [{l['start_frame']},{l['end_frame']}) / {l['package_id']}: {l['text']}" for l in s['lines']]
    out+=['NARRATIVE SCENES',encode(s['narrative_scenes']),'NATURAL SHOTS',encode(s['shots']),'PACKAGES',encode(s['packages']),'ACTIONS',encode(s['actions']),f"Payoff: {s['payoff']}",f"Closing ask: {s['closing_ask']}",f"Adaptation: {s['adaptation_notes']}",f"Direction: {s['generation_direction']}",encode(s['timing']),'Planned duration is not measured audio. Ship it, or change it?']
    return '\n\n'.join(out)
