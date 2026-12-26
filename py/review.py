"""Independent, version-bound review. Names are locally declared."""
from datetime import datetime, timezone
import hashlib
import json
import unicodedata
import screening
STAGES=('Traceability','Comparability','Interpretation')

def digest(project):
    content={k:project.get(k) for k in ('name','question','query','sources','rows','notes','warnings',
                                        'version','evidence_revision','searches','imports')}
    if project.get('paper_reviews'):
        content['paper_reviews'] = project['paper_reviews']
    return hashlib.sha256(json.dumps(content,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def _text(value,limit):
    if not isinstance(value,str) or len(value)>limit:
        raise ValueError('Check the reviewer and rationale length.')
    val=' '.join(value.split())
    if not val or not any(c.isalnum() for c in val) or any(unicodedata.category(c) in ('Cc','Cf','Cs') for c in val):
        raise ValueError('Provide a visible reviewer name and a reason for the decision.')
    return val

def _name(text):
    return ''.join(c for c in unicodedata.normalize('NFKC',text).casefold() if c.isalnum())

def decide(project,body):
    stage=body.get('stage')
    action=body.get('decision')
    if stage not in STAGES or action not in ('Propose','Approve','Return'):
        raise ValueError('Choose a review stage and decision.')
    reviewer=_text(body.get('reviewer'),100)
    note=_text(body.get('note'),2000)
    rev=digest(project)
    active={}
    for item in project.get('reviews',[]):
        if item.get('digest')==rev:active[item['stage']]=item
    if any(active.get(s,{}).get('decision')!='Approve' for s in STAGES[:STAGES.index(stage)]):
        raise ValueError('Complete the preceding stage first.')
    last=active.get(stage,{})
    if last.get('decision')=='Approve':
        raise ValueError('This snapshot has already passed that stage.')
    if action=='Propose':
        if last.get('decision')=='Propose':raise ValueError('A proposal is already open.')
        papers=screening.assess(project['rows'],project.get('sources',[]),project.get('paper_reviews'))
        unresolved={rid for s in papers if s['decision']=='Hold' for rid in s['ids']}
        if any(r['id'] in unresolved and r['status']!='Excluded' for r in project['rows']):
            raise ValueError('Resolve the flagged sources on hold before opening review.')
        held=screening.held(papers)
        if not any(r['status']=='Included' and r['id'] not in held for r in project['rows']):
            raise ValueError('Include at least one eligible measurement before opening review.')
        if any(r['status']=='Pending' and r['id'] not in held for r in project['rows']):
            raise ValueError('Resolve pending measurements before opening review.')
        if stage=='Interpretation' and not any(c.isalnum() for c in project.get('notes') or ''):
            raise ValueError('Save the interpretation in Project notes first.')
    else:
        if last.get('decision')!='Propose':raise ValueError('Open a proposal first.')
        if _name(last['reviewer'])==_name(reviewer):
            raise ValueError('The second reviewer must differ from the proposer.')
    return dict(stage=stage,decision=action,reviewer=reviewer,note=note,digest=rev,
                time=datetime.now(timezone.utc).isoformat(timespec='seconds'))

