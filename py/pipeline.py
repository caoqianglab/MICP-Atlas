"""Project-only evidence analysis. No network access or bundled observations."""
from collections import defaultdict
import csv
from decimal import Decimal, InvalidOperation, localcontext
import hashlib
import io
from itertools import combinations
import json
import math
import re
from statistics import median, stdev
import unicodedata
import zipfile
from xml.sax.saxutils import escape


MAX_ROWS = 12_000
MAX_CSV = 5_000_000
FIELDS = 'metric value unit label product scale basis doi title year locator note id'.split()
ROW_FIELDS = FIELDS + ['source_id', 'source', 'status', 'normalized', 'standard']
STATUSES = ('Included', 'Pending', 'Excluded')
IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}')
NUMBER = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?')
CONTROL = re.compile(r'[\0-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff\ufffe\uffff]')
INVISIBLE = re.compile(r'[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180e\u200b-\u200f'
                       r'\u202a-\u202e\u2060-\u206f\u2800\u3164\ufeff\uffa0]')
LIMITS = {'id': 96, 'source_id': 96, 'unit': 128, 'value': 96,
          'year': 4, 'doi': 1000, 'note': 4000, 'status': 16}

# Unit namespaces are case sensitive. Unknown units never match a known one
# through approximate string matching. Compound denominators stay intact.
UNITS = {
    'MPa': ('MPa', '1'), 'kPa': ('MPa', '.001'), 'Pa': ('MPa', '.000001'),
    'GPa': ('MPa', '1000'), 'N/mm2': ('MPa', '1'), 'N/mm²': ('MPa', '1'),
    'm/s': ('m/s', '1'), 'cm/s': ('m/s', '.01'), 'mm/s': ('m/s', '.001'),
    'm': ('mm', '1000'), 'cm': ('mm', '10'), 'mm': ('mm', '1'),
    'μm': ('mm', '.001'), 'µm': ('mm', '.001'), 'um': ('mm', '.001'),
    'L': ('m3', '.001'), 'm³': ('m3', '1'), 'm3': ('m3', '1'),
    'fraction': ('%', '100'), '％': ('%', '1'), '%': ('%', '1'),
    'percent': ('%', '1'), 'J': ('MJ', '.000001'), 'kJ': ('MJ', '.001'),
    'MJ': ('MJ', '1'), 'kWh': ('MJ', '3.6'),
    'kg': ('kg', '1'), 'g': ('kg', '.001'), 'mg': ('kg', '.000001'),
}
ALIASES = {
    'id': 'recordid|rowid|编号|序号|记录编号|记录id',
    'metric': 'outcome|indicator|measure|variable|parameter|指标|指标名称|结果指标|测量指标|变量|项目',
    'value': 'measurement|reportedvalue|result|amount|读数|数值|原始值|结果|测量值|值',
    'unit': 'units|reportedunit|单位|计量单位|量纲',
    'label': 'sample|group|sampleid|pairid|specimen|试件|标签|试样|样品|样品编号|样本|样本id|组别|配对编号',
    'product': 'material|materialtype|材料|材料类型|产品|产品类型',
    'scale': 'setting|规模|尺度|实验尺度|试验规模',
    'basis': 'boundary|functionalunit|基准|功能单位|口径|核算口径|比较基准',
    'doi': 'sourcedoi|文献doi|数字对象标识符',
    'title': 'study|sourcetitle|article|articletitle|paper|studytitle|文献标题|文献题目|题名|标题|文献|来源',
    'year': 'publicationyear|年份|年|发表年份|出版年',
    'locator': 'location|page|table|figure|位置|定位|图表|页码|原文位置',
    'note': 'comment|comments|notes|备注|说明|注释',
    'status': 'decision|状态|审阅状态',
}
HEADERS = {alias: key for key, values in ALIASES.items() for alias in [key, *values.split('|')]}


def template():
    """Return an empty, UTF-8 CSV header with the required fields first."""
    return ','.join(FIELDS) + '\r\n'


def _column(name):
    folded = unicodedata.normalize('NFKC', name).casefold()
    return HEADERS.get(re.sub(r'[\s._\-]', '', folded))


def _compact(value, name):
    if value is None:
        return ''
    if type(value) not in (int, float, str):
        raise ValueError(f'Expected text or a number for {name}.')
    text = str(value)
    if CONTROL.search(text):
        raise ValueError(f'Invalid control character in {name}.')
    text = ' '.join(unicodedata.normalize('NFC', text).split())
    if INVISIBLE.search(text):
        if name in ('id', 'source_id', 'doi', 'value', 'metric', 'unit', 'status', 'year',
                    'label', 'product', 'scale', 'basis'):
            raise ValueError(f'Remove invisible characters in {name}.')
        text = ' '.join(INVISIBLE.sub('', text).split())
    if len(text) > LIMITS.get(name, 2000):
        raise ValueError(f'{name} exceeds {LIMITS.get(name, 2000):,} characters.')
    return text


def _measurement(value, unit):
    if not NUMBER.fullmatch(value):
        raise ValueError('Use a decimal number or scientific notation in value, with unit in its own column.')
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise ValueError('Invalid decimal exponent.') from None
    if number and not Decimal('1e-40') <= number.copy_abs() <= Decimal('1e40'):
        raise ValueError('Nonzero magnitudes must be between 1e-40 and 1e40.')
    standard, factor = UNITS.get(unit, (unit, '1'))
    if not number:
        return Decimal(0), standard
    with localcontext() as context:
        context.prec = 120
        return number * Decimal(factor), standard


def normalize(row):
    """Validate a measurement and derive its standard value without mutating input."""
    if not isinstance(row, dict):
        raise ValueError('Each measurement must be an object.')
    item = dict(row)
    for name in FIELDS + ['source_id', 'source', 'status']:
        item[name] = _compact(row.get(name, ''), name)
    for name in ('id', 'source_id'):
        if item[name] and not IDENTIFIER.fullmatch(item[name]):
            raise ValueError(f'Invalid {name}. Start with a letter or digit and use letters, digits, dots, hyphens or underscores.')
    for name in ('metric', 'unit', 'value'):
        if not item[name]:
            raise ValueError(f'Enter a {name} for each measurement.')
    if item['year'] and not re.fullmatch(r'[1-9][0-9]{3}', item['year']):
        raise ValueError('Use a four-digit year or leave it empty.')
    if item['doi']:
        doi = re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)', '', item['doi'], flags=re.I)
        if not re.fullmatch(r'10\.[0-9]{4,9}/[^\s<>"?#\\]+', doi):
            raise ValueError('Check the DOI or leave it empty.')
        item['doi'] = doi.lower()
    item['source'] = item['source'] or 'Imported'
    item['status'] = item['status'].capitalize() or 'Included'
    if item['status'] not in STATUSES:
        raise ValueError('Status must be Included, Pending or Excluded.')
    number, standard = _measurement(item['value'], item['unit'])
    item['normalized'] = float(number)
    item['standard'] = standard
    return item


def parse_csv(text):
    """Parse all rows atomically. Unknown columns remain available in project JSON."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError('Select a nonempty UTF-8 table.')
    if CONTROL.search(text):
        raise ValueError('Remove control characters from the input table.')
    if len(text) > MAX_CSV or len(text.encode('utf8')) > MAX_CSV:
        raise ValueError('The UTF-8 file exceeds 5 MB.')
    stream = io.StringIO(text.removeprefix('\ufeff'), newline='')
    header = next((line for line in stream if line.strip()), '')
    if not header:
        raise ValueError('The table has no header.')
    stream.seek(0)
    # Score delimiters by recognized columns. Punctuation in a quoted header
    # cannot defeat a valid tab-separated or semicolon-separated table.
    def recognized(separator):
        try:
            names = next(csv.reader([header], delimiter=separator, strict=True))
        except csv.Error:
            return -1
        return sum(_column(cell) is not None for cell in names)
    delimiter = max((',', '\t', ';'), key=recognized)
    reader = csv.reader(stream, delimiter=delimiter, strict=True)
    rows = []
    used = set()
    names = None
    try:
        for cells in reader:
            if not cells or (len(cells) == 1 and not cells[0].strip()):
                continue
            if names is None:
                names = [_compact(c, 'column name') for c in cells]
                if not all(names) or len(names) > 100:
                    raise ValueError('Use at most 100 named columns and remove empty headings.')
                fields = [_column(c) for c in names]
                known = [k for k in fields if k]
                if len(known) != len(set(known)) or len(names) != len({c.casefold() for c in names}):
                    raise ValueError('Duplicate column name or two columns mapped to the same field.')
                missing = [k for k in FIELDS[:3] if k not in known]
                if missing:
                    raise ValueError('Missing required columns: ' + ', '.join(missing) + '.')
                continue
            if len(cells) != len(names):
                raise ValueError(f'Expected {len(names)} columns and received {len(cells)}.')
            if len(rows) >= MAX_ROWS:
                raise ValueError('Import at most 12,000 observations.')
            row = normalize({k: v for k, v in zip(fields, cells) if k})
            other = {k: _compact(v, 'additional cell') for k, v, f in zip(names, cells, fields) if not f and v}
            if other:
                # A flat export lacks the paper-level decision record. Do not
                # silently admit a held measurement into a fresh analysis.
                if (row['status'] == 'Included' and other.get('analysis_status') == 'Withheld'
                        and re.fullmatch(r'[0-9a-f]{64}', other.get('paper_key', ''))):
                    other['status'] = row['status']
                    row['status'] = 'Pending'
                row['metadata'] = other
            if row['id']:
                key = row['id'].casefold()
                if key in used:
                    raise ValueError('Duplicate ID ' + row['id'] + '.')
                used.add(key)
            rows.append(row)
    except (ValueError, csv.Error) as error:
        raise ValueError(f'Line {reader.line_num}: {error}') from None
    if not rows:
        raise ValueError('The table has no records below the header.')
    counter = 0
    for row in rows:
        if not row['id']:
            counter += 1
            while f'i{counter}' in used:
                counter += 1
            row['id'] = f'I{counter}'
    return rows



def _study(row):
    if row['doi']:
        return ('doi', row['doi'])
    if row['source_id']:
        return ('source', row['source_id'])
    if row['title']:
        return ('title', row['title'], row['year'])
    return ('batch', str(row.get('batch_id') or row['source']))


def _study_label(identity):
    kind, name, *rest = identity
    if kind == 'batch':
        return 'Unassigned · ' + name
    if kind == 'title' and rest[0]:
        return f'{name} ({rest[0]})'
    return name


def _context(row):
    return _study(row), row['product'], row['scale'], row['basis']


def _missing_context(row):
    return _study(row)[0] == 'batch' or not all(row[k] for k in ('product', 'scale', 'basis'))


def compare(a, b):
    """Descriptive contrast. Exact decimal operations precede display rounding."""
    a, b = normalize(a), normalize(b)
    reasons = [key for key in ('metric', 'standard', 'product', 'scale', 'basis') if a[key] != b[key]]
    if _study(a) != _study(b):
        reasons.append('study or import batch')
    if not a['id'] or not b['id'] or a['id'].casefold() == b['id'].casefold():
        reasons.append('select two different records')
    if a['status'] != 'Included' or b['status'] != 'Included':
        reasons.append('both rows must be included')
    warnings = []
    if _missing_context(a) or _missing_context(b):
        warnings.append('Study, material, scale or basis is missing. A numeric contrast cannot establish comparability.')
    if a['source'] != b['source']:
        warnings.append('These values came from different source types. Check the original records for duplicate reporting.')
    result = dict(compatible=not reasons, conflicts=reasons, delta=None, percent=None, unit='', warnings=warnings)
    if not reasons:
        va = _measurement(a['value'], a['unit'])[0]
        vb = _measurement(b['value'], b['unit'])[0]
        with localcontext() as context:
            context.prec = 240
            result['delta'] = float(va - vb)
            result['percent'] = float((va - vb) * 100 / vb) if vb > 0 else None
        result['unit'] = 'pp' if a['standard'] in ('%', '% of control') else a['standard']
    return result


def _json(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':'))


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _display(n, unit=''):
    text = str(n) if isinstance(n, int) else (format(n, '.7g') if n else '0')
    return text + (' ' + unit if unit else '')


def _integers(values):
    """Represent normalized binary64 observations in a common exact unit."""
    ratios = [value.as_integer_ratio() for value in values]
    scale = max(denominator for _, denominator in ratios)
    return [num * (scale // den) for num, den in ratios], scale


def _fit(points):
    """OLS and deleted residuals using exact, centered integer products."""
    n = len(points)
    x, x_scale = _integers(p['x'] for p in points)
    y, y_scale = _integers(p['y'] for p in points)
    sx, sy = sum(x), sum(y)
    sxx = sum(a * a for a in x)
    sxy = sum(a * b for a, b in zip(x, y))
    syy = sum(b * b for b in y)
    xx = n * sxx - sx * sx
    xy = n * sxy - sx * sy
    yy = n * syy - sy * sy
    slope = intercept = r = loo = None
    if xx:
        slope = xy * x_scale / (xx * y_scale)
        intercept = (sy * sxx - sx * sxy) / (xx * y_scale)
        if yy:
            magnitude = math.sqrt((xy * xy) / (xx * yy))
            r = -magnitude if xy < 0 else magnitude
        # The denominator is n * xx * (1 - leverage). Computing it in
        # integers distinguishes a near-unit leverage from an exact one.
        deleted = []
        for a, b in zip(x, y):
            dx, dy = n * a - sx, n * b - sy
            denominator = (n - 1) * xx - dx * dx
            if denominator == 0:
                break
            deleted.append(abs(dy * xx - dx * xy) / (denominator * y_scale))
        else:
            loo = math.fsum(deleted) / n
    baseline = sum(abs(n * b - sy) for b in y) / (n * (n - 1) * y_scale)
    return dict(n=n, r=r, slope=slope, intercept=intercept, loo_mae=loo, baseline_mae=baseline)


def _paired(rows, warnings):
    # Only explicit matching labels are eligible. A duplicate metric for a
    # specimen is ambiguous; selecting the first value would bias estimates.
    samples = defaultdict(dict)
    duplicates = set()
    generated = False
    for row in rows:
        # A retrieved sentence, table cell or section is a location and
        # cannot itself establish that two measurements share a specimen.
        previous = row.get('original') or row
        locator = previous.get('locator') if isinstance(previous, dict) else ''
        if row['source_id'] and locator and row['label'].endswith(' · ' + locator):
            generated = True
            continue
        if row['label']:
            group = (_context(row), row['label'])
            item = (row['metric'], row['standard'])
            if item in samples[group]:
                duplicates.add((group, item))
            samples[group][item] = row
    if generated:
        warnings.append('Automatic passage labels cannot establish pairs. Assign a verified shared specimen label before fitting.')
    if duplicates:
        warnings.append(f'{len(duplicates):,} ambiguous label and outcome combinations were excluded from paired fits.')
    blocks = defaultdict(list)
    wide = False
    for group, measurements in samples.items():
        context, label = group
        keys = sorted(k for k in measurements if (group, k) not in duplicates)
        if len(keys) > 12:
            wide = True
            continue
        for first, second in combinations(keys, 2):
            if first[0] == second[0]:
                continue
            a, b = measurements[first], measurements[second]
            blocks[context, first, second].append(dict(
                label=label, x=a['normalized'], y=b['normalized'], x_id=a['id'], y_id=b['id']))
    if wide:
        warnings.append('Labels with more than twelve distinct outcome and unit combinations were omitted from paired fits. Narrow the selection.')
    pairs = []
    for ((identity, product, scale, basis), xkey, ykey), points in blocks.items():
        if len(points) < 3:
            continue
        pairs.append(dict(key='p' + str(len(pairs) + 1), study=_study_label(identity),
                          product=product, scale=scale, basis=basis, x_metric=xkey[0], x_unit=xkey[1],
                          y_metric=ykey[0], y_unit=ykey[1], points=points, **_fit(points)))
    return pairs


def _fit_unit(pair, key):
    if key == 'slope':
        x = 'percentage point' if pair['x_unit'] == '%' else pair['x_unit']
        y = 'percentage points' if pair['y_unit'] == '%' else pair['y_unit']
        return y + ' per ' + x
    if key == 'intercept':
        return pair['y_unit']
    if key.endswith('mae'):
        return 'pp' if pair['y_unit'] == '%' else pair['y_unit']
    return ''


FIT_TERMS = (('n', 'Pair count'), ('r', 'Pearson r'), ('slope', 'Slope'),
             ('intercept', 'Intercept'), ('loo_mae', 'Leave-one-out MAE'),
             ('baseline_mae', 'Mean baseline MAE'))


def _registry(result, rows):
    registry = {}

    def put(key, desc, value, unit='', ids=None):
        if value is not None:
            registry[key] = dict(desc=desc, value=value, unit=unit, display=_display(value, unit), ids=ids or [])

    if not rows:
        return registry
    included = [r['id'] for r in rows if r['status'] == 'Included']
    for status in STATUSES:
        put(status.lower(), status + ' observations', result[status.lower()],
            ids=[r['id'] for r in rows if r['status'] == status])
    if 'screening' in result:
        withheld = [r['id'] for r in rows if r['status'] == 'Withheld']
        put('withheld', 'Included rows withheld by source screening', result['withheld'], ids=withheld)
        flags = [p for p in result['screening'] if p['reasons']]
        put('flagged_sources', 'Sources flagged for review', len(flags),
            ids=[i for p in flags for i in p['ids']])
        selected = set(result['included_ids'])
        contributors = [p for p in flags if any(i in selected for i in p['ids'])]
        put('flagged_used', 'Flagged sources contributing measurements', len(contributors),
            ids=[i for p in contributors for i in p['ids'] if i in selected])
    named = [r['id'] for r in rows if r['status'] == 'Included' and _study(r)[0] != 'batch']
    put('studies', 'Distinct identifiable studies with included rows', result['studies'], ids=named)
    put('metrics', 'Included outcome types', len(result['metrics']), ids=included)
    put('groups', 'Included summary groups', len(result['groups']), ids=included)
    paired_ids = dict.fromkeys(p[k] for series in result['pairs'] for p in series['points'] for k in ('x_id', 'y_id'))
    put('pairs', 'Paired series', len(result['pairs']), ids=list(paired_ids))
    for group in result['groups'][:500]:
        prefix = group['key']
        label = ' · '.join([group['metric'], group['study'], prefix.upper()])
        for k, name in (('n', 'Count'), ('mean', 'Mean'), ('median', 'Median'), ('min', 'Minimum'),
                        ('max', 'Maximum'), ('sd', 'Sample SD')):
            put(prefix + '_' + k, name + ' · ' + label, group[k],
                '' if k == 'n' else group['unit'], group['ids'])
    for pair in result['pairs'][:500]:
        ids = [p[k] for p in pair['points'] for k in ('x_id', 'y_id')]
        label = ' · '.join([pair['x_metric'], pair['y_metric'], pair['study'], pair['key'].upper()])
        for k, name in FIT_TERMS:
            put(pair['key'] + '_' + k, name + ' · ' + label, pair[k], _fit_unit(pair, k), ids)
    if max(len(result['groups']), len(result['pairs'])) > 500:
        result['warnings'].append('The registry lists the first 500 groups and paired series. The analysis tables contain all of them.')
    return registry


def _checked_rows(rows):
    if not isinstance(rows, (list, tuple)) or len(rows) > MAX_ROWS:
        raise ValueError('A project supports up to 12,000 observations.')
    out = []
    ids = set()
    for previous in rows:
        row = normalize(previous)
        rid = row['id'].casefold()
        if not rid or rid in ids:
            raise ValueError('Each observation must have a unique identifier.')
        ids.add(rid)
        out.append(row)
    return out


def analyze(rows, sources=(), paper_reviews=None):
    return _analyze(rows, sources, paper_reviews, legacy=False)


def _sensitivity(records, flagged):
    """Compare saved eligibility with an unflagged subset. Never re-admit a held record."""
    cohorts = {}
    for row in records:
        if row['status'] not in ('Included', 'Withheld') or _missing_context(row):
            continue
        key = tuple(row[k] for k in ('metric', 'standard', 'product', 'scale', 'basis'))
        series = cohorts.setdefault(key, [False, [], []])
        if row['id'] in flagged:
            series[0] = True
        if row['status'] == 'Included':
            series[2].append(row)
            if row['id'] not in flagged:
                series[1].append(row)
    output = []
    for (metric, unit, product, scale, basis), (affected, clear, selected) in cohorts.items():
        if not affected or not selected:
            continue
        record = dict(metric=metric, unit=unit, product=product, scale=scale, basis=basis)
        for prefix, subset in [('clear', clear), ('selected', selected)]:
            values = defaultdict(list)
            for row in subset:
                values[_study(row)].append(row['normalized'])
            record[prefix + '_rows'] = len(subset)
            record[prefix + '_studies'] = len(values)
            record[prefix + '_median'] = median([median(v) for v in values.values()]) if values else None
            record[prefix + '_ids'] = [r['id'] for r in subset]
        reference = record['clear_median']
        delta = record['selected_median'] - reference if reference is not None else None
        record['difference'] = delta
        record['relative_percent'] = 100 * delta / reference if reference is not None and reference > 0 else None
        output.append(record)
    return output


def _analyze(rows, sources, paper_reviews, *, legacy, sensitivity=True):
    """Derive all quantitative outputs from the current project only."""
    import domain
    records = _checked_rows(rows)
    payload = {'rows': records, 'sources': list(sources)}
    warnings = []
    effective = records
    if not legacy:
        # Only the verifier replays the previous version's export format.
        # Screen first, then project the paper choices onto the row decisions.
        # Never edit the user's measurements or the original row statuses.
        import screening
        papers = screening.assess(records, payload['sources'], paper_reviews)
        held = screening.held(papers)
        payload['screening'] = papers
        effective = [dict(r, status='Withheld') if r['status'] == 'Included' and r['id'] in held else r
                     for r in records]
        withheld = sum(r['status'] == 'Withheld' for r in effective)
        if withheld:
            warnings.append(f'{withheld:,} rows marked Included were withheld by source screening. '
                            'Review the flagged sources before interpreting the results.')
        if any(p['changed'] for p in papers):
            warnings.append('Source screening has changed. Review the affected source decisions.')
    digest = _sha(_json(payload).encode('utf8'))
    subset = [r for r in effective if r['status'] == 'Included']
    if not legacy:
        flagged = {rid for p in papers if p['reasons'] for rid in p['ids']}
        if any(r['id'] in flagged for r in subset):
            warnings.append('The analysis includes values from flagged sources. '
                            'Check the reasons and decisions in the source screening table.')
    if any(_missing_context(r) for r in subset):
        warnings.append('Some included rows lack a study, material, scale or basis. Matching blanks do not establish equivalent conditions.')
    if any(r.get('metadata') for r in records):
        warnings.append('Extra columns are retained in project.json. Grouping uses the mapped fields only.')
    if not legacy and any(r['status'] == 'Pending' and
                          (r.get('metadata') or {}).get('analysis_status') == 'Withheld' for r in records):
        warnings.append('Previously withheld CSV records are pending. Check their sources before inclusion. '
                        'Restore project.json to recover the original source decisions.')
    if any(r['source'] == 'Abstract only' for r in subset):
        warnings.append('Some included values were reported in an abstract. Verify context before interpretation.')
    studies = {_study(r) for r in subset if _study(r)[0] != 'batch'}
    buckets = defaultdict(list)
    citations = defaultdict(set)
    for row in subset:
        if row['doi'] and row['title']:
            citations[row['doi']].add((row['title'].casefold(), row['year']))
        buckets[(_context(row), row['metric'], row['standard'])].append(row)
    if any(len(versions) > 1 for versions in citations.values()):
        warnings.append('Some titles or years differ for the same DOI. Confirm that these rows describe the same study.')
    groups = []
    for ((identity, product, scale, basis), metric, unit), data in buckets.items():
        values = [r['normalized'] for r in data]
        groups.append(dict(
            key='g' + str(len(groups) + 1), study=_study_label(identity),
            metric=metric, unit=unit, product=product, scale=scale, basis=basis,
            n=len(values), mean=math.fsum(values) / len(values), median=median(values),
            min=min(values), max=max(values), sd=stdev(values) if len(values) > 1 else None,
            ids=[r['id'] for r in data]))
    result = dict(included=len(subset), pending=sum(r['status'] == 'Pending' for r in records),
                  excluded=sum(r['status'] == 'Excluded' for r in records), studies=len(studies),
                  metrics=sorted({r['metric'] for r in subset}), groups=groups, digest=digest,
                  pairs=_paired(subset, warnings), warnings=warnings)
    if not legacy:
        result.update(screening=papers, withheld=withheld, included_ids=[r['id'] for r in subset],
                      held_ids=[r['id'] for r in records if r['id'] in held])
        if sensitivity:
            result['sensitivity'] = _sensitivity(effective, flagged) if flagged else []
    result['registry'] = _registry(result, effective)
    result['checks'] = domain.checks(records)
    return result


TOKEN = re.compile(r'\{\{stat:([a-z0-9_]+)\}\}')
SYMBOL = re.compile(r'(?<!\w)(?:CaCO3|CO2e?|m[23]|cm[23]|mm[23])(?!\w)')


def audit(text, analysis):
    """Resolve project placeholders while rejecting unsupported numeric literals."""
    if not isinstance(text, str) or not text.strip() or len(text) > 16000 or CONTROL.search(text):
        raise ValueError('Enter 1 to 16,000 characters without control codes.')
    stats = analysis['registry']
    keys = []
    errors = []

    def replace(match):
        key = match[1]
        item = stats.get(key)
        if not item:
            errors.append('Unknown key ' + key + '.')
            return match[0]
        value = item['value']
        if (type(value) not in (float, int) or not math.isfinite(value)
                or item['display'] != _display(value, item['unit'])):
            errors.append('Invalid registry number for ' + key + '.')
            return match[0]
        keys.append(key)
        return item['display']

    # A token may legally contain a digit in its key. Remove tokens before
    # examining literal numbers and check boundaries after Unicode folding.
    boundaries = unicodedata.normalize('NFKC', TOKEN.sub('\0', text))
    boundaries = ''.join(c for c in boundaries if unicodedata.category(c) not in ('Cf', 'Mn', 'Me'))
    if re.search(r'\0(?:[.,\u066b\u066c]|[eE][+\-\u2212]?)?\0', boundaries):
        errors.append('Separate registered values with spaces.')
    if re.search(r'(?<!\0)[+\-\u2212.,\u066b]\0', boundaries):
        errors.append('Remove a sign or decimal separator attached to a registered value.')
    if re.search(r'\0(?:\s*[%‰‱٪]|[A-Za-z])', boundaries):
        errors.append('Use registered values with their own units. Remove attached units and percentage signs.')
    residual = TOKEN.sub(' ', text)
    if '{{' in residual or '}}' in residual or re.search(r'\{\s*stat\s*:', residual, re.I) or '{{{' in text or '}}}' in text:
        errors.append('Malformed or joined placeholders.')
    remainder = SYMBOL.sub(' ', unicodedata.normalize('NFKC', residual))
    if any(c.isnumeric() for c in remainder) or any(unicodedata.category(c) == 'Nl' for c in residual):
        errors.append('Unregistered numbers. Insert values from the current registry.')
    rendered = TOKEN.sub(replace, text)
    if not keys:
        errors.append('Insert at least one registry key.')
    return dict(valid=not errors, text=rendered, errors=list(dict.fromkeys(errors)), keys=list(dict.fromkeys(keys)),
                digest=analysis['digest'])



def _safe(column, value):
    if isinstance(value, str):
        if column == 'value' and NUMBER.fullmatch(value):
            return value
        # Escape already quoted signed labels as well, so +A and '+A
        # stay distinct when a spreadsheet or R reads the evidence tables.
        if re.match(r"^[\s\ufeff]*'*[=+@-]", value):
            return "'" + value
    return value


def _csv(records, columns):
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\r\n')
    writer.writerow(columns)
    for row in records:
        writer.writerow([_safe(col, row.get(col, '')) for col in columns])
    return stream.getvalue()


def _md(text):
    # Escape all user or external Markdown, including HTML and image links.
    normalized = ' '.join(str(text).split())
    return re.sub(r'([\\`*_{}\[\]()<>#+|~!&=])', r'\\\1', normalized)


def _screened_tables(rows, result):
    # Both row tables carry the original decision and its effective status.
    # Source counts deliberately form a partition of the measurement IDs.
    source = {rid: p['key'] for p in result['screening'] for rid in p['ids']}
    held = set(result['held_ids'])
    counts = defaultdict(lambda: defaultdict(int))
    annotated = []
    for r in rows:
        status = r['status']
        if status == 'Included' and r['id'] in held:
            status = 'Withheld'
        key = source[r['id']]
        counts[key][status] += 1
        annotated.append(dict(r, paper_key=key, analysis_status=status))
    sources = []
    for item in result['screening']:
        totals = counts[item['key']]
        sources.append(dict(item, records=len(item['ids']), included=totals['Included'],
                            pending=totals['Pending'], excluded=totals['Excluded'],
                            withheld=totals['Withheld'], reasons=' | '.join(item['reasons'])))
    return annotated, sources


def _report(project, result, screening_rows=()):
    doc = ['# ' + _md(project.get('name') or 'MICP project'), '',
           'Evidence digest ' + result['digest'], '', '## Research question', '',
           _md(project.get('question') or 'No research question recorded.'), '']
    if project.get('query'):
        doc.extend(['Latest search expression', '', _md(project['query']), ''])
    doc.extend(['## Evidence selection', '',
                f"{len(project.get('sources', []))} retrieved publications, "
                f"{result['included']} included measurements, {result['pending']} pending, "
                f"{result['excluded']} excluded.",
                '', f"Included records represent {result['studies']} identifiable studies. "
                'A row is a reported value and may share an experimental unit with other rows.',
                '', 'Only included measurements contribute to summaries and paired fits. '
                'The assessment in checks.csv is advisory. It never adds or replaces project measurements.', ''])
    if 'screening' in result:
        doc.extend(['## Flagged sources', '',
                    f"{result['withheld']} additional rows marked Included were withheld by source screening. "
                    'A flag indicates a reason to inspect the source. It does not establish that a finding is invalid.',
                    '', 'Hold and Exclude keep the entire source out of the analysis. Include permits only its '
                    'individually included measurements. Counts under Used and Withheld refer to those measurements. '
                    'Pending and individually excluded rows never contribute.', ''])
        flagged = [p for p in screening_rows if p['reasons']]
        if flagged:
            doc.extend(['| Source | DOI | Reasons | Decision | Used | Withheld | Pending | Excluded |',
                        '|---|---|---|---|---:|---:|---:|---:|'])
            for p in flagged:
                source = ' · '.join(v for v in (p['source_id'], p['title']) if v) or p['key']
                decision = p['decision'] + (' (evidence changed)' if p['changed'] else '')
                labels = [_md(v) for v in (source, p['doi'] or '—', p['reasons'], decision)]
                totals = [str(p[k]) for k in ('included', 'withheld', 'pending', 'excluded')]
                doc.append('| ' + ' | '.join(labels + totals) + ' |')
            doc.append('')
        else:
            doc.extend(['No sources are currently flagged.', ''])
        doc.extend(['See tables/paper-screening.csv for every source, including those without measurements. '
                    'Use paper_key in tables/all-records.csv to locate the corresponding records.', ''])
    if result.get('sensitivity'):
        doc.extend(['## Sensitivity to source selection', '',
                    'Each identified study contributes one median per matching context. The summary is the median '
                    'of these study medians. The reference omits every flagged source. The saved selection includes '
                    'only eligible, accepted measurements. Rows with incomplete context are omitted. '
                    'The difference is descriptive and cannot establish a treatment effect.', '',
                    '| Outcome and context | Unit | Reference studies | Reference median | Selected studies | Selected median | Change (%) |',
                    '|---|---|---:|---:|---:|---:|---:|'])
        for item in result['sensitivity']:
            name = ' · '.join(_md(item[k]) for k in ('metric', 'product', 'scale', 'basis'))
            cells = [_display(item[k]) if item[k] is not None else '—' for k in
                     ('clear_studies', 'clear_median', 'selected_studies', 'selected_median', 'relative_percent')]
            doc.append('| ' + ' | '.join([name, _md(item['unit']), *cells]) + ' |')
        doc.extend(['', 'See tables/sensitivity.csv for row counts and identifiers. Relative change requires a positive reference.', ''])
    for warning in [*project.get('warnings', []), *result['warnings']]:
        doc.extend(['- ' + _md(warning)])
    doc.extend(['', '## Summary groups', '',
                'Each summary keeps one source or unassigned batch, material, scale, basis, outcome and standardized unit. '
                'Missing context can conceal important differences. The reported SD is the sample standard deviation.', ''])
    if result['groups']:
        doc.extend(['| Group | Study | Material | Scale | Basis | Outcome | Unit | n | Mean | Median | SD | Min | Max |',
                    '|---|---|---|---|---|---|---|---:|---:|---:|---:|---:|---:|'])
        for g in result['groups']:
            labels = [_md(g[k] or '—') for k in ('key', 'study', 'product', 'scale', 'basis', 'metric', 'unit')]
            values = [_display(g[k]) if g[k] is not None else '—' for k in ('n', 'mean', 'median', 'sd', 'min', 'max')]
            doc.append('| ' + ' | '.join(labels + values) + ' |')
        doc.extend(['', 'For individual measurement identifiers see tables/members.csv.', ''])
    else:
        doc.extend(['No measurement has been included.', ''])
    doc.extend(['## Paired observations', '',
                'A match requires an explicit label and a single observation for each outcome and unit in the same '
                'source, material, scale and basis. Paired series require at least three matching labels. '
                'Pairs are ordered alphabetically by outcome. The linear fit describes an association. '
                'Leave-one-label-out MAE tests prediction within the same context and cannot establish external validity.', ''])
    if not result['pairs']:
        doc.extend(['No eligible paired series.', ''])
    for i, pair in enumerate(result['pairs']):
        context = ' · '.join(_md(pair[k]) for k in ('key', 'study', 'product', 'scale', 'basis') if pair[k])
        axes = ' · '.join(axis.upper() + ' = ' + _md(pair[axis + '_metric'])
                         + ' (' + _md(pair[axis + '_unit']) + ')' for axis in ('x', 'y'))
        values = []
        for key, term in FIT_TERMS:
            v = pair[key]
            unit = _fit_unit(pair, key)
            values.append(f"{term} = {_md(_display(v, unit)) if v is not None else 'undefined'}")
        doc.extend(['- ' + context + ' · ' + axes + ' · ' + ', '.join(values)])
        if i < FIGURE_LIMIT:
            doc.append('  [View scatter plot](' + _figure_path(pair) + ')')
    if len(result['pairs']) > FIGURE_LIMIT:
        doc.append('The first ' + str(FIGURE_LIMIT) + ' paired series have vector figures. '
                   'All data points are in tables/points.csv.')
    doc.extend(['', '## Project notes', ''])
    notes = project.get('notes') or 'No notes recorded.'
    doc.extend(_md(line) + '  ' for line in notes.splitlines())
    doc.extend(['', '## Publications and access', '',
                'Sources can be present without an included measurement. An abstract or a metadata entry '
                'does not establish full-text access. Check access and reuse terms before sharing excerpts.', ''])
    if not project.get('sources'):
        doc.append('No literature search results in this project.')
    for source in project.get('sources', []):
        parts = [source.get(k) for k in ('id', 'title', 'year', 'doi', 'access', 'provider', 'license', 'url')]
        doc.append('- ' + ' · '.join(_md(value) for value in parts if value))
    imported = {}
    for row in project.get('rows', []):
        if not row.get('source_id') and (row.get('doi') or row.get('title')):
            reference = tuple(row.get(k, '') for k in ('title', 'year', 'doi', 'source'))
            imported[reference] = True
    if imported:
        doc.extend(['', '## User-supplied citations', ''])
        doc.extend('- ' + ' · '.join(_md(v) for v in reference if v) for reference in imported)
    if project.get('reviews'):
        doc.extend(['', '## Review history', '',
                    'Entries refer to their recorded review version. Previous decisions may no longer apply.', ''])
        for event in project['reviews']:
            doc.append('- ' + ' · '.join(_md(event.get(k, '')) for k in ('time', 'stage', 'decision', 'reviewer', 'note')))
    if project.get('review_history'):
        doc.extend(['', '## Earlier review transcript', '',
                    'These entries came from restored projects. They do not count as current approvals.', ''])
        for event in project['review_history']:
            doc.append('- ' + ' · '.join(_md(event.get(k, '')) for k in ('time', 'stage', 'decision', 'reviewer', 'note')))
    return '\n'.join(doc) + '\n'


FIGURE_LIMIT = 20


def _figure_path(pair):
    return 'figures/paired.svg' if pair['key'] == 'p1' else 'figures/paired-' + pair['key'] + '.svg'


def _svg_start(width, height, title):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
            '<title>' + escape(title) + '</title>',
            '<rect width="100%" height="100%" fill="#f7f7f5"/>',
            '<g fill="#000" font-family="Times New Roman, Times, serif" font-size="16">']


def _short(text, limit):
    safe = ''.join(c for c in text if c.isprintable())
    return escape(safe[:limit - 1] + '…' if len(safe) > limit else safe)


def _coverage(groups):
    by_metric = defaultdict(int)
    for g in groups:
        by_metric[g['metric']] += g['n']
    items = sorted(by_metric.items(), key=lambda p: (-p[1], p[0]))[:20]
    height = 108 + len(items) * 34
    lines = _svg_start(820, height, 'Included observations by outcome')
    lines.append('<text x="24" y="36" font-size="24">Included observations by outcome</text>')
    for i, (label, value) in enumerate(items):
        y = 68 + i * 34
        width = 320 * value / items[0][1]
        lines.extend([f'<text x="24" y="{y}">{_short(label, 22)}</text>',
                      f'<rect x="390" y="{y-13}" width="{width:.5f}" height="15" stroke="#704a31" fill="#dec4a8"/>',
                      f'<text x="728" y="{y}">{value}</text>'])
    lines.extend([f'<text x="24" y="{height-22}">Showing {len(items)} of {len(by_metric)} outcomes. Counts include repeated observations.</text>', '</g></svg>'])
    return '\n'.join(lines)


def _scatter(series):
    xs = [p['x'] for p in series['points']]
    ys = [p['y'] for p in series['points']]
    def position(value, values):
        lo, hi = min(values), max(values)
        return (value - lo) / (hi - lo) if hi != lo else .5
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    lines = _svg_start(840, 495, 'Paired observations')
    lines.extend([f'<text x="24" y="32" font-size="23">Paired observations · {series["key"]} · n = {series["n"]}</text>',
                  f'<text x="24" y="62">Y · {_short(series["y_metric"]+" ("+series["y_unit"]+")", 47)}</text>',
                  '<path d="M135 95 V407 H790" fill="none" stroke="#704a31"/>'])
    for point, x, y in zip(series['points'], xs, ys):
        px = 135 + 655 * position(x, (xmin, xmax))
        py = 407 - 312 * position(y, (ymin, ymax))
        title = escape(f"{point['label']} · {point['x_id']} = {x} · {point['y_id']} = {y}")
        lines.append(f'<circle cx="{px:.4f}" cy="{py:.4f}" r="4" fill="#dec4a8" fill-opacity=".6" '
                     f'stroke="#704a31"><title>{title}</title></circle>')
    def tick(value, lo, hi):
        if lo != hi and format(lo, '.5g') == format(hi, '.5g'):
            return str(value)
        return format(value, '.5g')
    for value in sorted({xmin, xmax}):
        x = 135 + 655 * position(value, (xmin, xmax))
        anchor = "end" if value == xmax and xmin != xmax else "middle"
        lines.append(f'<text x="{x:.4f}" y="434" text-anchor="{anchor}">{tick(value, xmin, xmax)}</text>')
    for value in sorted({ymin, ymax}):
        y = 412 - 312 * position(value, (ymin, ymax))
        label = tick(value, ymin, ymax)
        size = min(16, 178 / len(label))
        lines.append(f'<text x="122" y="{y:.4f}" font-size="{size:.3f}" text-anchor="end">{label}</text>')
    lines.extend([f'<text x="420" y="475" text-anchor="middle">X · {_short(series["x_metric"]+" ("+series["x_unit"]+")", 44)}</text>', '</g></svg>'])
    return '\n'.join(lines)


def files(project):
    """All paths are fixed by the software. Only project data contribute values."""
    return _files(project, legacy=False)


def _files(project, *, legacy):
    rows = _checked_rows(project['rows'])
    sources = project.get('sources', [])
    result = _analyze(rows, sources, project.get('paper_reviews'), legacy=legacy,
                      sensitivity=project.get('version') != '2.1.0')
    groups = result['groups']
    pairs = result['pairs']
    row_fields = ROW_FIELDS + ['batch_id', 'original_id']
    if legacy:
        records, screened = rows, []
        included = [r for r in rows if r['status'] == 'Included']
    else:
        records, screened = _screened_tables(rows, result)
        row_fields += ['paper_key', 'analysis_status']
        included = [r for r in records if r['analysis_status'] == 'Included']
    checks = [dict(id=k, level=v['level'], detail=v['detail'], flags=' '.join(v['flags']))
              for k, v in result['checks'].items()]
    registry = (dict(key=k, **v) for k, v in result['registry'].items())
    members = (dict(group=g['key'], id=rid) for g in groups for rid in g['ids'])
    matched = (dict(series=p['key'], **q) for p in pairs for q in p['points'])
    out = {
        'project.json': _json(dict(project, rows=rows)) + '\n',
        'analysis.json': _json(result) + '\n',
        'report.md': _report(project, result, screened),
        'notes.txt': project.get('notes', ''),
        'checks.csv': _csv(checks, 'id level detail flags'.split()),
        'tables/evidence.csv': _csv(included, row_fields),
        'tables/all-records.csv': _csv(records, row_fields),
        'tables/sources.csv': _csv(sources, 'id title year doi url access provider locator excerpt license pmid pmcid'.split()
                                   + ([] if legacy else ['notice'])),
        'tables/searches.csv': _csv(project.get('searches', []), 'searched_at question query index strategy matches screened retrieved'.split()),
        'tables/imports.csv': _csv(project.get('imports', []), 'time batch_id name count sha256'.split()),
        'tables/groups.csv': _csv(groups, 'key study product scale basis metric unit n mean median sd min max'.split()),
        'tables/members.csv': _csv(members, ['group', 'id']),
        'tables/pairs.csv': _csv(pairs, 'key study product scale basis x_metric x_unit y_metric y_unit n r slope intercept loo_mae baseline_mae'.split()),
        'tables/points.csv': _csv(matched, 'series label x_id y_id x y'.split()),
        'tables/registry.csv': _csv(registry, 'key desc value unit display'.split()),
        'tables/events.csv': _csv(project.get('events', []), 'time action detail'.split()),
        'tables/reviews.csv': _csv(project.get('reviews', []), 'time stage decision reviewer note digest'.split()),
    }
    if not legacy:
        out['tables/paper-screening.csv'] = _csv(
            screened, 'key title doi source_id decision reasons note changed records included withheld pending excluded signature'.split())
    if result.get('sensitivity'):
        scenarios = [dict(s, clear_ids=' '.join(s['clear_ids']), selected_ids=' '.join(s['selected_ids']))
                     for s in result['sensitivity']]
        out['tables/sensitivity.csv'] = _csv(scenarios, (
            'metric unit product scale basis clear_studies clear_rows clear_median selected_studies '
            'selected_rows selected_median difference relative_percent clear_ids selected_ids').split())
    if groups:
        out['figures/coverage.svg'] = _coverage(groups)
    for pair in pairs[:FIGURE_LIMIT]:
        out[_figure_path(pair)] = _scatter(pair)
    if project.get('review_history'):
        out['tables/earlier-reviews.csv'] = _csv(project['review_history'], 'time stage decision reviewer note digest'.split())
    if project.get('history'):
        out['tables/earlier-events.csv'] = _csv(project['history'], 'time action detail'.split())
    return out


def bundle(project):
    """Produce a reproducible archive including a per-file SHA-256 manifest."""
    payload = {k: v.encode('utf8') for k, v in files(project).items()}
    payload['manifest.json'] = (_json({k: _sha(v) for k, v in payload.items()}) + '\n').encode('utf8')
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        for key, value in sorted(payload.items()):
            archive.writestr(zipfile.ZipInfo(key), value, compress_type=zipfile.ZIP_DEFLATED)
    return stream.getvalue()

