"""Project-local evidence signals. A reason asks for review, never assigns blame."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re
import unicodedata


def _norm(value):
    return ' '.join(unicodedata.normalize('NFKC', str(value or '')).casefold().split())


def _doi(row):
    return re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)', '', str(row.get('doi') or '').strip().lower())


def _hash(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def _identity(row, links):
    if row.get('source_id'):
        return 'source', row['source_id']
    doi = _doi(row)
    if doi:
        candidates = links.get(doi, ())
        if len(candidates) == 1:
            return 'source', candidates[0]
        return 'doi', doi
    title = _norm(row.get('title'))
    if title:
        return 'citation', title, row.get('year') or ''
    return 'record', row['id']


# Match a publication notice label, not ordinary text discussing a notice.
_NOTICE = re.compile(
    r'^(?:[\[(]\s*)?(?:retracted(?:\s+(?:article|paper|publication))?|withdrawal|withdrawn|'
    r'retraction(?:\s+(?:notice|note))?|(?:editorial\s+)?expression of concern|'
    r'(?:(?:author|publisher)\s+)?correction|erratum|corrigendum|撤稿|撤回|关注声明|勘误)'
    r'(?:\s*(?:[\])\-:–—]|$)|\s+(?:to|for)\b)|'
    r'^(?:retraction|withdrawal) of\s*[:\[\u201c"]|'
    r'[\[(](?:retracted|withdrawn|expression of concern|撤稿|撤回)[\])]\s*\.?$')
_QUALIFIER = re.compile(
    r'(?i)(?:\b(?:approx(?:\.|imately)?|about|around|roughly|at (?:least|most)|'
    r'(?:less|lower|more|higher|greater) than|up to|below|above)|'
    r'约(?:为|等于)?|低于|低於|小于|大于|不超过|不少于|[~≈≃∼<>≤≥±]=?)\s*')
_BOUND = re.compile(r'(?i)^(?:at |less |lower |more |higher |greater |up to|below|above|'
                    r'低于|低於|小于|大于|不超过|不少于|[<>≤≥])')
_VALUE = re.compile(
    r'(?P<base>[+-]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+))'
    r'(?:(?:[eE]|\s*[×✕xX·⋅⨯]\s*10\s*\^?)\s*(?P<sign>[+-]?)\s*(?P<exp>\d{1,3}))?')
_SINGLE_POWER = re.compile(r'(?<![\d.])10(?:\s*\^\s*([+-]?)|([-+]))\s*(\d{1,3})(?!\d)')
_FLOW = re.compile(r'(?P<length>cm|mm|m)(?:\s*/\s*s|(?:\s*[·⋅.]\s*|\s+)s\s*\^?\s*-\s*1)')
_RATE = re.compile(
    r'\b(?:injection|grouting|flow|inlet|outlet|pumping)\s+(?:rate|velocity|speed)'
    r'\s*(?:(?:of|was|is|at)\s+)?(?:v\s*)?[=:]?\s*$', re.I)
_TABLE = re.compile(r'(?P<label>.+?) · body row (\d{1,7}) · column (\d{1,7})$')
_METRICS = {}
for _name, _terms in {
    'strength': ('ucs', 'unconfined compressive strength', 'unconfined compression strength',
                 'unconfined compressive strength (ucs)', '无侧限抗压强度'),
    'carbon': ('carbonate', 'carbonate content', 'caco3 content', 'calcium carbonate content', '碳酸钙含量'),
    'porosity': ('porosity', '孔隙率'),
    'flow': ('hydraulic conductivity', 'coefficient of permeability', 'permeability coefficient',
             '水力传导系数', '水力传导度', '渗透系数'),
}.items():
    for _alias in _terms:
        _METRICS[_alias] = _name

_KNOWN = frozenset({'MPa', 'm/s', 'm3', 'mm', '%', 'MJ', 'kg'})
_EXPECTED = {'strength': 'MPa', 'flow': 'm/s', 'carbon': '%', 'porosity': '%'}


def _metric_kind(metric, standard):
    # Conductivity can mean a thermal or electrical property in user data.
    # Intrinsic permeability (area) is also distinct from hydraulic conductivity.
    if metric == 'conductivity' and standard in _KNOWN:
        return 'flow'
    if metric == 'permeability' and standard == 'm/s':
        return 'flow'
    return _METRICS.get(metric)


_MESSAGES = {
    'abstract': 'At least one measurement comes from an abstract. Check the full study and its reporting basis.',
    'metadata': 'Only citation metadata were retrieved for a linked measurement. Verify the stated value in the original.',
    'pressure': 'The same number appears with different pressure units. Compare table headings, text and the abstract.',
    'dimension': 'The unit does not match the expected measurement dimension. Check the indicator and the unit.',
    'case': 'The strength unit uses the symbol mPa. Verify whether the source reports millipascals or megapascals.',
    'sign': 'A negative value is recorded for a nominally nonnegative outcome. Check whether it represents a change.',
    'percent': 'A content or porosity measurement exceeds 100%. Check the denominator and the percentage conversion.',
    'qualifier': 'A qualifier beside this value indicates an estimate, a bound or an uncertainty. Verify it before treating it as an exact result.',
    'bound': 'The cited number is a bound. Check the comparison sign before using it as an exact value.',
    'exponent': 'The stored value matches the exponent of a different number in the cited text. Check the full scientific notation and unit.',
    'rate': 'The cited text labels this value as a rate or velocity. Confirm that it is a measured hydraulic conductivity.',
    'tables': 'A sequence containing at least three distinct values recurs across tables. Check for repeated reporting before counting these values separately.',
    'repeat': 'Repeated values share a sample label, outcome and location. Check whether the same observation was entered twice.',
    'duplicate': 'Different values share a sample label, outcome, unit basis and location. Check for repeated observations or conflicting entries.',
}


def _raw_text(text):
    # Keep a superscript distinct from the adjacent base before NFKC folding.
    text = re.sub(r'(?<=10)(?=[⁰¹²³⁴⁵⁶⁷⁸⁹])', '^', text)
    clean = ' '.join(unicodedata.normalize('NFKC', text).translate(
        str.maketrans('−–﹣', '---')).split())

    def replace(m):
        before = clean[max(0, m.start()-2):m.start()].rstrip()
        if before.endswith(tuple('×✕xX·⋅⨯')):
            return m[0]
        return '1e' + (m[1] if m[1] is not None else m[2]) + m[3]
    return _SINGLE_POWER.sub(replace, clean)


def _nearby_unit(tail, unit):
    tail = tail.lstrip()
    if unit in ('cm/s', 'mm/s', 'm/s'):
        match = _FLOW.match(tail)
        if not match or match['length'] + '/s' != unit:
            return False
        rest = tail[match.end():]
    elif tail.startswith(unit):
        rest = tail[len(unit):]
    else:
        return False
    # Match m/s, never m/s² or m/s per area. A Han character may follow a
    # unit in prose without a separating space.
    return not re.match(r'[a-zA-Z0-9^]|[ ]*(?:/|per\b|[·⋅×])', rest)


def _quantity(m):
    base = m['base'].replace(',', '')
    if len(base) > 96:
        return None
    if m['exp']:
        base += 'e' + m['sign'] + m['exp']
    try:
        return Decimal(base)
    except InvalidOperation:
        return None


def _text_signals(record, flow):
    """Match a qualified or questionable number only in its own printed unit."""
    result = set()
    if not record.get('note') or not record.get('value') or not record.get('unit'):
        return result
    note = _raw_text(record['note'])
    unit = _raw_text(record['unit'])
    value = Decimal(str(record['value']))
    for tag in _QUALIFIER.finditer(note):
        m = _VALUE.match(note, tag.end())
        if m and _quantity(m) == value and _nearby_unit(note[m.end():], unit):
            result.add('bound' if _BOUND.match(tag[0]) else 'qualifier')
    if flow:
        stated = exponent = False
        for m in _VALUE.finditer(note):
            if not _nearby_unit(note[m.end():], unit):
                continue
            if _quantity(m) == value:
                stated = True
                if _RATE.search(note[max(0, m.start()-90):m.start()]):
                    result.add('rate')
            elif m['exp'] and value.copy_abs() == Decimal(m['exp']):
                exponent = True
        if exponent and not stated:
            result.add('exponent')
    return result


def _table_repeats(tables):
    """Compare minimal windows containing at least three different numbers."""
    hits = set()
    for labels in tables.values():
        if len(labels) < 2:
            continue
        seen = {}
        for label, cells in labels.items():
            # Row and column numbers determine the order, not search ranking.
            ordered = sorted(cells)
            counts = defaultdict(int)
            left = 0
            for right, (_, _, value, _) in enumerate(ordered):
                counts[value] += 1
                if len(counts) < 3:
                    continue
                while counts[ordered[left][2]] > 1:
                    counts[ordered[left][2]] -= 1
                    left += 1
                window = ordered[left:right+1]
                numbers = tuple(cell[2] for cell in window)
                ids = {cell[3] for cell in window}
                if numbers in seen:
                    first, previous = seen[numbers]
                    if first != label:
                        hits.update(previous)
                        hits.update(ids)
                    else:
                        previous.update(ids)
                else:
                    seen[numbers] = (label, ids)
                del counts[ordered[left][2]]
                left += 1
    return hits


def _signals(rows, source, doi, links):
    reasons = []
    if source.get('notice'):
        reasons.append('Publication metadata · ' + source['notice'])
    elif any(_NOTICE.search(_norm(r.get('title'))) for r in [source, *rows]):
        reasons.append('The title appears to carry a publication notice. Verify the publisher record and its relevance to these measurements.')

    if doi and len(links[doi]) > 1:
        reasons.append('More than one publication record has this DOI. Check identifiers and possible double counting.')
    if len({_doi(r) for r in [source, *rows] if r.get('doi')}) > 1:
        reasons.append('Different DOIs are linked to this publication. Check which source supports each result.')
    titles = {_norm(r['title']).rstrip(' .。') for r in [source, *rows] if r.get('title')}
    years = {str(r['year']) for r in [source, *rows] if r.get('year')}
    if len(titles) > 1 or len(years) > 1:
        reasons.append('Titles or publication years differ for the same source. Check the citation and article version.')

    findings = defaultdict(set)
    pressures = defaultdict(list)
    samples = defaultdict(list)
    tables = defaultdict(lambda: defaultdict(list))
    for r in rows:
        rid = r['id']
        access = {r.get('source')}
        if r.get('source_id'):
            access.add(source.get('access'))
        if 'Abstract only' in access:
            findings['abstract'].add(rid)
        if 'Metadata only' in access:
            findings['metadata'].add(rid)

        metric = _norm(r['metric'])
        standard = r['standard']
        kind = _metric_kind(metric, standard)
        value = r['normalized']
        original = r.get('original') or {}
        if standard == 'MPa' and any('[Pressure unit conflict]' in (item.get('note') or '') for item in (r, original)):
            findings['pressure'].add(rid)
        signals = _text_signals(r, kind == 'flow')
        if (original and original.get('value') and original.get('unit') == r['unit'] and
                Decimal(str(original['value'])) == Decimal(r['value'])):
            signals.update(_text_signals(original, kind == 'flow'))
        for signal in signals:
            findings[signal].add(rid)
        table = _TABLE.fullmatch(r.get('locator') or '')
        if table:
            from pipeline import _measurement
            exact, _ = _measurement(r['value'], r['unit'])
            label = _norm(table['label'])
            tables[metric, standard][label].append((int(table[2]), int(table[3]), exact, rid))
        if kind:
            if standard in _KNOWN and _EXPECTED[kind] != standard:
                findings['dimension'].add(rid)
            if kind == 'strength' and r['unit'] == 'mPa':
                findings['case'].add(rid)
            if value < 0:
                findings['sign'].add(rid)
            if kind in ('porosity', 'carbon') and standard == '%' and value > 100:
                findings['percent'].add(rid)
        if standard == 'MPa' and value != 0:
            pressures[kind or metric, Decimal(r['value'])].append((rid, value))
        if r.get('label') and r.get('locator'):
            context = tuple(r.get(field, '') for field in ('label', 'product', 'scale', 'basis', 'locator'))
            samples[context, kind or metric, standard].append((rid, value))
    for label, groups in (('pressure', pressures), ('duplicate', samples)):
        for members in groups.values():
            if len({v for _, v in members}) > 1:
                findings[label].update(i for i, _ in members)
            elif label == 'duplicate' and len(members) > 1:
                findings['repeat'].update(i for i, _ in members)
    repeats = _table_repeats(tables)
    if repeats:
        findings['tables'].update(repeats)
    for k, message in _MESSAGES.items():
        ids = sorted(findings.get(k, ()))
        if ids:
            if k == 'tables':
                labels = sorted({_TABLE.fullmatch(r['locator'])['label'] for r in rows if r['id'] in repeats})
                message += ' ' + ', '.join(x[:70] for x in labels[:4])
                if len(labels) > 4:
                    message += f' and {len(labels)-4} more tables'
            suffix = ', '.join(ids[:4])
            if len(ids) > 4:
                suffix += f' and {len(ids) - 4} more'
            reasons.append(message + ' (' + suffix + ')')
    return reasons, {k: sorted(v) for k, v in findings.items()}


def _signature(key, source, rows, reasons, note, flagged_ids):
    def fields(record, names):
        return tuple(str(record.get(k) or '') for k in names.split())
    citation = fields(source, 'id doi title year pmid pmcid access notice')
    evidence = []
    for row in rows:
        current = fields(row, 'id metric value unit source source_id doi title year locator')
        original = fields(row.get('original') or row, 'metric value unit')
        evidence.append((current, original))
    return _hash((key, citation, sorted(evidence), reasons, note, flagged_ids))


def assess(rows, sources, paper_reviews=None):
    """Return stable paper groups, including publications with no measurements."""
    saved = paper_reviews or {}
    groups = {}
    documents = {}
    links = defaultdict(list)
    for s in sources:
        sid = s.get('id')
        if not sid:
            continue
        identity = ('source', sid)
        documents[identity] = s
        groups[identity] = []
        if _doi(s):
            links[_doi(s)].append(sid)
    for row in rows:
        groups.setdefault(_identity(row, links), []).append(row)

    papers = []
    for identity, items in groups.items():
        key = _hash(identity)
        source = documents.get(identity, {})
        prior = saved.get(key) or {}
        note = prior.get('note') or ''
        doi = _doi(source) or next((_doi(r) for r in items if r.get('doi')), '')
        title = source.get('title') or next((r['title'] for r in items if r.get('title')), '')
        sid = identity[1] if identity[0] == 'source' else ''
        title = title or doi or ('Source ' + sid if sid else 'Record ' + items[0]['id'])
        reasons, flagged_ids = _signals(items, source, doi, links)
        if note:
            reasons.append('Reported by user. ' + note)
        if prior and not reasons:
            reasons.append('The earlier review signal no longer appears. Confirm whether this paper should be used.')
        signature = _signature(key, source, items, reasons, note, flagged_ids)
        changed = bool(prior.get('signature') and prior['signature'] != signature)
        decision = 'Clear' if not reasons else 'Hold'
        if reasons and prior.get('signature') == signature and prior.get('decision') in ('Include', 'Exclude'):
            decision = prior['decision']
        papers.append(dict(key=key, title=title, doi=doi, source_id=sid,
                           ids=[r['id'] for r in items], reasons=reasons, note=note,
                           decision=decision, signature=signature, changed=changed))
    return papers


def held(papers):
    """All measurement IDs in held or explicitly excluded papers, regardless of review status."""
    return {rid for p in papers if p['decision'] in ('Hold', 'Exclude') for rid in p['ids']}

