"""Project storage, revision checks and asynchronous public literature retrieval."""
from contextlib import closing
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
from urllib.parse import urlsplit

import pipeline
import screening

VERSION = '2.1.1'
SCREENED_VERSIONS = ('2.1.0', VERSION)
READABLE_VERSIONS = ('2.0.0', '2.0.1', *SCREENED_VERSIONS)
MAX_ROWS = 12000
MAX_SOURCES = 3000
MAX_PROJECT = 48 * 1024 * 1024
ACCESS = ('Open full text', 'Abstract only', 'Metadata only')
URL_HOSTS = {'europepmc.org', 'pubmed.ncbi.nlm.nih.gov', 'doi.org', 'pmc.ncbi.nlm.nih.gov'}
FIELDS = 'doi title year locator label product scale metric value unit basis note status'.split()
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}')
IDLE = 'Select a project or start a new one.'


class StaleSnapshot(ValueError):
    """A previous project version must not replace the current selection."""


class Cancelled(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def dump(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def text(value, limit, label, *, required=False):
    if not isinstance(value, str):
        raise ValueError(label + ' must be text.')
    value = value.strip()
    if len(value) > limit or any((unicodedata.category(c) in ('Cs', 'Cc') and c not in '\r\n\t')
                                 or c in '\ufffe\uffff' for c in value):
        raise ValueError(f'Check {label}. Use up to {limit:,} characters without control codes.')
    if required and not any(not c.isspace() and unicodedata.category(c)[0] not in 'CM'
                            and c != '\u2800' for c in value):
        raise ValueError('Enter ' + label.lower() + '.')
    return value


def identifier(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError('Check the project record identifiers.')
    return value


def flag(body, key):
    value = body.get(key, False)
    if type(value) is not bool:
        raise ValueError('Use a Boolean for ' + key + '.')
    return value


def checked_array(value, limit):
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError('Missing list or too many items in project.')
    return value


def new_project(name, question):
    return dict(id=secrets.token_hex(12), version=VERSION, name=name, question=question,
                revision=0, evidence_revision=0, created=now(), updated='', query='', notes='', sources=[],
                rows=[], warnings=[], events=[], reviews=[], imports=[], searches=[], retrieval={}, paper_reviews={})


def source_record(s):
    if not isinstance(s, dict):
        raise ValueError('Invalid publication entry.')
    limits = dict(id=96, title=2000, doi=1000, year=4, url=2000, access=80, provider=100,
                  excerpt=2000, locator=2000, license=200, pmid=80, pmcid=80)
    out = {k: text(s.get(k, ''), n, k) for k, n in limits.items()}
    if 'notice' in s:
        out['notice'] = text(s['notice'], 400, 'Publication notice')
    identifier(out['id'])
    if out['access'] not in ACCESS or not out['title']:
        raise ValueError('Missing source title or source access category.')
    if out['doi']:
        doi = re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)', '', out['doi'], flags=re.I)
        if not re.fullmatch(r'10\.[0-9]{4,9}/[^\s<>"?#\\]+', doi):
            raise ValueError('Invalid publication DOI.')
        out['doi'] = doi.lower()
    if out['url']:
        u = urlsplit(out['url'])
        if (u.scheme != 'https' or u.netloc.lower() not in URL_HOSTS
                or re.search(r'[\s\\<>"\x00-\x1f]', out['url'])):
            raise ValueError('Use only verified public index or DOI links in a project.')
    if out['year'] and not re.fullmatch('[1-9][0-9]{3}', out['year']):
        raise ValueError('Invalid publication year.')
    return out


def retrieval_info(result):
    if not isinstance(result, dict):
        raise ValueError('Invalid search history.')
    out = {}
    if 'warnings' in result:
        out['warnings'] = [text(m, 4000, 'Warning') for m in checked_array(result['warnings'], 5000)]
    for key in ('matches', 'screened', 'retrieved'):
        if key in result:
            value = result[key]
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError('Invalid retrieval count.')
            out[key] = value
    for key in ('searched_at', 'index', 'strategy', 'question', 'query'):
        if key in result:
            out[key] = text(result[key], 6000, key)
    return out


def normalize(row):
    if not isinstance(row, dict):
        raise ValueError('Invalid measurement.')
    if row.get('status') not in ('Pending', 'Included', 'Excluded'):
        raise ValueError('Choose Pending, Included or Excluded for each measurement.')
    checked = pipeline.normalize(dict(row))
    identifier(checked['id'])
    return checked


def restore_row(row, source_ids, *, original=False):
    if not isinstance(row, dict):
        raise ValueError('Invalid project row.')
    out = {k: row.get(k, '') for k in FIELDS}
    out.update(id=identifier(row.get('id')), source=row.get('source'), source_id=row.get('source_id', ''))
    if out['source'] not in (*ACCESS, 'Imported', 'Manual'):
        raise ValueError('Unknown measurement source.')
    if not all(isinstance(v, str) for v in out.values()):
        raise ValueError('Project measurement fields must be text.')
    if out['source'] in ACCESS:
        if out['source_id'] not in source_ids:
            raise ValueError('A measurement is missing its source document.')
    elif out['source_id']:
        raise ValueError('Unexpected source reference in local data.')
    for key in ('batch_id', 'original_id'):
        if row.get(key):
            out[key] = identifier(row[key])
    meta = row.get('metadata', {})
    if not isinstance(meta, dict):
        raise ValueError('Invalid record metadata.')
    if meta:
        out['metadata'] = {text(k, 2000, 'Column', required=True): text(v, 10000, 'Cell')
                           for k, v in meta.items()}
        if len(out['metadata']) != len(meta):
            raise ValueError('Duplicate additional column names after trimming.')
    if not original and row.get('original') is not None:
        prior = restore_row(row['original'], source_ids, original=True)
        if any(out[k] != prior[k] for k in ('id', 'source_id', 'source')):
            raise ValueError('Original measurement has a different identity.')
        out['original'] = prior
    return normalize(out)


def reconcile_citation(row, source, *, keep_original=True):
    """Fill only missing citation fields, preserving the first extraction."""
    linked_doi = source.get('doi')
    identifiers = (row.get('doi'), (row.get('original') or {}).get('doi'))
    if linked_doi and any(k and k.lower() != linked_doi.lower() for k in identifiers):
        raise ValueError('The measurement DOI disagrees with its linked publication.')
    updates = {key: source[key] for key in ('doi', 'title', 'year')
               if source.get(key) and not row.get(key)}
    if updates:
        if keep_original and 'original' not in row:
            row['original'] = row.copy()
        row.update(updates)


PAPER_ID = re.compile(r'[a-f0-9]{64}')
MAX_PAPERS = MAX_ROWS + MAX_SOURCES


def paper_key(value):
    if not isinstance(value, str) or not PAPER_ID.fullmatch(value):
        raise ValueError('Check the paper identifier.')
    return value


def paper_note(value):
    note = text(value, 1000, 'Reason for concern')
    if note and not any(c.isalnum() for c in note):
        raise ValueError('Describe the concern in words.')
    return note


def assess_project(project):
    return screening.assess(project['rows'], project['sources'], project.get('paper_reviews'))


def restore_paper_reviews(data, p):
    """Restore screening choices separately from independent review approvals."""
    saved = data.get('paper_reviews', {})
    if not isinstance(saved, dict) or len(saved) > MAX_PAPERS:
        raise ValueError('Invalid paper decisions.')
    if saved and data['version'] not in SCREENED_VERSIONS:
        raise ValueError('This project version predates paper screening.')
    # In-place upgrades may pass the same object as the source and target.
    # Keep a separate reference to the saved choices until all are validated.
    p['paper_reviews'] = {}
    for key, review in saved.items():
        if (not isinstance(review, dict) or set(review) != {'decision', 'signature', 'note'}
                or review['decision'] not in ('Include', 'Exclude', 'Hold')):
            raise ValueError('Invalid paper decision.')
        p['paper_reviews'][paper_key(key)] = dict(
            decision=review['decision'], signature=paper_key(review['signature']), note=paper_note(review['note']))
    if saved:
        papers = {s['key']: s for s in assess_project(p)}
        for key, review in p['paper_reviews'].items():
            if key not in papers or not papers[key]['reasons']:
                raise ValueError('Paper decision has no matching concern. Check the project file.')
            if review['signature'] != papers[key]['signature']:
                # Revised evidence or screening signals need a fresh decision.
                review['decision'] = 'Hold'


def update_concern(p, body, papers):
    key = paper_key(body.get('key'))
    paper = next((s for s in papers if s['key'] == key), None)
    if not paper:
        raise ValueError('Choose a paper from this project.')
    note = paper_note(body.get('note'))
    if note == paper['note']:
        raise ValueError('No change to the reason for concern.')
    decisions = p['paper_reviews']
    if note:
        decisions[key] = dict(note=note, decision='Hold', signature=paper['signature'])
    else:
        decisions.pop(key, None)
    current = next(s for s in assess_project(p) if s['key'] == key)
    if current['reasons']:
        # A deleted manual note does not remove a separate automatic concern.
        decisions[key] = dict(note=note, decision='Hold', signature=current['signature'])
    action = 'Concern removed' if not note else ('Concern updated' if paper['note'] else 'Concern reported')
    caption = (paper['doi'] or paper['title'] or paper['source_id'] or key)[:240]
    return action, f"{caption} · {note or paper['note']}"


def apply_choices(p, body, papers):
    selected = checked_array(body.get('include'), MAX_PAPERS)
    promote = flag(body, 'promote')
    chosen = {paper_key(key) for key in selected}
    flagged = {s['key']: s for s in papers if s['reasons']}
    if not flagged:
        raise ValueError('There are no flagged papers in this project.')
    if len(chosen) != len(selected) or not chosen <= flagged.keys():
        raise ValueError('Select each flagged paper at most once. Refresh the screening table.')
    decisions = {}
    promote_ids = set()
    changes = []
    for key, paper in flagged.items():
        take = key in chosen
        choice = 'Include' if take else 'Exclude'
        decisions[key] = dict(note=paper['note'], decision=choice, signature=paper['signature'])
        if take and promote:
            promote_ids.update(paper['ids'])
        if paper['decision'] != choice or paper['changed']:
            caption = paper['doi'] or paper['source_id'] or paper['title'] or key
            changes.append(f'{choice} {caption[:160]}')
    promoted = 0
    if promote_ids:
        for row in p['rows']:
            if row['id'] in promote_ids and row['status'] == 'Pending':
                if 'original' not in row:
                    row['original'] = row.copy()
                row['status'] = 'Included'
                promoted += 1
    if decisions == p['paper_reviews'] and not promoted:
        return None
    p['paper_reviews'] = decisions
    summary = (f'{len(chosen)} papers selected · {len(flagged) - len(chosen)} excluded · '
               f'{promoted} pending measurements included')
    # Event text remains bounded even for a large batch. Complete current
    # decisions remain in the project map and the exported screening table.
    for i, change in enumerate(changes):
        if len(summary) + len(change) > 3900:
            summary += f' · {len(changes) - i} more changes'
            break
        summary += ' · ' + change
    return 'Paper screening saved', summary


def reconcile_reviews(p, earlier):
    """Keep manual concerns attached to records as citation identities change.

    A source can acquire a DOI on a later search. Imported measurements might
    then join it or separate when a user corrects an identifier. Only the note
    follows moved measurements. An inclusion never transfers to another group.
    """
    saved = p['paper_reviews']
    if not saved:
        return
    old_notes = {rid: paper['note'] for paper in earlier if paper['note'] for rid in paper['ids']}
    previous = {rid: saved[paper['key']] for paper in earlier if paper['key'] in saved for rid in paper['ids']}
    records = {}
    for paper in assess_project(p):
        key = paper['key']
        notes = dict.fromkeys([paper['note']] if paper['note'] else [])
        notes.update(dict.fromkeys(old_notes[rid] for rid in paper['ids'] if rid in old_notes))
        if len(notes) > 1:
            # Merging and splitting the same citations repeatedly must not
            # accumulate another copy of every earlier concern on each edit.
            notes = dict.fromkeys(line for entry in notes for line in entry.splitlines())
        note = '\n'.join(notes)
        if len(note) > 1000:
            raise ValueError('Several flagged papers would merge. Shorten their combined reasons to 1,000 characters first.')
        if key in saved and paper['reasons'] and note == paper['note']:
            entry = saved[key]
            if entry['signature'] != paper['signature']:
                entry = dict(entry, decision='Hold')
            records[key] = entry
        elif any(rid in previous for rid in paper['ids']):
            origin = next(previous[rid] for rid in paper['ids'] if rid in previous)
            records[key] = dict(note=note, decision='Hold', signature=origin['signature'])
    p['paper_reviews'] = records


def restore(data):
    """Treat archives as untrusted input. Recompute analytics and discard approvals."""
    if not isinstance(data, dict) or data.get('version') not in READABLE_VERSIONS:
        raise ValueError('Choose a project.json exported by MICP Atlas ' + ', '.join(READABLE_VERSIONS) + '.')
    p = new_project(text(data.get('name'), 200, 'Project name', required=True),
                    text(data.get('question', ''), 1000, 'Research question'))
    p['query'] = text(data.get('query', ''), 6000, 'Search query')
    p['notes'] = text(data.get('notes', ''), 20000, 'Project notes')
    p['warnings'] = [text(t, 4000, 'Warning') for t in checked_array(data.get('warnings', []), 5000)]
    p['sources'] = [source_record(s) for s in checked_array(data.get('sources'), MAX_SOURCES)]
    ids = {s['id'] for s in p['sources']}
    if len({s.casefold() for s in ids}) != len(p['sources']):
        raise ValueError('Duplicate publication identifiers in project.')
    p['rows'] = [restore_row(r, ids) for r in checked_array(data.get('rows'), MAX_ROWS)]
    if len({r['id'].casefold() for r in p['rows']}) != len(p['rows']):
        raise ValueError('Duplicate measurement identifiers in project.')
    linked = {s['id']: s for s in p['sources']}
    for row in p['rows']:
        if row['source_id']:
            reconcile_citation(row, linked[row['source_id']])
    restore_paper_reviews(data, p)
    p['retrieval'] = retrieval_info(data.get('retrieval', {}))
    p['searches'] = [retrieval_info(s) for s in checked_array(data.get('searches', []), 10000)]
    for item in checked_array(data.get('imports', []), MAX_ROWS):
        if not isinstance(item, dict) or not re.fullmatch('[0-9a-f]{64}', str(item.get('sha256'))) \
                or type(item.get('count')) is not int or not 1 <= item['count'] <= MAX_ROWS:
            raise ValueError('Invalid import history.')
        p['imports'].append(dict(batch_id=identifier(item.get('batch_id')), count=item['count'],
                                 time=text(item.get('time'), 80, 'Time'),
                                 name=text(item.get('name'), 200, 'File name'),
                                 sha256=item['sha256']))
    if p['imports']:
        counts = {}
        for row in p['rows']:
            if row['source'] == 'Imported':
                batch = row.get('batch_id')
                counts[batch] = counts.get(batch, 0) + 1
        expected = {item['batch_id']: item['count'] for item in p['imports']}
        if len(expected) != len(p['imports']) or counts != expected:
            raise ValueError('Imported measurement counts disagree with their batches.')
    # Never treat decisions contained in an uploaded file as active. Preserve
    # their supporting text separately through subsequent exports and restores.
    old = checked_array(data.get('review_history', []), 100000)
    prior = checked_array(data.get('reviews', []), 100000)
    for entry in checked_array(old + prior, 100000):
        if not isinstance(entry, dict):
            raise ValueError('Invalid project review history.')
        detached = {k: text(entry.get(k, ''), n, k) for k, n in
                    (('stage', 80), ('decision', 80), ('reviewer', 100), ('note', 2000),
                     ('time', 80), ('digest', 64))}
        p.setdefault('review_history', []).append(detached)
    # Imported events remain a separate untrusted transcript for provenance.
    previous = checked_array(data.get('history', []), 100000)
    current = checked_array(data.get('events', []), 100000)
    for e in checked_array(previous + current, 100000):
        if not isinstance(e, dict):
            raise ValueError('Invalid project history.')
        p.setdefault('history', []).append({k: text(e.get(k, ''), 4000, k)
                                            for k in ('time', 'action', 'detail')})
    return p


def unique_id(used, wanted, prefix, cursor, reserved=()):
    if wanted and wanted.casefold() not in used:
        key = identifier(wanted)
    else:
        while True:
            cursor[0] += 1
            key = prefix + str(cursor[0])
            if key.casefold() not in used and key.casefold() not in reserved:
                break
    used.add(key.casefold())
    return key


def csv_append(p, rows, csv_text, filename):
    if not rows or len(p['rows']) + len(rows) > MAX_ROWS:
        raise ValueError(f'Include at least one record and stay within {MAX_ROWS:,} per project.')
    checksum = sha256(csv_text.encode('utf-8')).hexdigest()
    if any(item['sha256'] == checksum for item in p['imports']):
        raise ValueError('This file is already in the project. Choose a different file or start a new project.')
    batch = 'CSV-' + checksum[:16]
    used = {r['id'].casefold() for r in p['rows']}
    reserved = {r['id'].casefold() for r in rows}
    renamed = 0
    cursor = [0]
    for row in rows:
        key = unique_id(used, row['id'], 'I', cursor, reserved)
        if row['id'] != key:
            row['original_id'] = row['id']
            renamed += 1
        row.update(id=key, source='Imported', source_id='', batch_id=batch)
        p['rows'].append(row)
    p['imports'].append(dict(batch_id=batch, time=now(), name=filename,
                             count=len(rows), sha256=checksum))
    return renamed


def source_keys(s):
    if s.get('doi'):
        yield 'doi', s['doi'].casefold()
    for key in ('pmcid', 'pmid'):
        if s.get(key):
            yield key, s[key].casefold()
    if s.get('title') and s.get('year'):
        yield 'citation', ' '.join(s['title'].casefold().split()), s['year']


def matching_source(incoming, existing):
    # Title and year are weak identifiers. Use them only for a unique match
    # with no contradicting DOI, PMID or PMCID. A prior collision must never
    # redirect a later result to the last source with a matching title.
    for key in source_keys(incoming):
        matches = [s for s in existing.get(key, {}).values() if
                   not any(incoming.get(k) and s.get(k) and
                           incoming[k].casefold() != s[k].casefold()
                           for k in ('doi', 'pmid', 'pmcid'))]
        if len(matches) == 1:
            return matches[0]
    return None


def candidate_key(row):
    r = row.get('original', row)
    # XML providers may render the same printed quantity with different
    # decimal exponents. Preserve the earliest text and its review history.
    return (r['source_id'], r.get('locator', ''), r['metric'], r.get('label', ''),
            Decimal(r['value']), r['unit'])


def combine(p, question, result):
    if not isinstance(result, dict):
        raise ValueError('The literature service returned an invalid response.')
    p['warnings'] = [text(t, 4000, 'Warning') for t in checked_array(result.get('warnings', []), 5000)]
    p['query'] = text(result.get('query', ''), 6000, 'Search query')
    p['retrieval'] = retrieval_info(result)
    p['retrieval']['question'] = question
    p['searches'].append(p['retrieval'])
    used_sources = {s['id'].casefold() for s in p['sources']}
    used_rows = {r['id'].casefold() for r in p['rows']}
    existing = {}
    for s in p['sources']:
        for key in source_keys(s):
            existing.setdefault(key, {})[s['id']] = s
    seen = {candidate_key(r) for r in p['rows'] if r.get('source_id')}
    mapping = {}
    start = len(p['sources']), len(p['rows'])
    cursor = [0]
    for raw in checked_array(result.get('sources'), MAX_SOURCES):
        s = source_record(raw)
        previous_id = s['id']
        if previous_id in mapping:
            raise ValueError('The search returned duplicate publication IDs.')
        match = matching_source(s, existing)
        if match:
            s['id'] = match['id']
            richer = ACCESS.index(s['access']) < ACCESS.index(match['access'])
            match.update({k: v for k, v in s.items() if v and
                          (not match.get(k) or richer and k in
                           ('access', 'excerpt', 'locator', 'license', 'url', 'provider'))})
            if s.get('notice') and 'marks this record as retracted' not in match.get('notice', ''):
                # A later generic notice must not erase an explicit retraction.
                match['notice'] = s['notice']
            s = match
        else:
            s['id'] = unique_id(used_sources, previous_id, 'S', cursor)
            p['sources'].append(s)
        mapping[previous_id] = s
        for key in source_keys(s):
            existing.setdefault(key, {})[s['id']] = s
    linked = {s['id']: s for s in p['sources']}
    for existing_row in p['rows']:
        if existing_row.get('source_id'):
            reconcile_citation(existing_row, linked[existing_row['source_id']])
    cursor = [0]
    skipped = 0
    # Some provider warnings refer to their temporary search IDs. Resolve
    # those labels to the persistent IDs for this project, including appends.
    def relabel(match):
        key = match.group()
        return mapping[key]['id'] if key in mapping else key
    p['warnings'] = [re.sub(r'\bS[0-9]+\b', relabel, m) for m in p['warnings']]
    for raw in checked_array(result.get('rows'), MAX_ROWS):
        if not isinstance(raw, dict) or raw.get('source_id') not in mapping:
            raise ValueError('The search returned a measurement without a source.')
        source = mapping[raw['source_id']]
        row = dict(raw, source_id=source['id'], status='Pending')
        # A temporary result number and text location cannot identify a shared
        # specimen. In particular the same paper can move between search ranks.
        if row.get('label') == str(raw['source_id']) + ' · ' + str(row.get('locator', '')):
            row['label'] = ''
        if row.get('source') not in ACCESS:
            row['source'] = source['access']
        row['id'] = unique_id(used_rows, row.get('id'), 'L', cursor)
        try:
            row = normalize(row)
            reconcile_citation(row, source, keep_original=False)
        except ValueError:
            skipped += 1
            continue
        key = candidate_key(row)
        if key not in seen:
            seen.add(key)
            p['rows'].append(row)
    if skipped:
        p['warnings'].append(f'{skipped} candidate values did not pass structural checks. Inspect the sources manually.')
    p['retrieval']['warnings'] = list(p['warnings'])
    if len(p['rows']) > MAX_ROWS or len(p['sources']) > MAX_SOURCES:
        raise ValueError('Project capacity reached. Start a separate search in a new project.')
    return len(p['sources']) - start[0], len(p['rows']) - start[1]


def edit_measurement(p, payload):
    if not isinstance(payload, dict):
        raise ValueError('Choose a measurement.')
    key = payload.get('id', '')
    if key:
        identifier(key)
        i = next((i for i, r in enumerate(p['rows']) if r['id'] == key), None)
        if i is None:
            raise ValueError('Measurement unavailable. Refresh the project first.')
        previous = p['rows'][i]
        if payload.get('source_id', previous['source_id']) != previous['source_id']:
            raise ValueError('To use another source, add a separate measurement.')
        r = dict(previous)
        if 'original' not in r:
            r['original'] = previous.copy()
    else:
        if len(p['rows']) >= MAX_ROWS:
            raise ValueError('Measurement limit reached. Start a new project.')
        i = None
        source_id = payload.get('source_id', '')
        r = dict(id=unique_id({x['id'].casefold() for x in p['rows']}, '', 'M', [0]),
                 source_id='', source='Manual', status='Included')
        if source_id:
            source = next((s for s in p['sources'] if s['id'] == source_id), None)
            if source is None:
                raise ValueError('Choose a publication from this project.')
            r.update(source_id=source['id'], source=source['access'])
            for field in ('doi', 'title', 'year'):
                r[field] = source.get(field, '')
    for field in FIELDS:
        if field in payload:
            r[field] = payload[field]
    if i is None and r['source_id']:
        for field in ('title', 'doi', 'year'):
            if not r.get(field):
                r[field] = source.get(field, '')
    r = normalize(r)
    if r['source_id']:
        s = next(x for x in p['sources'] if x['id'] == r['source_id'])
        reconcile_citation(r, s, keep_original=False)
    if i is None:
        p['rows'].append(r)
        return 'Measurement added', r['id'] + ' · ' + r['status']
    p['rows'][i] = r
    changed = [f for f in FIELDS if r.get(f) != previous.get(f)]
    if not changed:
        raise ValueError('No measurement fields changed.')
    return 'Measurement reviewed', r['id'] + ' · ' + r['status'] + ' · ' + ', '.join(changed)


def digest(project):
    if project is None:
        return ''
    import review
    return review.digest(project)


def persist_file(path, content):
    """Write a new file without replacing user exports."""
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_name(path.name + '.' + secrets.token_hex(6) + '.tmp')
    try:
        with tmp.open('xb') as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        if path.exists():
            raise FileExistsError(path)
        if os.name == 'nt':
            os.rename(tmp, path)
        else:
            os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


class Workspace:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.lock = threading.RLock()
        self.last = time.monotonic()
        self.token = secrets.token_urlsafe(24)
        self.closing = False
        self._worker = None
        self.job = None
        self.p = self.analysis = None
        self._counts = {}
        self.signature = self.review_digest = self.warning = ''
        self.file = self.folder / 'projects-v2' / 'atlas.sqlite3'
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.file)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS active(k INTEGER PRIMARY KEY, id TEXT NOT NULL);
                INSERT OR IGNORE INTO active VALUES(1, '');
                CREATE TABLE IF NOT EXISTS project(
                  id TEXT PRIMARY KEY, name TEXT NOT NULL, question TEXT NOT NULL,
                  created TEXT NOT NULL, updated TEXT NOT NULL, revision INTEGER NOT NULL,
                  rows INTEGER NOT NULL, sources INTEGER NOT NULL, included INTEGER NOT NULL,
                  checksum TEXT NOT NULL, body BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS previous(id TEXT PRIMARY KEY,
                  revision INTEGER NOT NULL, checksum TEXT NOT NULL, body BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS upload(sha256 TEXT PRIMARY KEY, contents BLOB NOT NULL);
            """)
            self.active = db.execute('SELECT id FROM active WHERE k=1').fetchone()[0]
            if self.active:
                try:
                    self._install(*self._read(db, self.active))
                except (ValueError, KeyError, TypeError, RecursionError):
                    self.warning = ('The last saved project could not be read. Its files were kept. '
                                    'Choose another project or restore project.json from your export.')

    def _connect(self):
        if not self.file.is_file():
            raise StaleSnapshot('The project database moved. Restore the original file and restart.')
        return sqlite3.connect(self.file, timeout=3)

    def _read(self, db, key):
        result = db.execute('SELECT body,checksum,revision FROM project WHERE id=?', (key,)).fetchone()
        if not result:
            raise ValueError('Project unavailable. Refresh the list or restore the project from its export.')
        raw, signature, revision = result
        if not isinstance(raw, bytes) or sha256(raw).hexdigest() != signature:
            raise ValueError('The project file has changed. The saved version was left untouched.')
        p = json.loads(raw)
        if (not isinstance(p, dict) or p.get('id') != key or type(p.get('revision')) is not int
                or p['revision'] != revision or p.get('version') not in READABLE_VERSIONS):
            raise ValueError('Check the saved project version.')
        for key_name in ('rows', 'sources', 'events', 'reviews'):
            if not isinstance(p.get(key_name), list) or not all(isinstance(x, dict) for x in p[key_name]):
                raise ValueError('Check the saved project records.')
        if any(not isinstance(e.get(k), str) for e in p['events'] for k in ('time', 'action', 'detail')):
            raise ValueError('Check the saved activity log.')
        # Upgrade in memory. The original file and its checksum remain intact
        # until the first successful save archives the preceding snapshot.
        if p['version'] != VERSION:
            p['evidence_revision'] = p['revision']
            linked = {s['id']: s for s in p['sources']}
            # Recompute the canonical numbers used by both the browser and
            # the analysis before comparing saved and current source signals.
            p['rows'] = [restore_row(row, linked) for row in p['rows']]
            for row in p['rows']:
                if row.get('source_id'):
                    reconcile_citation(row, linked[row['source_id']])
        restore_paper_reviews(p, p)
        p['version'] = VERSION
        return p, signature, pipeline.analyze(p['rows'], p['sources'], p.get('paper_reviews')), digest(p)

    def _install(self, p, signature, analysis, review_digest):
        self.p = p
        self.active = p['id'] if p else ''
        self.signature = signature
        self.analysis = analysis
        if p:
            self._counts[p['id']] = (signature, analysis['included'])
        self.review_digest = review_digest
        self.warning = ''
        self.job = None
        if p and p['events']:
            event = p['events'][-1]
            if event['action'] == 'Search started':
                self.job = dict(status='cancelled', project=p['id'],
                                message='The previous search stopped. Search again to retrieve sources.')
            else:
                status = {'Search failed': 'failed', 'Search cancelled': 'cancelled',
                          'Search completed': 'complete'}.get(event['action'])
                if status:
                    self.job = dict(status=status, project=p['id'], message=event['detail'])

    def _require_current(self, request, *, required=True):
        if self.closing:
            raise StaleSnapshot('The workbench is closing. Reopen it to continue.')
        key = self.p['id'] if self.p else ''
        revision = self.p['revision'] if self.p else 0
        if request.get('project') != key or type(request.get('revision')) is not int \
                or request['revision'] != revision:
            raise StaleSnapshot('Your project changed in another window. Refresh before continuing.')
        if required and self.p is None:
            raise ValueError(IDLE)

    def _require_disk(self, db):
        selection = db.execute('SELECT id FROM active WHERE k=1').fetchone()
        if not selection or self.active != selection[0]:
            raise StaleSnapshot('Project selection changed outside this session. Restart before continuing.')
        if self.p:
            saved = db.execute('SELECT revision,checksum,body FROM project WHERE id=?', (self.active,)).fetchone()
            if not saved or not isinstance(saved[2], bytes) or saved[:2] != (self.p['revision'], self.signature) \
                    or sha256(saved[2]).hexdigest() != self.signature:
                raise StaleSnapshot('The project changed on disk. Restart before continuing.')

    def _projects(self, db):
        db.row_factory = sqlite3.Row
        entries = db.execute('SELECT id,name,question,created,updated,revision,rows,sources,included,checksum '
                             'FROM project ORDER BY updated DESC, rowid DESC')
        result = []
        for row in entries:
            item = dict(row)
            key, checksum = item['id'], item.pop('checksum')
            # Old databases store row decisions only. Correct their counts
            # in memory without rewriting an unopened project's contents.
            cached = self._counts.get(key)
            if not cached or cached[0] != checksum:
                body = db.execute('SELECT body FROM project WHERE id=?', (key,)).fetchone()[0]
                count = None
                if isinstance(body, bytes) and sha256(body).hexdigest() == checksum:
                    try:
                        version = json.loads(body)['version']
                        if version == VERSION:
                            count = item['included']
                        elif version in READABLE_VERSIONS:
                            count = self._read(db, key)[2]['included']
                    except (ValueError, KeyError, TypeError, RecursionError):
                        pass
                self._counts[key] = (checksum, count)
            item['included'] = self._counts[key][1]
            result.append(item)
        return result

    def current(self):
        # Installed values are immutable. Each commit replaces them rather than
        # mutating an object that may still be streaming to another browser.
        # A second process can change the active project independently of
        # this lock. Refuse a stale snapshot even for refreshes and no-op edits.
        with self.lock, closing(self._connect()) as db, db:
            db.execute('BEGIN')
            self._require_disk(db)
            return dict(version=VERSION, project=self.p, analysis=self.analysis, projects=self._projects(db),
                        job=self.job, warning=self.warning, review_digest=self.review_digest)

    def alive(self):
        with self.lock:
            with closing(self._connect()) as db, db:
                db.execute('BEGIN')
                self._require_disk(db)
            return dict(ok=not self.closing, version=VERSION,
                        project=self.p['id'] if self.p else '', revision=self.p['revision'] if self.p else 0,
                        job=self.job)

    def _switch(self, key):
        with closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._require_disk(db)
            next_state = self._read(db, identifier(key)) if key != '' else (None, '', None, '')
            db.execute('UPDATE active SET id=? WHERE k=1', (key,))
        self._install(*next_state)

    def _commit(self, p, action, detail, *, upload=None):
        p['updated'] = now()
        p['events'].append(dict(time=p['updated'], action=action, detail=detail))
        p['revision'] += 1
        if action not in ('Review decision', 'Search started', 'Search failed', 'Search cancelled'):
            p['evidence_revision'] = p['revision']
        if (p['revision'] > 1 and p.get('paper_reviews')
                and action in ('Search completed', 'Measurements imported', 'Measurement added', 'Measurement reviewed')):
            reconcile_reviews(p, self.analysis['screening'])
        raw = dump(p).encode('utf8')
        if len(raw) > MAX_PROJECT:
            raise ValueError('Project exceeds 48 MB. Start a new one to keep existing records intact.')
        signature = sha256(raw).hexdigest()
        analysis = pipeline.analyze(p['rows'], p['sources'], p.get('paper_reviews'))
        review_digest = digest(p)
        fields = (p['id'], p['name'], p['question'], p['created'], p['updated'], p['revision'],
                  len(p['rows']), len(p['sources']), analysis['included'],
                  signature, raw)
        with closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            self._require_disk(db)
            if p['revision'] > 1:
                if not self.p or p['id'] != self.p['id'] or p['revision'] != self.p['revision'] + 1:
                    raise StaleSnapshot('The project changed during the operation. Refresh and try again.')
                db.execute('INSERT OR REPLACE INTO previous SELECT id,revision,checksum,body FROM project '
                           'WHERE id=?', (p['id'],))
                db.execute('DELETE FROM project WHERE id=?', (p['id'],))
            db.execute('INSERT INTO project VALUES(?,?,?,?,?,?,?,?,?,?,?)', fields)
            if upload is not None:
                db.execute('INSERT OR IGNORE INTO upload VALUES(?,?)', (sha256(upload).hexdigest(), upload))
            db.execute('UPDATE active SET id=? WHERE k=1', (p['id'],))
        self._install(p, signature, analysis, review_digest)

    def _start_job(self, body):
        question = text(body.get('question'), 1000, 'Research question', required=True)
        if flag(body, 'append'):
            if not self.p:
                raise ValueError(IDLE)
            p = deepcopy(self.p)
        else:
            name = text(body.get('name', ''), 200, 'Project name') or ' '.join(question.split())[:130]
            p = new_project(name, question)
        if not any(c.isalnum() for c in question):
            raise ValueError('Add a research question or search term.')
        self._commit(p, 'Search started', question)
        token = object()
        self._worker = token
        self.job = dict(status='running', message='Searching public literature indexes…', project=p['id'])
        worker = threading.Thread(target=self._search, args=(question, token), daemon=True)
        try:
            worker.start()
        except RuntimeError:
            message = 'Search could not start. Try again.'
            self._end_job('failed', message)
            self._commit(deepcopy(self.p), 'Search failed', message)

    def _end_job(self, status, message):
        self._worker = None
        self.job = dict(status=status, message=message, project=self.active)

    def _search(self, question, token):
        def progress(message):
            with self.lock:
                if self._worker is not token or self.closing:
                    raise Cancelled()
                self.job = dict(status='running', project=self.active, message=str(message)[:600])
                self.last = time.monotonic()
        try:
            import literature
            progress('Contacting public literature indexes…')
            result = literature.search(question, progress=progress)
            with self.lock:
                if self._worker is not token or self.closing:
                    return
                p = deepcopy(self.p)
                if not p['question']:
                    p['question'] = question
                sources, rows = combine(p, question, result)
                message = (f'Added {sources} publication{"s" if sources != 1 else ""} and '
                           f'{rows} candidate value{"s" if rows != 1 else ""}. '
                           'Review candidate values before analysis.')
                if not sources and not rows:
                    message = 'No new publications or candidate values. Try a different wording.'
                self._commit(p, 'Search completed', message)
                self._end_job('complete', message)
        except Cancelled:
            return
        except Exception as exc:
            with self.lock:
                if self._worker is not token or self.closing:
                    return
                if isinstance(exc, (ValueError, RuntimeError)) and str(exc):
                    message = str(exc)[:600]
                elif isinstance(exc, (OSError, sqlite3.Error)):
                    message = 'Search could not finish. Check network access and workspace permissions.'
                else:
                    message = 'The search response could not be processed. Try again or import a file.'
                try:
                    self._commit(deepcopy(self.p), 'Search failed', message)
                except (ValueError, OSError, sqlite3.Error):
                    message += ' No search results were saved. Check the project folder.'
                self._end_job('failed', message)


    def bundle(self, body):
        with self.lock:
            self._require_current(body)
            if self._worker is not None:
                raise StaleSnapshot('Finish or cancel the search before exporting.')
            with closing(self._connect()) as db:
                self._require_disk(db)
            payload = pipeline.bundle(self.p)
            with closing(self._connect()) as db:
                self._require_disk(db)
            return payload

    def update(self, body):
        if not isinstance(body, dict) or not isinstance(body.get('op'), str):
            raise ValueError('Choose an operation.')
        op = body['op']
        with self.lock:
            if op == 'quit':
                if 'project' in body or 'revision' in body:
                    self._require_current(body, required=False)
                self.closing = True
                self._worker = None
                return {'ok': True}
            if op == 'preview':
                rows = pipeline.parse_csv(body.get('csv'))
                return dict(count=len(rows), rows=rows[:5], columns=pipeline.FIELDS,
                            sha256=sha256(body['csv'].encode('utf8')).hexdigest())
            self._require_current(body, required=op not in ('switch', 'create', 'restore', 'search', 'import'))
            if self._worker is not None and op != 'cancel':
                raise StaleSnapshot('A search is running. Let it finish or cancel it before continuing.')
            if op in ('audit', 'compare'):
                with closing(self._connect()) as db, db:
                    db.execute('BEGIN')
                    self._require_disk(db)
            if op == 'cancel':
                if self._worker is None:
                    raise StaleSnapshot('The search already stopped. Refresh the project.')
                message = 'Search cancelled. No results from this request were added.'
                self._commit(deepcopy(self.p), 'Search cancelled', message)
                self._end_job('cancelled', message)
            elif op == 'switch':
                self._switch(body.get('id'))
            elif op == 'create':
                name = text(body.get('name'), 200, 'Project name', required=True)
                question = text(body.get('question', ''), 1000, 'Research question')
                self._commit(new_project(name, question), 'Project created', name)
            elif op == 'restore':
                p = restore(body.get('data'))
                self._commit(p, 'Project restored', 'Restored a separate copy. Previous approvals were not applied.')
            elif op == 'import':
                content = body.get('csv')
                rows = pipeline.parse_csv(content)
                name = text(body.get('name', ''), 200, 'Project name') or 'Imported measurements'
                filename = text(body.get('filename', name), 200, 'File name') or name
                if flag(body, 'new') or not self.p:
                    p = new_project(name, text(body.get('question', ''), 1000, 'Research question'))
                else:
                    p = deepcopy(self.p)
                renamed = csv_append(p, rows, content, filename)
                detail = f'{len(rows)} rows · {filename}'
                if renamed:
                    detail += f' · {renamed} conflicting identifiers reassigned'
                self._commit(p, 'Measurements imported', detail, upload=content.encode('utf8'))
            elif op == 'search':
                self._start_job(body)
            elif op == 'row':
                p = deepcopy(self.p)
                action, detail = edit_measurement(p, body.get('row'))
                self._commit(p, action, detail)
            elif op in ('paper-note', 'paper-decisions'):
                p = deepcopy(self.p)
                papers = self.analysis['screening']
                update = update_concern if op == 'paper-note' else apply_choices
                result = update(p, body, papers)
                if result:
                    self._commit(p, *result)
                else:
                    with closing(self._connect()) as db, db:
                        db.execute('BEGIN')
                        self._require_disk(db)
            elif op == 'notes':
                p = deepcopy(self.p)
                p['notes'] = text(body.get('text', p['notes']), 20000, 'Project notes')
                p['name'] = text(body.get('name', p['name']), 200, 'Project name', required=True)
                p['question'] = text(body.get('question', p['question']), 1000, 'Research question')
                if any(p[k] != self.p[k] for k in ('name', 'question', 'notes')):
                    self._commit(p, 'Project updated', p['name'])
            elif op == 'decision':
                import review
                p = deepcopy(self.p)
                stamp = review.decide(p, body)
                p.setdefault('reviews', []).append(stamp)
                self._commit(p, 'Review decision', ' · '.join(stamp[k] for k in ('stage', 'decision', 'reviewer')))
            elif op == 'compare':
                included = set(self.analysis['included_ids'])
                lookup = {r['id']: r for r in self.p['rows'] if r['id'] in included}
                a, b = identifier(body.get('a')), identifier(body.get('b'))
                if a not in lookup or b not in lookup or a == b:
                    raise ValueError('Choose two different included measurements.')
                return pipeline.compare(lookup[a], lookup[b])
            elif op == 'audit':
                return pipeline.audit(body.get('text'), self.analysis)
            elif op == 'save':
                payload = self.bundle(body)
                path = self.folder / 'exports'
                name = f'Atlas-{self.p["id"]}-r{self.p["revision"]}-{secrets.token_hex(4)}.zip'
                persist_file(path / name, payload)
                return dict(name=name, folder=str(path))
            else:
                raise ValueError('Unknown operation.')
            return self.current()
