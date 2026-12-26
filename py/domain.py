"""A read-only corroboration check. Never contributes a row or a value."""
from functools import lru_cache
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
from pathlib import Path
import re
import unicodedata

INDEX = Path(__file__).resolve().parents[1] / 'config' / 'reference.json'

def canonical(text):
    return ' '.join(unicodedata.normalize('NFKC', str(text or '')).casefold().split())

def topic(question):
    return bool(re.search(r'(?<![a-z0-9_])micp(?![a-z0-9_])|microb\w*[\s-]+induced[\s-]+(?:calcium[\s-]+)?(?:calcite|carbonate)|bio[\s-]?cement|微生物.{0,8}(?:碳酸|方解石)|生物胶结', canonical(question)))

def fingerprint(*parts):
    payload=json.dumps(parts,ensure_ascii=False,separators=(',',':')).encode('utf8')
    return hashlib.sha256(payload).hexdigest()

def keys(row):
    doi=re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)','',canonical(row.get('doi')))
    if not doi:return ()
    m=canonical(row.get('metric'))
    m={'unconfined compressive strength':'ucs','unconfined compression strength':'ucs',
       'unconfined compressive strength (ucs)':'ucs','calcium carbonate content':'carbonate',
       'carbonate content':'carbonate','caco3 content':'carbonate','hydraulic conductivity':'conductivity',
       'global warming potential':'gwp'}.get(m,m)
    unit=unicodedata.normalize('NFKC',row.get('standard') or row.get('unit') or '').replace(' ','').replace('^3','3')
    v=float(row.get('normalized',row.get('value')))
    if not math.isfinite(v):return ()
    # Remove implementation-level floating point noise from conversions.
    value=format(v if v else 0,'.12g')
    return tuple(fingerprint(*k) for k in [(doi,), (doi,m), (doi,m,unit), (doi,m,unit,value)])

def compile_index(rows):
    sets=[set() for _ in range(4)]
    for r in rows:
        for group,key in zip(sets,keys(r)):group.add(key)
    return [sorted(s) for s in sets]

@lru_cache(maxsize=1)
def reference():
    content=json.loads(INDEX.read_text(encoding='utf8'))
    groups=content['index']
    if len(groups)!=4 or content['checksum']!=fingerprint(groups):raise ValueError('Reference index damaged.')
    return tuple(frozenset(group) for group in groups)

def check(row,index):
    flags=[]
    try:k=keys(row)
    except (TypeError,ValueError,OverflowError):k=()
    if not index:
        level='Unavailable'
        detail='The local reference check is unavailable. Inspect the original source.'
    elif not k or k[0] not in index[0]:
        level='Unmatched'
        detail='No local DOI match. Check the source independently.'
    elif k[1] not in index[1]:
        level='Partial'
        detail='DOI recognized. This outcome is outside the local coverage for that source.'
    elif k[2] not in index[2]:
        level='Check'
        detail='Source and outcome recognized. Check the unit and the denominator.'
    elif k[3] not in index[3]:
        level='Check'
        detail='Source, outcome and unit recognized. The value was not found in the local subset. Check scope and rounding.'
    else:
        level='Aligned'
        detail='DOI, outcome, unit and converted value agree with a prior extraction. Verify the material, label and basis in the original.'
    # A conflicting mention may be outside the retained top candidates.
    if row.get('standard')=='MPa' and any('[Pressure unit conflict]' in str(r.get('note','')) for r in (row,row.get('original') or {}) if isinstance(r,dict)):
        level='Check'
        flags.append('Same source reports an identical number with different pressure units. Compare the original table, results and conclusion.')
    if row.get('source')=='Abstract only':flags.append('Only abstract evidence was available for this observation.')
    if not row.get('locator'):flags.append('Add a table, page or other source location.')
    if not row.get('basis'):flags.append('Reporting basis unspecified.')
    if not row.get('scale') or canonical(row.get('scale')) in {'unknown','unspecified'}:flags.append('Scale unspecified. Avoid inferring field performance.')
    if not row.get('product'):flags.append('Material or study context unspecified.')
    metric=canonical(row.get('metric'))
    # Unit symbols are case-sensitive. In particular mPa and MPa are not interchangeable.
    standard=row.get('standard') or row.get('unit') or ''
    from screening import _KNOWN, _metric_kind
    flow=_metric_kind(metric, standard)=='flow'
    expected={
        'ucs':('MPa','stress'), 'unconfined compressive strength':('MPa','stress'),
        'unconfined compression strength':('MPa','stress'),
        'carbonate content':('%','a reported mass or volume fraction')
    }.get(metric)
    if flow:
        if standard in _KNOWN:
            expected=('m/s','length per time')
        else:
            flags.append('This unit is outside the automatic conversion table. Verify its length and time basis.')
    if expected and standard!=expected[0]:
        flags.append('Check the unit for this quantity. The common reporting dimension is '+expected[1]+'.')
        if level!='Unavailable':level='Check'
    if metric in {'gwp','cost','footprint','energy','global warming potential'} and not row.get('basis'):
        flags.append('Check the functional unit, boundary and comparator before comparing impacts.')
    if flow or metric in {'ucs','unconfined compressive strength','carbonate','carbonate content'}:
        try:
            v=float(row.get('normalized',row.get('value')))
            if v<0:flags.append('Check whether the quantity is a change or an absolute measurement.')
            if 'carbonate' in metric and row.get('standard')=='%' and v>100:flags.append('Confirm the percentage denominator.')
        except (ValueError,TypeError):pass
    return dict(level=level,detail=detail,flags=flags)

def checks(rows):
    try:index=reference()
    except (OSError,ValueError,KeyError,TypeError):index=None
    out={r['id']:check(r,index) for r in rows}
    # Same-source reports sometimes attach substantially different unit scales to
    # the very same printed number. Show the discrepancy on each linked record.
    groups={}
    for r in rows:
        source=canonical(r.get('doi')) or r.get('source_id')
        if not source and r.get('title') and r.get('year'):
            source=(canonical(r['title']),r['year'])
        if not source or r.get('standard')!='MPa':continue
        try:
            value=Decimal(str(r['value']))
        except (InvalidOperation,ValueError,KeyError,TypeError):continue
        if not value.is_finite() or value==0:continue
        metric=canonical(r.get('metric'))
        if metric in ('unconfined compressive strength','unconfined compression strength','unconfined compressive strength (ucs)','无侧限抗压强度'):
            metric='ucs'
        groups.setdefault((source,metric,value),[]).append(r)
    for subset in groups.values():
        scales={r['normalized'] for r in subset}
        if len(scales)<2:continue
        units=sorted(set(r['unit'] for r in subset))
        labels=', '.join(u[:36] for u in units[:5])
        for r in subset:
            entry=out[r['id']]
            entry['flags']=[f for f in entry['flags'] if not f.startswith('Same source reports an identical number')]
            entry['flags'].insert(0,'Same source and printed number with different pressure units ('+labels+'). Check the table, text and abstract before including a value.')
            entry['level']='Check'
    return out

