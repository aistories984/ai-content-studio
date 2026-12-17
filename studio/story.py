"""Managed active-session story production. No model worker or approval operation.

SQLite enrollment/service receipts are authority; caller metadata never enrolls.
All approval activation runs on Store's existing immediate transaction.
"""
from __future__ import annotations
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import time
from . import story_contracts as C
from .store import Problem, direction_hash, encode, ident, now, ROOT, text

ROLES={'premise':('premise','premise'),'image_request':('prompt','comic'),'sample':('reference','comic'),'comic_pages':('comic','comic'),'screenplay':('script','script')}

def initialize_schema(db):
    db.executescript('''
    CREATE TABLE IF NOT EXISTS story_projects(project_id TEXT PRIMARY KEY REFERENCES projects(id),schema_version INTEGER NOT NULL,context TEXT NOT NULL,context_sha256 TEXT NOT NULL,created TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS story_receipts(version_id TEXT PRIMARY KEY REFERENCES versions(id),project_id TEXT NOT NULL REFERENCES story_projects(project_id),role TEXT NOT NULL,source_sha256 TEXT NOT NULL,context_sha256 TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS story_requests(version_id TEXT PRIMARY KEY REFERENCES versions(id),project_id TEXT NOT NULL REFERENCES story_projects(project_id),role TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS story_attempts(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES story_projects(project_id),request_version_id TEXT NOT NULL REFERENCES story_requests(version_id),data TEXT NOT NULL,created TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS story_plans(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES story_projects(project_id),version_id TEXT NOT NULL UNIQUE REFERENCES versions(id),data TEXT NOT NULL,created TEXT NOT NULL);
    ''')

def enrolled(db,project): return db.execute('SELECT * FROM story_projects WHERE project_id=?',(project,)).fetchone()

def scene_snapshot(project):
    return [{'id':s['id'],'ordinal':s['ordinal'],'revision':s['revision'],'data':json.loads(s['data'])} for s in project['scenes']]

def stage_action(project,stage):
    if stage not in ('premise','comic','script'): raise Problem('Managed revisions support premise/comic/script only.')
    order=['premise','comic','script']; upto=order.index(stage)
    for prior in order[:upto]:
        if not next(s for s in project['stage_status'] if s['id']==prior)['complete']: raise Problem(f'Approve current {prior} before claiming this story stage.',409)
    definition=next(s for s in project['workflow']['stages'] if s['id']==stage)
    inputs=[a['approved_version_id'] for a in project['artifacts'] if a['approved_version_id'] and a['stage'] in order[:upto] and not next(v for v in a['versions'] if v['id']==a['approved_version_id'])['stale']]
    return {'stage':stage,'name':definition['name'],'state':'ready','inputs':inputs,'scene_id':None,'needs_scene':False,'instruction':'Managed story revision; exact current approved sources and human review required.'}

class StoryService:
    def __init__(self,store): self.store=store
    def _enrollment(self,db,project):
        row=enrolled(db,project)
        if not row: raise Problem('Explicit managed story enrollment is required.',409)
        value=dict(row)
        if C.sha(json.loads(value['context']))!=value['context_sha256']: raise Problem('Managed context integrity changed.',409)
        return value
    def _lease(self,db,project,stage,task_id,token):
        if not isinstance(task_id,str) or not isinstance(token,str) or not task_id or not token: raise Problem('A live matching managed story stage lease is required.',409)
        claim=self.store._check_claim(db,task_id,token,project)
        if claim['stage']!=stage or claim['scene_id'] is not None: raise Problem('Task must match the exact story stage.',409)
        return claim
    def start_story(self,project_id,context,expected_revision,task_id=None,token=None):
        C.sid(project_id); C.bounded(context)
        C.fields(context,{'mode','language','direction','provenance'},{'mode','language','direction','provenance'})
        if context['mode']!='new_fiction_narrator' or context['language']!='English': raise Problem('This workflow requires the explicitly selected new English fiction narrator.')
        for k in ('direction','provenance'): text(context[k],k,10000,True)
        if token is not None and not isinstance(token,str): raise Problem('Private lease token must be text.')
        if token and token in encode(context): raise Problem('Private task tokens must not appear in story context.')
        if type(expected_revision) is not int: raise Problem('Include exact expected project revision.')
        with self.store.db(True) as db:
            p=self.store._project(db,project_id)
            if task_id is not None or token is not None: self._lease(db,project_id,'premise',task_id,token)
            if p['revision']!=expected_revision: raise Problem('Project revision changed; refresh before enrollment.',409)
            old=enrolled(db,project_id)
            if old:
                if old['context_sha256']!=C.sha(context): raise Problem('Managed story context is immutable; create another project.',409)
            else:
                if p['workflow_id']!='comic-to-flow' or p['revision']!=expected_revision: raise Problem('Enroll the current Google Flow film revision.',409)
                if p['scenes'] or any(a['approved_version_id'] for a in p['artifacts'] if a['kind'] in ('premise','comic','script')): raise Problem('Existing approvals/scenes cannot be migrated; create a managed project from the same brief.',409)
                db.execute('INSERT INTO story_projects VALUES(?,?,?,?,?)',(project_id,1,encode(context),C.sha(context),now()))
                self.store.event(db,project_id,'story','Enrolled immutable managed story context')
        return self.get_story(project_id)
    def _source(self,db,p,version_id,role=None,approved=False,latest=True):
        C.sid(version_id)
        receipt=db.execute('SELECT * FROM story_receipts WHERE version_id=? AND project_id=?',(version_id,p['id'])).fetchone()
        if not receipt or role and receipt['role']!=role: raise Problem('Missing managed service receipt for exact source version.',409)
        a=next((a for a in p['artifacts'] if any(v['id']==version_id for v in a['versions'])),None)
        v=next(v for v in a['versions'] if v['id']==version_id)
        if latest and a['latest']['id']!=version_id: raise Problem('A newer managed source version exists; refresh source pins.',409)
        if approved and (a['approved_version_id']!=version_id or v['stale']): raise Problem('Source requires current human approval.',409)
        env=v.get('metadata',{}).get('story',{})
        if env!={'schema_version':1,'role':receipt['role'],'source_file_index':0,'source_sha256':receipt['source_sha256'],'context_sha256':receipt['context_sha256']}: raise Problem('Managed artifact envelope changed.',409)
        enrollment=self._enrollment(db,p['id'])
        if env['context_sha256']!=enrollment['context_sha256']: raise Problem('Wrong managed context.',409)
        blobs=[]
        for file_index,info in enumerate(v['files']):
            path=(self.store.root/info['path']).resolve()
            if not path.is_relative_to(self.store.root/'assets') or not path.is_file() or path.stat().st_size>200*1024*1024: raise Problem('Managed source file unavailable.',409)
            raw=path.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=info['sha256']: raise Problem('Managed source file hash changed.',409)
            if file_index<2: blobs.append(raw)
        if len(blobs)<2 or hashlib.sha256(blobs[0]).hexdigest()!=receipt['source_sha256']: raise Problem('Managed structured source integrity changed.',409)
        from .production import load_finite_json
        source=load_finite_json(blobs[0]); C.bounded(source)
        render=self._render(receipt['role'],source)
        if v['content']!=render or blobs[1]!=render.encode(): raise Problem('Readable document differs from canonical managed source.',409)
        return source,a,v
    def _pin(self,db,p,value,role):
        C.pin(value)
        cache=p.setdefault('_story_validation_cache',{})
        key=(value['version_id'],value['sha256'],role)
        if key in cache: return cache[key]
        source,a,v=self._source(db,p,value['version_id'],role,True,latest=False)
        if v['hash']!=value['sha256']: raise Problem('Wrong exact source hash.',409)
        self._validate(db,p,a,v,source,role)
        cache[key]=source
        return source
    def _render(self,role,source):
        if role=='premise': return C.render_premise(source)
        if role=='screenplay': return C.render_screenplay(source)
        if role=='image_request': return 'Exact image request for director authorization.\n\n'+encode(source)+'\n\nHuman image review is still required.'
        return 'Comic review: assess readability, meaningful scenes and character consistency. Technical checks do not prove semantic quality.\n\n'+encode(source)
    def _guard_sources(self,db,p,source,role):
        enrollment=self._enrollment(db,p['id'])
        if source.get('context_sha256')!=enrollment['context_sha256']: raise Problem('Wrong story context hash.',409)
        if role=='premise':
            from .research import ResearchService
            research=ResearchService(self.store).project_research(p['id'])
            expected={'report_id':research['report']['id'],'sha256':research['report']['sha256'],'idea_id':research['idea']['id']} if research else None
            if source['research_pin']!=expected or research and not research['is_current']: raise Problem('Selected research pin changed or is missing.',409)
        elif role in ('image_request','sample','comic_pages','screenplay'):
            self._pin(db,p,source['premise'],'premise')
            if role=='screenplay' or role=='image_request' and source['role']=='comic_pages' or role=='comic_pages': self._pin(db,p,source['sample'],'sample')
            if role=='screenplay': self._pin(db,p,source['comic'],'comic_pages')
    def _validate(self,db,p,a,v,source,role):
        self._guard_sources(db,p,source,role)
        if role=='premise': self._verify_helpers(p,source)
        elif role=='image_request': self._request_contract(db,p,source)
        elif role in ('sample','comic_pages'): self._images_contract(db,p,source,v)
        elif role=='screenplay':
            premise=self._pin(db,p,source['premise'],'premise'); comic=self._pin(db,p,source['comic'],'comic_pages')
            content={k:v for k,v in source.items() if k not in ('timing','screenplay_text','evidence')}
            timing=C.screenplay_source(content,premise,[x['page_id'] for x in comic['pages']],p['settings']['production_brief']['target_seconds'])
            if timing!=source['timing'] or source['screenplay_text']!=C.render_screenplay(source) or source['evidence']!=premise['evidence']: raise Problem('Canonical screenplay or helper evidence changed.',409)
    def _save(self,project,source,role,task_id,token,envelope=None,extra=(),guard=None):
        stage=ROLES[role][1]; C.bounded(source)
        if token is not None and not isinstance(token,str): raise Problem('Private lease token must be text.')
        if token and token in encode(source): raise Problem('Private task tokens must not appear in story source.')
        # A managed role has one artifact identity. Revisions require exact envelope.
        envelope=envelope or {}
        with self.store.db() as db:
            p=self.store._project(db,project); self._lease(db,project,stage,task_id,token); context=self._enrollment(db,project)
            trusted={r['version_id'] for r in db.execute('SELECT version_id FROM story_receipts WHERE project_id=? AND role=?',(project,role))}
            existing=[a for a in p['artifacts'] if any(v['id'] in trusted for v in a['versions'])]
            if role=='image_request': existing=[a for a in existing if a['latest']['metadata']['story'].get('role')==role and self._source(db,p,a['latest']['id'],role)[0]['role']==source['role']]
            if existing and envelope.get('artifact_id')!=existing[0]['id']: raise Problem('Revise the existing managed artifact with artifact_id and expected_version.',409)
            if envelope.get('artifact_id') and (not existing or existing[0]['id']!=envelope['artifact_id']): raise Problem('Wrong managed role/artifact identity.',409)
            self._guard_sources(db,p,source,role)
            inputs=stage_action(p,stage)['inputs']
            for key in ('premise','sample','comic'):
                if isinstance(source.get(key),dict): inputs.append(source[key]['version_id'])
            if source.get('request_version_id'): inputs.append(source['request_version_id'])
            inputs=list(dict.fromkeys(inputs))
        raw=encode(source).encode(); render=self._render(role,source)
        env={'schema_version':1,'role':role,'source_file_index':0,'source_sha256':hashlib.sha256(raw).hexdigest(),'context_sha256':context['context_sha256']}
        payload={'title':{'premise':'Managed premise','image_request':'Exact image request: '+source.get('role',''),'sample':'Calibrated visual sample','comic_pages':'Ten-page comic','screenplay':'Full managed screenplay'}[role],'kind':ROLES[role][0],'stage':stage,'content':render,'prompt':source.get('generation_direction',''),'inputs':inputs,'metadata':{'story':env},'task_id':task_id,'task_token':token,**envelope}
        def check(db,p):
            self._lease(db,project,stage,task_id,token); self._guard_sources(db,p,source,role)
            if guard: guard(db,p)
        def receipt(db,artifact_id,version_id):
            db.execute('INSERT INTO story_receipts VALUES(?,?,?,?,?)',(version_id,project,role,env['source_sha256'],context['context_sha256']))
            if role=='image_request': db.execute('INSERT INTO story_requests VALUES(?,?,?)',(version_id,project,source['role']))
            current=self.store._project(db,project)
            a=next(a for a in current['artifacts'] if a['id']==artifact_id)
            self._validate(db,current,a,a['latest'],source,role)
        saved=self.store.add_version(project,payload,[('story-source.json',raw),('review.txt',render.encode()),*extra,('narrator-context.json',context['context'].encode())],actor='story service',enforce_gate=True,guard=check,_story_receipt=receipt)
        self.store.submit(saved['version_id'],'story service',guard=check)
        return {**saved,'review_required':True,'human_review_required':True,'story':self.get_story(project)}
    def _envelope(self,source):
        if not isinstance(source,dict): raise Problem('Story source must be an object.')
        source=deepcopy(C.bounded(source)); envelope={k:source.pop(k) for k in ('artifact_id','expected_version') if k in source}
        if bool(envelope.get('artifact_id'))!=bool(envelope.get('expected_version')): raise Problem('Revisions need artifact_id and expected_version.')
        for v in envelope.values(): C.sid(v)
        return source,envelope
    def save_story_premise(self,project_id,source,task_id,token):
        from .skill_runner import run_tool
        source,envelope=self._envelope(source)
        with self.store.db() as db:
            p=self.store._project(db,project_id); context=self._enrollment(db,project_id); self._lease(db,project_id,'premise',task_id,token)
            formulas=json.loads((ROOT/'.agents/skills/yt-script/hooks.json').read_text())['hooks']
            C.premise_source(source,context['context_sha256'],{f['id'] for f in formulas}); self._guard_sources(db,p,source,'premise')
        work=self.store.root/'work'; work.mkdir(exist_ok=True)
        evidence={}; extras=[]
        for key,tool in [('hooks','hookscore'),('titles','title')]:
            raw='\n'.join(x['text'] for x in source[key])+'\n'
            with tempfile.NamedTemporaryFile(mode='w',suffix='.txt',dir=work,delete=False) as out: out.write(raw); path=Path(out.name)
            result=run_tool(self.store,project_id,tool,[str(path)],task_id,token)
            info=self.store.get_version(result['version_id'])['version']['files'][0]
            evidence[key]={'version_id':result['version_id'],'file_index':0,'sha256':info['sha256'],'result':result['result']}
            extras.append((key+'.txt',raw.encode()))
        chosen=next(t['text'] for t in source['titles'] if t['id']==source['selected_title_id'])
        result=run_tool(self.store,project_id,'title',['--title',chosen,'--thumb',source['thumbnail']['text']],task_id,token)
        info=self.store.get_version(result['version_id'])['version']['files'][0]
        evidence['pairing']={'version_id':result['version_id'],'file_index':0,'sha256':info['sha256'],'result':result['result']}
        source['evidence']=evidence
        source['panels']={'hooks':evidence['hooks']['result'][:2],'titles':evidence['titles']['result'][:3],'boundary':'Heuristic scores do not predict views.'}
        self._verify_helpers(self.store.project(project_id),source)
        return self._save(project_id,source,'premise',task_id,token,envelope,extras,lambda db,p:self._verify_helpers(p,source))
    def _verify_helpers(self,p,source):
        from .production import _evidence, load_finite_json
        verified,_=_evidence(self.store,p,None)
        for key,tool,field in [('hooks','hookscore','hook'),('titles','title','title'),('pairing','title','title')]:
            ref=source['evidence'][key]; C.fields(ref,{'version_id','file_index','sha256','result'},{'version_id','file_index','sha256','result'})
            ev=next((e for e in verified if e['version_id']==ref['version_id'] and e['tool_name']==tool and not e['sources_changed'] and not e['stale']),None)
            if not ev or ev['receipt']!={'file_index':ref['file_index'],'sha256':ref['sha256']}: raise Problem('Actual current helper receipt is missing or changed.',409)
            helper=next(v for a in p['artifacts'] for v in a['versions'] if v['id']==ref['version_id'])
            path=(self.store.root/helper['files'][ref['file_index']]['path']).resolve()
            if not path.is_relative_to(self.store.root/'assets'): raise Problem('Invalid registered helper receipt path.',409)
            receipt=load_finite_json(path.read_bytes())
            if receipt['result']!=ref['result']: raise Problem('Helper result differs from receipt.',409)
            results=ref['result'] if isinstance(ref['result'],list) else [ref['result']]
            expected=[c['text'] for c in source[key]] if key!='pairing' else [next(t['text'] for t in source['titles'] if t['id']==source['selected_title_id'])]
            if sorted(r.get(field,'') for r in results)!=sorted(expected): raise Problem('Helper receipt does not match exact submitted candidates.',409)
            execution=receipt['youtube_execution']; argv=execution['argv'][2:]
            if key=='pairing':
                if argv!=['--title',expected[0],'--thumb',source['thumbnail']['text'],'--json']: raise Problem('Title/thumbnail pairing receipt mismatched.',409)
            else:
                files=execution['input_files']
                if len(files)!=1 or argv!=[files[0]['path'],'--json']: raise Problem('Helper input receipt mismatched.',409)
                path=Path(files[0]['path'])
                if not path.is_file() or path.stat().st_size>1024*1024 or hashlib.sha256(path.read_bytes()).hexdigest()!=files[0]['sha256'] or path.read_text().splitlines()!=expected: raise Problem('Original helper input changed.',409)
        if source['panels']!={'hooks':source['evidence']['hooks']['result'][:2],'titles':source['evidence']['titles']['result'][:3],'boundary':'Heuristic scores do not predict views.'}: raise Problem('Scored panels changed.',409)
    def _reference(self,db,p,ref):
        C.fields(ref,{'version_id','file_index','sha256'},{'version_id','file_index','sha256'}); C.sid(ref['version_id']); C.integer(ref['file_index'],'reference file index',0,100); C.digest(ref['sha256'])
        a=next((a for a in p['artifacts'] if any(v['id']==ref['version_id'] for v in a['versions'])),None)
        if not a or a['approved_version_id']!=ref['version_id']: raise Problem('Reference must pin current approved project media.',409)
        v=next(v for v in a['versions'] if v['id']==ref['version_id'])
        if v['stale'] or ref['file_index']>=len(v['files']): raise Problem('Reference is stale or missing.',409)
        f=v['files'][ref['file_index']]; path=(self.store.root/f['path']).resolve()
        if not path.is_relative_to(self.store.root/'assets') or not path.is_file() or f['sha256']!=ref['sha256'] or hashlib.sha256(path.read_bytes()).hexdigest()!=ref['sha256']: raise Problem('Pinned reference file changed.',409)
    def _request_contract(self,db,p,source):
        base={'schema_version','context_sha256','role','premise','entries','style','cast_locks','tool','attempt_ceiling','allowance','origin'}
        if source.get('role')=='comic_pages': base.add('sample')
        C.fields(source,base,base)
        if type(source['schema_version']) is not int or source['schema_version']!=1 or source['role'] not in ('sample','comic_pages'): raise Problem('Invalid image request role/schema.')
        count=1 if source['role']=='sample' else 10
        C.items(source['entries'],'image entries',count,count)
        for ordinal,entry in enumerate(source['entries'],1):
            C.fields(entry,{'page_id','ordinal','beat','prompt','reference_pins','expected_format'},{'page_id','ordinal','beat','prompt','reference_pins','expected_format'}); C.sid(entry['page_id'])
            if type(entry['ordinal']) is not int or entry['ordinal']!=ordinal: raise Problem('Page ordinals must be exactly 1–10 in reading order (sample ordinal 1).')
            for k in ('beat','prompt'): text(entry[k],k,12000,True)
            if entry['expected_format'] not in ('PNG','JPEG','WEBP'): raise Problem('Unsupported expected image format.')
            C.items(entry['reference_pins'],'reference pins',0,30)
            for ref in entry['reference_pins']: self._reference(db,p,ref)
        C.unique([e['page_id'] for e in source['entries']],'page IDs')
        premise=self._pin(db,p,source['premise'],'premise')
        if source['cast_locks']!={c['id']:c['design'] for c in premise['cast']}: raise Problem('Cast locks must preserve permanent premise designs.')
        text(source['style'],'style locks',10000,True)
        C.integer(source['attempt_ceiling'],'attempt ceiling',1,20)
        C.fields(source['allowance'],{'disclosure','max_cost','unit'},{'disclosure','max_cost','unit'})
        text(source['allowance']['disclosure'],'cost disclosure',4000,True); text(source['allowance']['unit'],'cost unit',100,True)
        cost=source['allowance']['max_cost']
        # Check range without coercing arbitrarily large JSON integers to float.
        if type(cost) not in (int,float) or not 0<=cost<=1000000:
            raise Problem('max_cost must be a finite number between 0 and 1000000.')
        if source['tool'] not in ('active-session:imagegen','supplied-file-import'): raise Problem('Only active-session imagegen or explicit supplied imports are supported.')
        if source['tool']=='supplied-file-import':
            C.fields(source['origin'],{'generator','prompt_evidence','original_evidence'},{'generator','prompt_evidence','original_evidence'})
            for k in source['origin']: text(source['origin'][k],k,12000,True)
        elif source['origin'] is not None: raise Problem('Generated request origin must be null until actual attempt result.')
    def save_story_image_request(self,project_id,source,task_id,token):
        source,envelope=self._envelope(source)
        with self.store.db() as db:
            p=self.store._project(db,project_id); self._lease(db,project_id,'comic',task_id,token); self._enrollment(db,project_id)
            self._request_contract(db,p,source); self._guard_sources(db,p,source,'image_request')
        return self._save(project_id,source,'image_request',task_id,token,envelope,guard=lambda db,p:self._request_contract(db,p,source))
    def _request(self,db,p,version_id,*,latest=True):
        source,a,v=self._source(db,p,version_id,'image_request',True,latest=latest)
        self._validate(db,p,a,v,source,'image_request'); return source
    def begin_story_image_attempt(self,project_id,request_version_id,task_id,token):
        C.sid(request_version_id)
        with self.store.db(True) as db:
            p=self.store._project(db,project_id); self._lease(db,project_id,'comic',task_id,token)
            request=self._request(db,p,request_version_id)
            if request['tool']!='active-session:imagegen': raise Problem('Supplied-file imports do not reserve generation attempts.')
            attempts=[json.loads(r['data']) for r in db.execute('SELECT data FROM story_attempts WHERE request_version_id=?',(request_version_id,))]
            unresolved=[json.loads(r['data']) for r in db.execute('SELECT a.data FROM story_attempts a JOIN story_requests r ON r.version_id=a.request_version_id WHERE a.project_id=? AND r.role=?',(project_id,request['role']))]
            if any(a['status'] in ('in_progress','unknown') for a in unresolved): raise Problem('Reconcile unresolved image attempt before retry, including previous request versions.',409)
            # Each authorized request permits one attempt. Further attempts require an exact new request revision/authorization.
            if attempts: raise Problem('Retry needs a new exact request revision and director authorization.',409)
            key=ident('image_attempt'); data={'status':'in_progress','request_version_id':request_version_id,'tool':'active-session:imagegen','results':[]}
            db.execute('INSERT INTO story_attempts VALUES(?,?,?,?,?)',(key,project_id,request_version_id,encode(data),now()))
            self.store.event(db,project_id,'image_attempt','Recorded exact image attempt before generation','story service')
        return {'attempt_id':key,**data,'generation_performed':False}
    def record_story_image_attempt(self,project_id,attempt_id,result,task_id,token):
        C.sid(attempt_id); C.bounded(result)
        if token is not None and not isinstance(token,str): raise Problem('Private lease token must be text.')
        if token and token in encode(result): raise Problem('Private task tokens must not appear in image result evidence.')
        C.fields(result,{'status','evidence','correlation','returned_files'},{'status','evidence','correlation','returned_files'})
        if result['status'] not in ('succeeded','failed','unknown'): raise Problem('Image result needs succeeded, failed or unknown status.')
        text(result['evidence'],'actual tool result evidence',12000,True)
        if result['correlation'] is not None: text(result['correlation'],'actual correlation',1000,True)
        C.items(result['returned_files'],'returned files',0,10)
        for f in result['returned_files']:
            C.fields(f,{'page_id','sha256'},{'page_id','sha256'}); C.sid(f['page_id']); C.digest(f['sha256'])
        C.unique([f['page_id'] for f in result['returned_files']],'returned page IDs')
        with self.store.db(True) as db:
            p=self.store._project(db,project_id); self._lease(db,project_id,'comic',task_id,token)
            row=self.store.required(db,'story_attempts',attempt_id)
            if row['project_id']!=project_id: raise Problem('Image attempt belongs to another project.',409)
            # Historical reconciliation must remain possible after source/request revisions.
            request,_,_=self._source(db,p,row['request_version_id'],'image_request',latest=False); old=json.loads(row['data'])
            if old['status'] not in ('in_progress','unknown'): raise Problem('Image result is terminal; cannot rewrite history.',409)
            if result['status']=='succeeded':
                if [f['page_id'] for f in result['returned_files']]!=[e['page_id'] for e in request['entries']]: raise Problem('Successful result must identify every requested page in order.')
                if result['correlation'] is None: raise Problem('Missing provider/tool correlation stays unknown; do not invent a receipt.')
            new={**old,'status':result['status'],'results':[*old['results'],deepcopy(result)]}
            db.execute('UPDATE story_attempts SET data=? WHERE id=?',(encode(new),attempt_id))
            self.store.event(db,project_id,'image_attempt','Recorded image result '+result['status'],'story service')
        return {'attempt_id':attempt_id,**new}
    def _images_contract(self,db,p,source,version=None):
        keys={'schema_version','context_sha256','role','premise','request_version_id','attempt_id','pages','provenance','image_data'}
        if source['role']=='comic_pages': keys.add('sample')
        C.fields(source,keys,keys)
        if type(source['schema_version']) is not int or source['schema_version']!=1 or source['role'] not in ('sample','comic_pages'): raise Problem('Invalid comic image role/schema.')
        # Already registered evidence pins its approved request, even while a
        # replacement request is pending. New imports still require latest auth.
        request=self._request(db,p,source['request_version_id'],latest=version is None)
        if source['attempt_id'] is not None: C.sid(source['attempt_id'])
        if request['role']!=source['role'] or request['premise']!=source['premise'] or request.get('sample')!=source.get('sample'): raise Problem('Image source pins differ from exact authorized request.',409)
        count=len(request['entries']); C.items(source['pages'],'page mapping',count,count); C.items(source['image_data'],'image data',count,count)
        if source['provenance']!=({'mode':'supplied-file-import','origin':request['origin']} if request['tool']=='supplied-file-import' else {'mode':'active-session:imagegen','attempt_id':source['attempt_id']}): raise Problem('Image provenance must match exact request/attempt.')
        if request['tool']=='supplied-file-import':
            if source['attempt_id'] is not None: raise Problem('Supplied art cannot claim retroactive generation reservation.')
        else:
            C.sid(source['attempt_id'])
            row=self.store.required(db,'story_attempts',source['attempt_id'])
            data=json.loads(row['data'])
            if row['project_id']!=p['id'] or row['request_version_id']!=source['request_version_id'] or data['status']!='succeeded': raise Problem('Images require exact succeeded generation attempt.',409)
            returned=data['results'][-1]['returned_files']
            if returned!=[{'page_id':page['page_id'],'sha256':image['sha256']} for page,image in zip(source['pages'],source['image_data'])]: raise Problem('Returned generation files differ from registered originals.',409)
        for i,(page,entry,info) in enumerate(zip(source['pages'],request['entries'],source['image_data'])):
            C.fields(page,{'page_id','file_index','beat','continuity'},{'page_id','file_index','beat','continuity'})
            if page['page_id']!=entry['page_id'] or type(page['file_index']) is not int or page['file_index']!=i+2 or page['beat']!=entry['beat']: raise Problem('Pages must map exact stable request IDs, beats and ordered registered file indices (2 onward).')
            text(page['continuity'],'cast continuity',4000,True)
            if info['format']!=entry['expected_format']: raise Problem('Decoded format differs from authorized request.')
            if version:
                f=version['files'][i+2]; path=(self.store.root/f['path']).resolve()
                if not path.is_relative_to(self.store.root/'assets') or C.image_info(path.read_bytes())!=info: raise Problem('Registered image content differs from verified source.',409)
        C.unique([i['pixel_sha256'] for i in source['image_data']],'decoded page images')
    def register_story_images(self,project_id,source,file_paths,task_id,token):
        source,envelope=self._envelope(source)
        allowed={'schema_version','context_sha256','role','premise','sample','request_version_id','attempt_id','pages','provenance'}
        required=allowed-{'sample'}
        if source.get('role')=='comic_pages': required.add('sample')
        C.fields(source,allowed,required)
        if not isinstance(file_paths,list) or len(file_paths) not in (1,10): raise Problem('Supply the exact sample or ten page files.')
        with self.store.db() as db:
            self._lease(db,project_id,'comic',task_id,token); self._enrollment(db,project_id)
        files=[]; info=[]
        for i,path in enumerate(file_paths):
            if not isinstance(path,str) or not Path(path).is_absolute() or not Path(path).is_file(): raise Problem('Import paths must be explicit existing absolute files.')
            path=Path(path)
            if path.stat().st_size>25*1024*1024: raise Problem('Image exceeds 25 MB.')
            raw=path.read_bytes(); decoded=C.image_info(raw); info.append(decoded)
            suffix={'PNG':'png','JPEG':'jpg','WEBP':'webp'}[decoded['format']]
            files.append((f'page-{i+1:02}.{suffix}',raw))
        source['image_data']=info
        with self.store.db() as db:
            p=self.store._project(db,project_id); self._lease(db,project_id,'comic',task_id,token); self._guard_sources(db,p,source,source['role']); self._images_contract(db,p,source)
        return self._save(project_id,source,source['role'],task_id,token,envelope,files,guard=lambda db,p:self._images_contract(db,p,source))
    def save_story_screenplay(self,project_id,source,task_id,token):
        source,envelope=self._envelope(source)
        with self.store.db() as db:
            required={'schema_version','context_sha256','premise','sample','comic','cast_ids','beats','narrative_scenes','shots','packages','lines','actions','selected_hook_id','hook_explanation','payoff','closing_ask','adaptation_notes','planned_seconds','fps','expected_scenes','generation_direction'}
            C.fields(source,required,required)
            p=self.store._project(db,project_id); self._lease(db,project_id,'script',task_id,token); self._guard_sources(db,p,source,'screenplay')
            premise=self._pin(db,p,source['premise'],'premise'); comic=self._pin(db,p,source['comic'],'comic_pages')
            timing=C.screenplay_source(source,premise,[x['page_id'] for x in comic['pages']],p['settings']['production_brief']['target_seconds'])
            if source['expected_scenes']!=scene_snapshot(p): raise Problem('Expected scene snapshot changed; refresh before saving screenplay.',409)
        source['timing']=timing; source['evidence']=premise['evidence']; source['screenplay_text']=C.render_screenplay(source)
        return self._save(project_id,source,'screenplay',task_id,token,envelope)
    def _active_plan(self,db,project):
        row=db.execute('SELECT * FROM story_plans WHERE project_id=? ORDER BY rowid DESC LIMIT 1',(project,)).fetchone()
        return {**dict(row),'data':json.loads(row['data'])} if row else None
    def _activate(self,db,p,v,source):
        active=self._active_plan(db,p['id'])
        if active and active['version_id']==v['id']:
            if scene_snapshot(p)!=active['data']['after']: raise Problem('Managed scene differs from approved screenplay; revise screenplay.',409)
            return
        before=scene_snapshot(p)
        if source['expected_scenes']!=before: raise Problem('Scene snapshot changed while screenplay awaited approval.',409)
        old_mapping=active['data']['mapping'] if active else []
        if not active and before: raise Problem('First managed screenplay requires an empty scene set.',409)
        if active and [m['package_id'] for m in old_mapping]!=[x['id'] for x in source['packages']]: raise Problem('Package topology is locked; use a separate project for reordered/added/removed packages.',409)
        if active and sum(x['end_frame']-x['start_frame'] for x in source['packages'])!=sum(x['data']['duration']*30 for x in active['data']['after']): raise Problem('Approved total runtime is locked for compatible revisions; use a separate project to change it.',409)
        if active and before!=active['data']['after']: raise Problem('Managed scenes changed; reconcile through an explicit screenplay revision.',409)
        if db.execute("SELECT 1 FROM tasks WHERE project_id=? AND stage NOT IN ('premise','comic','script') AND status='claimed' AND expires>?",(p['id'],time.time())).fetchone(): raise Problem('Release live downstream task claims before screenplay activation.',409)
        if db.execute("SELECT 1 FROM jobs WHERE project_id=? AND status IN ('queued','running')",(p['id'],)).fetchone(): raise Problem('Wait for queued/running jobs before screenplay activation.',409)
        mapping=[]
        for i,package in enumerate(source['packages'],1):
            scene_id=old_mapping[i-1]['scene_id'] if active else ident('scene')
            value={k:package[k] for k in ('title','purpose','emotion','start_state','end_state','locked','flexible','voice_notes')}; value['duration']=(package['end_frame']-package['start_frame'])//30
            if active: db.execute('UPDATE scenes SET data=?,revision=revision+1 WHERE id=?',(encode(value),scene_id))
            else: db.execute('INSERT INTO scenes(id,project_id,ordinal,data) VALUES(?,?,?,?)',(scene_id,p['id'],i,encode(value)))
            mapping.append({'package_id':package['id'],'scene_id':scene_id})
        after=scene_snapshot(self.store._project(db,p['id']))
        data={'mapping':mapping,'before':before,'after':after,'previous_version_id':active['version_id'] if active else None}
        db.execute('INSERT INTO story_plans VALUES(?,?,?,?,?)',(ident('story_plan'),p['id'],v['id'],encode(data),now()))
        self.store.event(db,p['id'],'story_plan','Activated screenplay package scenes atomically with human approval')
    def _audio_draft(self,db,project_id,scene_id):
        p=self.store._project(db,project_id); self._enrollment(db,project_id); active=self._active_plan(db,project_id)
        if not active: raise Problem('Approve a current managed screenplay before requesting dialogue drafts.',409)
        source,a,v=self._source(db,p,active['version_id'],'screenplay',True,latest=False); self._validate(db,p,a,v,source,'screenplay')
        if scene_snapshot(p)!=active['data']['after']: raise Problem('Scene differs from approved screenplay; create a screenplay revision.',409)
        mapping=next((m for m in active['data']['mapping'] if m['scene_id']==scene_id),None)
        if not mapping: raise Problem('Scene is not in the approved managed plan.',409)
        package=next(x for x in source['packages'] if x['id']==mapping['package_id'])
        scene=next(s for s in p['scenes'] if s['id']==scene_id)
        draft=C.audio_draft(source,self._pin(db,p,source['premise'],'premise')['cast'],package,v['id'])
        return {'screenplay_version_id':v['id'],'scene_revision':scene['revision'],'source':draft,'voice_selection_required':bool(draft['lines']),'speech_required':bool(draft['lines'])}
    def get_story_audio_draft(self,project_id,scene_id):
        C.sid(project_id); C.sid(scene_id)
        with self.store.db() as db: return self._audio_draft(db,project_id,scene_id)
    def guard_audio(self,db,project_id,scene_id,source):
        if not enrolled(db,project_id): return
        expected=self._audio_draft(db,project_id,scene_id)['source']; actual=deepcopy(C.bounded(source))
        if not isinstance(actual,dict) or not isinstance(actual.get('characters'),dict): raise Problem('Use canonical managed screenplay audio draft.',409)
        for key,char in actual['characters'].items():
            if key not in expected['characters'] or not isinstance(char,dict): raise Problem('Permanent screenplay cast changed.',409)
            permitted={'name','color','voice','rate','rate_wpm'}
            if set(char)-permitted: raise Problem('Unsupported managed voice controls.',409)
            char['voice']=''; char['rate']=0; char.pop('rate_wpm',None)
        # PCM recordings may implement canonical spoken text; their bytes are verified by AudioService.
        for line in actual.get('lines',[]):
            if isinstance(line,dict): line.pop('audio_file',None)
        if actual!=expected: raise Problem('Managed dialogue/timing/direction differs from screenplay. Create a screenplay revision before rendering.',409)
        if len(encode(source).encode('utf-8'))-len(encode(expected).encode('utf-8')) > C.MANAGED_CONTROL_BYTES:
            raise Problem(f"Package {expected['sequence_id']} audio controls exceed {C.MANAGED_CONTROL_BYTES} additional UTF-8 bytes. Use shorter voice IDs/recording paths or fewer explicit pacing fields.")
    def get_story(self,project_id):
        C.sid(project_id)
        with self.store.db() as db:
            p=self.store._project(db,project_id); row=enrolled(db,project_id)
            if not row:
                eligible=p['workflow_id']=='comic-to-flow' and not p['scenes'] and not any(a['approved_version_id'] for a in p['artifacts'] if a['kind'] in ('premise','comic','script'))
                return {'project_id':project_id,'managed':False,'enrollment_eligible':eligible,'label':'Manual story workflow — structured production unverified','artifacts':[],'requests':[],'attempts':[],'plans':[],'active_plan':None,'blockers':['Enroll an eligible Google Flow project to use structured story production.'],'revision_stages':[]}
            row=self._enrollment(db,project_id); artifacts=[]; blockers=[]
            for r in db.execute('SELECT * FROM story_receipts WHERE project_id=? ORDER BY rowid',(project_id,)):
                a=next(a for a in p['artifacts'] if any(v['id']==r['version_id'] for v in a['versions'])); v=next(v for v in a['versions'] if v['id']==r['version_id'])
                source=None; issues=[]
                try:
                    source,_,_=self._source(db,p,v['id'],r['role'],latest=False)
                    self._validate(db,p,a,v,source,r['role'])
                except (Problem,OSError,KeyError,TypeError,ValueError) as error: issues.append(str(error))
                current=a['latest']['id']==v['id']
                if current: blockers.extend(issues)
                artifacts.append({'artifact_id':a['id'],'version_id':v['id'],'number':v['number'],'role':r['role'],'status':v['status'],'stale':v['stale'] or bool(issues),'is_latest':current,'approved':a['approved_version_id']==v['id'],'sha256':v['hash'],'source':source,'files':[{k:f[k] for k in ('name','mime','size','sha256')} for f in v['files']],'issues':issues})
            plans=[{**dict(r),'data':json.loads(r['data'])} for r in db.execute('SELECT * FROM story_plans WHERE project_id=? ORDER BY rowid',(project_id,))]
            active=plans[-1] if plans else None
            if active and scene_snapshot(p)!=active['data']['after']: blockers.append('Managed scene snapshot differs from approved screenplay; revise screenplay.')
            for role in ('premise','sample','comic_pages','screenplay'):
                if not any(a['role']==role and a['approved'] and not a['stale'] for a in artifacts): blockers.append('Human approval required for current '+role+'.')
            stages=[]
            for stage in ('premise','comic','script'):
                try: stages.append(stage_action(p,stage))
                except Problem: pass
            return {'project_id':project_id,'managed':True,'schema_version':1,'context':json.loads(row['context']),'context_sha256':row['context_sha256'],'label':'Managed active-session comic and screenplay','artifacts':artifacts,'requests':[a for a in artifacts if a['role']=='image_request'],'attempts':[{'attempt_id':r['id'],'created':r['created'],**json.loads(r['data'])} for r in db.execute('SELECT * FROM story_attempts WHERE project_id=? ORDER BY rowid',(project_id,))],'plans':plans,'active_plan':active,'scene_snapshot':scene_snapshot(p),'blockers':list(dict.fromkeys(blockers)),'revision_stages':stages,'review_required':True}

def guard_managed_registration(db,project,kind,stage,artifact_id,receipt_callback):
    if not enrolled(db,project): return
    existing=db.execute('SELECT 1 FROM story_receipts r JOIN versions v ON v.id=r.version_id WHERE v.artifact_id=?',(artifact_id,)).fetchone()
    if receipt_callback is None and (existing or kind in ('premise','comic','script') and stage in ('premise','comic','script')): raise Problem('Managed story deliverables require StoryService registration and trusted service receipt.',409)

def validate_managed_artifact(store,db,p,a,v):
    if not enrolled(db,p['id']): return
    receipt=db.execute('SELECT * FROM story_receipts WHERE version_id=?',(v['id'],)).fetchone()
    if not receipt:
        if a['kind'] in ('premise','comic','script') or v.get('metadata',{}).get('story'): raise Problem('Managed deliverable has no trusted service receipt.',409)
        # Generic downstream artifacts must still validate every managed upstream source.
        service=StoryService(store)
        for source_id in v.get('inputs',[]):
            upstream=db.execute('SELECT role FROM story_receipts WHERE version_id=? AND project_id=?',(source_id,p['id'])).fetchone()
            if upstream:
                source,artifact,version=service._source(db,p,source_id,upstream['role'],True,latest=False)
                service._validate(db,p,artifact,version,source,upstream['role'])
        return
    service=StoryService(store); source,_,_=service._source(db,p,v['id'],receipt['role'],latest=False); service._validate(db,p,a,v,source,receipt['role'])

def before_approval(store,db,p,a,v):
    validate_managed_artifact(store,db,p,a,v)
    receipt=db.execute('SELECT * FROM story_receipts WHERE version_id=?',(v['id'],)).fetchone()
    if not receipt: return
    if a['latest']['id']!=v['id']: raise Problem('Approve only the latest exact managed artifact version.',409)
    if receipt['role']=='screenplay':
        service=StoryService(store); source,_,_=service._source(db,p,v['id'],'screenplay'); service._activate(db,p,v,source)

def managed_version_stale(store,db,project_id,artifact,version,versions):
    """Read-only integrity/currentness check for Store readiness; never opens a second DB.

    No rendering/approval side effects. Full semantic contracts are rechecked at
    registration, checks and inside the approval transaction.
    """
    receipt=db.execute('SELECT * FROM story_receipts WHERE version_id=?',(version['id'],)).fetchone()
    if not receipt:
        return artifact['kind'] in ('premise','comic','script') or bool(version.get('metadata',{}).get('story'))
    try:
        context=enrolled(db,project_id)
        env=version['metadata']['story']
        if env!={'schema_version':1,'role':receipt['role'],'source_file_index':0,'source_sha256':receipt['source_sha256'],'context_sha256':receipt['context_sha256']} or env['context_sha256']!=context['context_sha256']: return True
        raw=None
        for i,f in enumerate(version['files']):
            path=(store.root/f['path']).resolve()
            if not path.is_relative_to(store.root/'assets') or not path.is_file() or path.stat().st_size>200*1024*1024: return True
            data=path.read_bytes()
            if hashlib.sha256(data).hexdigest()!=f['sha256']: return True
            if i==0: raw=data
        if raw is None or hashlib.sha256(raw).hexdigest()!=receipt['source_sha256']: return True
        from .production import load_finite_json, _execution_valid, TOOL_SOURCES, TOOL_RESOURCES
        source=load_finite_json(raw)
        # Approved input/source integrity governs registered media currentness;
        # latest-request authorization is checked only when beginning/importing.
        if receipt['role']=='premise':
            for ref in source['evidence'].values():
                helper=versions.get(ref['version_id'])
                if not helper: return True
                execution=helper.get('metadata',{}).get('youtube_execution')
                if not _execution_valid(execution): return True
                skill,script=TOOL_SOURCES[execution['tool_name']]; folder=ROOT/'.agents/skills'/skill
                if hashlib.sha256((folder/'SKILL.md').read_bytes()).hexdigest()!=execution['skill_sha256'] or hashlib.sha256((folder/script).read_bytes()).hexdigest()!=execution['script_sha256']: return True
                if any(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=execution['resource_hashes'][name] for name in TOOL_RESOURCES[execution['tool_name']]): return True
                for original in execution['input_files']:
                    path=Path(original['path'])
                    if not path.is_file() or path.stat().st_size>C.MAX_JSON or hashlib.sha256(path.read_bytes()).hexdigest()!=original['sha256']: return True
                file=helper['files'][ref['file_index']]; path=(store.root/file['path']).resolve()
                if not path.is_relative_to(store.root/'assets') or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=ref['sha256'] or file['sha256']!=ref['sha256']: return True
        return False
    except (Problem,OSError,KeyError,TypeError,ValueError,IndexError): return True
