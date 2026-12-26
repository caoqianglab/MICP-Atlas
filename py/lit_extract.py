"""Conservative candidate extraction from public abstracts and verified open JATS."""
from decimal import Decimal, InvalidOperation
from html import unescape
import re
import unicodedata
from xml.etree import ElementTree as ET

CONTROL=re.compile(r'[\0-\x1f\x7f-\x9f\ud800-\udfff\ufffe\uffff\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\u2800\u3164\ufeff\uffa0]')
TAG=re.compile(r'</?[a-zA-Z][^<>]{0,2000}>')
SUP_TO_ASCII=str.maketrans('⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹−','-+0123456789-')
ASCII_TO_SUP=str.maketrans('-+0123456789','⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹')

def _sup(text):
    """Keep exponents distinguishable from ranges when markup is stripped."""
    value=re.sub(r'\s+','',unescape(text).translate(SUP_TO_ASCII))
    return value.translate(ASCII_TO_SUP) if re.fullmatch(r'[+-]?\d{1,3}',value) else text

def plain(s):
    if not isinstance(s,str):return ''
    s=re.sub(r'</?(?:jats:)?(?:p|br|title|section|div|h[1-6])\b[^<>]*>',' ',s,flags=re.I)
    s=re.sub(r'(10|s)\s*<(?:jats:)?sup\b[^<>]*>([^<>]{1,32})</(?:jats:)?sup>',
             lambda m:m[1]+_sup(m[2]),s,flags=re.I)
    s=unescape(TAG.sub('',s))
    return ' '.join(CONTROL.sub(' ',unicodedata.normalize('NFC',s)).split())

def valid_doi(s):
    s=plain(s).lower()
    if len(s)<=500 and re.fullmatch(r'10\.[0-9]{4,9}/[^\s<>"?#\\]+',s):return s
    return ''

def note(text,at=0):
    # Preserve only a short, contiguous passage for checking the candidate.
    matches=list(re.finditer(r'\S+',text))
    if not matches:return ''
    pos=next((i for i,m in enumerate(matches) if m.end()>at),0)
    first=max(0,pos-10)
    last=min(len(matches), first+22)
    start=max(matches[first].start(),at-100)
    end=min(matches[last-1].end(),start+260)
    if at>=end:
        start=max(0,at-100)
        end=start+260
    return ('…' if start else '')+text[start:end]+('…' if end<len(text) else '')

# A full stop in an abbreviation is not a sentence boundary.
SENTENCE=re.compile(r'(?<!\bet al\.)(?<!\bvs\.)(?<!\bVs\.)(?<!\bFig\.)(?<!\bfig\.)(?<!\be\.g\.)(?<!\bi\.e\.)(?<=[.!?。])\s+(?=[A-Z0-9(\[]|[\u4e00-\u9fff])')

def lines(text,path):
    content=[]
    for i,s in enumerate(SENTENCE.split(text),1):
        s=s.strip()
        if s:
            content.append((s[:2800], f'{path[:206]} · sentence {i}', ''))
    return content

def _text(el):
    return plain(''.join(el.itertext())) if el is not None else ''

def _table(wrap,number):
    name=_text(wrap.find('label'))[:66] or f'Table {number}'
    table=wrap.find('.//table')
    if table is None:return
    header=table.findall('./thead/tr')
    if len(header)>2:return
    rows=table.findall('./tbody/tr') or table.findall('./tr')
    if any(cell.get('rowspan','1')!='1' for tr in rows for cell in tr):return
    if not header:
        header=rows[:1]
        rows=rows[1:]
    if not header:return
    def values(tr):
        children=[el for el in tr if el.tag in ('td','th')]
        if any(el.get('colspan','1')!='1' or el.get('rowspan','1')!='1' for el in children):
            return []
        return [_text(el)[:300] for el in children]
    grouped=len(header)==2
    if grouped:
        # A single stub spanning two header rows and a single group spanning
        # every measurement column. Only the body row can name the outcome.
        stub=[c for c in header[0] if c.tag in ('td','th')]
        labels=values(header[1])
        if (len(stub)!=2 or len(labels)<2 or not all(labels) or not all(_text(c) for c in stub)
                or stub[0].get('rowspan')!='2' or stub[0].get('colspan','1')!='1'
                or stub[1].get('rowspan','1')!='1' or stub[1].get('colspan')!=str(len(labels))
                or any(re.search(r'\b(?:SD|SE|SEM|CV|CI|error|variance|range)\b',s,re.I)
                       or INDIRECT.search(s) for s in labels+[_text(stub[1])])
                or any(len(tr)!=len(labels)+1 or any(c.tag not in ('th','td') or
                       c.get('colspan','1')!='1' for c in tr) for tr in rows)):
            return
        heads=['']+labels
    else:
        heads=values(header[0])
    if not heads:return
    caption=_text(wrap.find('caption'))[:300]
    # A simple table can store endpoints across columns OR down rows. Never
    # convert experimental settings, standard deviations or bounds into outcomes.
    for n,tr in enumerate(rows[:100],1):
        cells=values(tr)
        if len(cells)!=len(heads):continue
        for j,(heading,cell) in enumerate(zip(heads,cells),1):
            if not cell or len(cell)>96 or not re.search(r'\d',cell):continue
            if grouped:
                if j==1 or not HEAD_UNIT.search(cells[0]) or HEAD_UNIT.search(heading):continue
                heading=cells[0]
            elif j>1 and HEAD_UNIT.search(cells[0]) and not HEAD_UNIT.search(heading):
                if not any(rx.search(heading) for _,rx,_ in ENDPOINTS):
                    heading=cells[0]
            if not heading or INDIRECT.search(heading) or re.search(r'\b(?:SD|SE|SEM|CV|CI|error|variance|range|median absolute deviation)\b',heading,re.I):
                continue
            descriptor=heading
            # Scope peak stress by the original caption only when the measured
            # endpoint is named there and no competing stress type is specified.
            scoped=(re.fullmatch(r'(?:average |mean )?peak stress\s*[(\[].{1,12}[)\]]',heading,re.I)
                    and re.search(r'\b(?:UCS|unconfined compress(?:ive|ion) strength)\b',caption,re.I)
                    and not re.search(r'\b(?:shear|tensile|flexural|triaxial)\b',caption,re.I))
            if scoped:
                descriptor='UCS'
            if not scoped and not any(rx.search(heading) for _,rx,_ in ENDPOINTS):continue
            units=list(HEAD_UNIT.finditer(heading))
            # Avoid copying an unscaled decimal from a scaled or log column.
            if (len(units)>1 or MEASURE.search(heading)
                    or re.search(r'\blog(?:10)?\b|10\s*(?:\^|[⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹]|[+−-]\s*\d)|[×x·⋅⨯]\s*10',heading,re.I)):continue
            if units and PLAIN.fullmatch(cell):
                descriptor=HEAD_UNIT.sub('',descriptor)
                text=f'{descriptor} = {cell} '+units[0]['unit']
            elif MEASURE.fullmatch(cell):
                if units and _unit(MEASURE.fullmatch(cell)['unit'])!=_unit(units[0]['unit']):continue
                text=f'{descriptor} = {cell}'
            else:continue
            location=f'{name} · body row {n} · column {j}'
            excerpt=f'{heading[:145]} | {cell}'
            if scoped:excerpt+=' · UCS identified by the table caption.'
            yield text, location, excerpt

def _prose(paragraph):
    # JATS allows an inline figure or table inside a paragraph. Preserve its
    # surrounding results but never concatenate caption numbers into prose.
    parts=[paragraph.text or '']
    for c in paragraph:
        if c.tag not in ('fig','table-wrap','supplementary-material','disp-formula'):
            parts.extend(c.itertext())
        else:
            parts.append(' ')
        parts.append(c.tail or '')
    return plain(''.join(parts))

SECTION=re.compile(r'\b(?:results?|discussions?|conclusions?|findings|outcomes?|performance|properties|strength|durability|analysis|limitations|evaluation|hydraulic conductivity|permeability)\b',re.I)
SKIP=re.compile(r'\b(?:experimental setup|experimental design|methods?|preparation|culture|supplementary|references|materials and methods|acknowledgements?|background|introduction)\b',re.I)

def open_sections(raw,record):
    """Reject misrouted XML and restrict passages to outcome sections and simple tables."""
    if b'<!ENTITY' in raw.upper() or b'\0' in raw:
        raise ValueError('Unsupported XML content.')
    try:
        root=ET.fromstring(raw)
    except (ET.ParseError,LookupError) as exc:
        raise ValueError('Invalid open XML.') from exc
    for element in root.iter():
        element.tag=element.tag.split('}')[-1]
        if element.tag=='sup' and not len(element) and element.text:
            element.text=_sup(element.text)
    if root.tag!='article' or root.get('article-type') in ('retraction','correction','withdrawal'):
        raise ValueError('Article XML required.')
    identifiers={el.get('pub-id-type'):_text(el) for el in root.findall('./front/article-meta/article-id')}
    pmcid=identifiers.get('pmcid') or identifiers.get('pmc') or identifiers.get('pmcaid') or ''
    actual=pmcid.upper().removeprefix('PMC')
    found_doi=valid_doi(identifiers.get('doi'))
    expected_doi=record.get('doi','')
    if (actual and 'PMC'+actual!=record['pmcid']) or (found_doi and expected_doi and found_doi!=expected_doi):
        raise ValueError('Open article identifiers do not match the index.')
    if not actual and not (found_doi and found_doi==expected_doi):
        raise ValueError('Open article has no matching identifier.')
    body=root.find('body')
    if body is None or not len(body):
        raise ValueError('Article has no body.')
    tables=[]
    prose=[]
    table_index=0
    # Iterate only section-level content, excluding references and supplementary material.
    def walk(node,eligible=False,path='',depth=0):
        nonlocal table_index
        if depth>24 or len(prose)>1200 or len(tables)>1800:return
        title=_text(node.find('title'))[:120]
        if SKIP.search(title):return
        if title:path=title
        eligible=bool(eligible or SECTION.search(title) or SECTION.search(node.get('sec-type','')))
        count=0
        for child in node:
            if len(prose)>1200 or len(tables)>1800:return
            if child.tag=='sec':
                walk(child,eligible,path,depth+1)
            elif child.tag=='p' and eligible:
                count+=1
                prose.extend(lines(_prose(child)[:10000],f'{path or "Body"} · paragraph {count}'))
            if child.tag in ('table-wrap','p') and (eligible or node is body):
                for table in child.iter('table-wrap'):
                    table_index+=1
                    tables.extend(_table(table,table_index))
    walk(body)
    return tables[:1800]+prose[:1200]

# Only unambiguously named end points and explicit units become review candidates.
DEC=r'(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)'
EXP_DIGITS=r'[0-9⁰¹²³⁴⁵⁶⁷⁸⁹]{1,2}'
EXP=r'(?:\^\s*(?:[+\-−⁺⁻]\s*)?'+EXP_DIGITS+r'|[+\-−⁺⁻]\s*'+EXP_DIGITS+r'|[⁰¹²³⁴⁵⁶⁷⁸⁹]{1,2})'
SCALE=r'\s*[×x·⋅⨯]\s*10\s*'+EXP
# Bare powers require an explicit exponent marker. Plain "10-4" may be a range.
POWER=r'10\s*(?=[\^⁺⁻⁰¹²³⁴⁵⁶⁷⁸⁹])'+EXP
NUM=r'[+\-−]?(?:'+POWER+r'|'+DEC+r'(?:[eE][+\-−]?\d{1,3}|'+SCALE+r')?)'
FLOW=r'(?:cm|mm|m)(?:\s*/\s*s(?:ec)?|(?:\s*[·⋅.]\s*|\s+)s\s*\^?\s*[-−⁻]\s*[1¹])'
UNIT=(r'kg\s*CO[₂2]\s*[-­]?(?:eq(?:uiv(?:alent)?)?\.?|e)?(?:\s*/\s*(?:kg|m[3³]|t))?|'
      r'(?:mAh|Ah)\s*/\s*(?:g|kg)|(?:kWh|Wh)\s*/\s*(?:kg|m[3³])|W/\(m[· ]?K\)|W/mK|'
      r'USD(?:\s*/\s*(?:kg|m[3³]))?|N\s*/\s*mm[2²]|'+FLOW+'|'
      r'(?:MJ|kWh|kJ)(?:\s*/\s*(?:kg|m[3³]))?|(?:G|M|k)?Pa|mm|[µμ]m|cm|%|％')
UNIT_END=r'(?![a-zA-Z0-9⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]|\s*(?:/|per\b|[·⋅×^]|−\s*\d))'
READING=r'(?:\(\s*'+DEC+r'\s*±\s*'+DEC+r'\s*\)'+SCALE+r'|'+NUM+r')'
MEASURE=re.compile(r'(?<![\w.,\-−+^–—])(?P<value>'+READING+r')\s*(?:±\s*'+NUM+r'\s*)?(?P<unit>'+UNIT+')'+UNIT_END)
HEAD_UNIT=re.compile(r'(?<!\w)(?P<unit>'+UNIT+r')'+UNIT_END)
PLAIN=re.compile(READING+r'(?:\s*±\s*'+NUM+r')?')
PRESSURE=('MPa','kPa','Pa','GPa','N/mm2')
RATIO=('%',)
ENDPOINTS=[
 ('UCS',r'\b(?:ucs|unconfined compress(?:ive|ion) strengths?|uniaxial compressive strengths?)\b',PRESSURE),
 ('Compressive strength',r'\bcompressive strengths?\b',PRESSURE),
 ('Flexural strength',r'\bflexural strengths?\b',PRESSURE),
 ('Shear strength',r'\bshear strengths?\b',PRESSURE),
 ('Tensile strength',r'\btensile strengths?\b',PRESSURE),
 ('Strength',r'\bstrengths?\b',PRESSURE),
 ('Conductivity',r'\b(?:hydraulic conductivit(?:y|ies)|permeabilit(?:y|ies))\b',('m/s','cm/s','mm/s')),
 ('Carbonate content',r'\b(?:carbonate|calcite|caco[3₃])\s+(?:contents?|concentrations?|mass fraction|percentages?)\b',RATIO),
 ('Water absorption',r'\bwater absorption\b',RATIO),
 ('Porosity',r'\bporosit(?:y|ies)\b',RATIO),
 ('Crack closure',r'\b(?:crack (?:closure|healing|repair)|healing ratio|healing efficiency)\b',RATIO),
 ('Crack width',r'\b(?:crack widths?|width of (?:the )?crack)\b',('mm','cm','μm')),
 ('Erosion',r'\berosion (?:rates?|loss|reduction|resistance)\b',RATIO),
 ('Efficiency',r'\b(?:removal|conversion|energy|power conversion|storage|collection|recycling) efficienc(?:y|ies)\b',RATIO),
 ('Thermal conductivity',r'\bthermal conductivit(?:y|ies)\b',('W/(m·K)','W/(mK)','W/mK')),
 ('Specific capacity',r'\b(?:specific|discharge|reversible) capacit(?:y|ies)\b',('mAh/g','mAh/kg','Ah/g','Ah/kg')),
 ('Energy density',r'\benergy densit(?:y|ies)\b',('Wh/kg','kWh/kg','Wh/m3','kWh/m3')),
 ('Capacity retention',r'\bcapacity retention\b',RATIO),
 ('Precision',r'\bprecision\b',RATIO),
 ('Recall',r'\brecall\b',RATIO),
 ('F1 score',r'\bf1[\s-]?score\b',RATIO),
 ('Recycling rate',r'\brecycling rates?\b',RATIO),
 ('Accuracy',r'\baccuracy\b',RATIO),
 ('Cost',r'\b(?:costs?|price)\b',('USD','USD/kg','USD/m3')),
 ('GWP',r'\b(?:global warming potential|gwp|emissions?|carbon footprint)\b',
  tuple('kg CO2'+e+d for e in ('','e') for d in ('','/kg','/m3','/t'))),
 ('Energy',r'\b(?:energy (?:consumption|use|demand|savings?)|embodied energy)\b',
  tuple(u+d for u in ('MJ','kWh','kJ') for d in ('','/kg','/m3'))),
]
ENDPOINTS=[(metric,re.compile(pattern,re.I),units) for metric,pattern,units in ENDPOINTS]

def _unit(s):
    if re.fullmatch(FLOW,s):
        return re.match(r'(?:cm|mm|m)',s)[0]+'/s'
    s=re.sub(r'\s+','',s).replace('％','%').replace('µ','μ').replace('²','2').replace('³','3').replace('₂','2')
    return re.sub(r'kgCO2(?:-?(?:eq(?:uiv(?:alent)?)?\.?|e))?',lambda m:'kg CO2e' if 'e' in m[0] else 'kg CO2',s)

def _decimal(s):
    s=re.sub(r'^\(\s*('+DEC+r')\s*±\s*'+DEC+r'\s*\)',r'\1',s)
    if re.fullmatch(r'[+\-−]?'+POWER,s):
        s=re.sub(r'^([+\-−]?)10\s*\^?\s*',r'\g<1>1e',s)
    else:
        s=re.sub(r'\s*[×x·⋅⨯]\s*10\s*\^?\s*','e',s)
    s=re.sub(r'\s+','',s.translate(SUP_TO_ASCII)).replace(',','')
    if len(s)>96:return ''
    try:
        v=Decimal(s)
        if v and not Decimal('1e-40')<=abs(v)<=Decimal('1e40'):
            return ''
    except InvalidOperation:
        return ''
    return s

INDIRECT=re.compile(r'\b(?:thresholds?|criteria|criterion|limits?|requirements?|targets?|standard deviation|standard error|'
                    r'coefficients? of variation|margin of error|confidence interval|interquartile range|'
                    r'mean absolute error|root mean square error|uncertaint(?:y|ies)|upper bound|lower bound|'
                    r'specifications?|guidelines?|regulat(?:ions?|ory)|design value|cut[- ]off|'
                    r'predicted|prediction|estimated|hypothetical|assum(?:ed|ing))\b',re.I)
ATTRIBUTED=re.compile(r'(?:\b(?:reported|documented|observed|shown|given|presented|described|stated|present)\s+(?:(?:in|by|for)\s*(?:the literature|\[)|by\s+(?-i:[A-Z][a-z]+)\b)|'
                      r'\(\s*(?:19|20)\d{2}[a-z]?\s*\)\s+(?:(?:also|previously|similarly)\s+)?(?:found|report|investigat|observ|obtain|show|studied|examin)|'
                      r'\bet\s+al\.|(?:\[\d+[\d,\s–-]*\])\s+(?:found|report|observ|show)|\b(?:previous|earlier|prior) (?:studies|study|work|reports?)\b)',re.I)
BOUND=re.compile(r'(?:[<>≤≥]=?|(?:at least|at most|fewer than|lower than|higher than|more than|less than|above|below|exceed(?:ed|ing|s)?|greater than|under|over|up to|upwards of|as much as|no more than|a minimum of|not exceeding)\s*)\s*$',re.I)
RANGE_LEFT=re.compile(r'(?:(?:\brang(?:e[ds]?|ing)\s+(?:from|of)|\bbetween|\bvar(?:ied|ies)\s+from)\s*$|[0-9⁰¹²³⁴⁵⁶⁷⁸⁹]\s*(?:'+UNIT+r')?\s*(?:–|—|−|-|~|to\b)\s*$)',re.I)
RANGE_RIGHT=re.compile(r'^\s*(?:[–—−~-]|to\b)\s*\d',re.I)
FINAL=re.compile(r'\b(?:increas(?:ed|ing)|decreas(?:ed|ing)|rose|fell|grew|dropped|reduced|declined)\s+from\s+'
                 +NUM+r'(?:\s*(?:'+FLOW+r'|%|kPa|Pa|MPa))?(?:\s+of\s+(?:the\s+)?(?:untreated|initial|control)\s+\w+)?\s+to\s*$',re.I)
def _eligible(text,m):
    before,after=text[:m.start()],text[m.end():]
    if BOUND.search(re.sub(r'(?:approximately|about|roughly|[~≈])\s*$','',before,flags=re.I)):return False
    change=FINAL.search(before)
    if not change and (RANGE_LEFT.search(before) or RANGE_RIGHT.search(after)):return False
    if re.match(r'\s+of\s+(?:the\s+)?(?:untreated|initial|control)\s+\w+\s+to\s+\d',after,re.I):return False
    if re.search(r'\b(?:SD|SE|SEM|CV|CI|variance|error)\s*(?:=|of|:|was|is)?\s*$',before,re.I):return False
    if re.search(r'\b(?:varied|ranged|ranging)\s+from\s+',after,re.I):return False
    if re.search(r'(?:±|\+/-|[\d.][–—-]|[\d.]\s*[×x·⋅⨯]|[×x·⋅⨯]\s*10\s*\^?\s*[+⁺\-−⁻]?)\s*$',before):return False
    if re.search(r'\b10\s*[−⁻⁺]\s+$',before):return False
    if '±' in text[m.start():m.end()] and '±' not in m['value']:
        # With no parentheses, "a ± b × 10^c" does not give the central value's scale.
        error=text[m.end('value'):m.start('unit')].partition('±')[2].strip()
        if re.fullmatch(DEC,m['value']) and not re.fullmatch(DEC,error):return False
    # A range or group of limits is not an observation. A longitudinal
    # "rose from ... to ..." is kept only with explicit endpoint language.
    if re.search(r'\b(?:range(?:d|s)?|ranging|between|varied from)\b[^;]{0,75}$',before,re.I):return False
    if INDIRECT.search(re.split(r'[;.]|\b(?:whereas|while)\b',before)[-1][-90:]):return False
    if re.match(r'\s*(?:of\s+)?(?:threshold|limit|requirement|standard deviation|criterion|target|fiber content)\b',after,re.I):
        return False
    # Reject an isolated error or an orphaned tail of a number with a missing/unsupported exponent.
    if re.search(r'\d\s+$',before) and re.fullmatch(r'\d{3}',m['value']):return False
    return True

HYDRAULIC=('m/s','cm/s','mm/s')
VELOCITY=re.compile(r'\b(?:velocit(?:y|ies)|speeds?|(?:grouting|injection|flow|pumping|loading|infiltration|discharge|seepage)\s+rates?|flux)\b',re.I)
def _velocity(text,m):
    before=text[:m.start()]
    # Velocities and permeability coefficients can have identical units.
    if re.search(r'\bv\s*[=:]\s*$',before,re.I):return True
    local=re.split(r'[;,]|\b(?:hydraulic conductivity|permeability)\b',before,flags=re.I)[-1][-70:]
    if VELOCITY.search(local):return True
    return bool(re.match(r'\s+(?:as\s+)?(?:the\s+)?(?:grouting|injection|flow|pumping|loading|seepage)\s+(?:rates?|velocity)\b',text[m.end():],re.I))

def _metric(text,match,unit):
    options=[]
    a,b=match.span()
    for i,(metric,expr,units) in enumerate(ENDPOINTS):
        if unit not in units:continue
        for m in expr.finditer(text,max(0,a-118),min(len(text),b+80)):
            gap=text[m.end():a] if m.end()<=a else text[b:m.start()]
            if unit in HYDRAULIC:
                if VELOCITY.search(gap) or re.search(r'\b(?:difference|reduction|increment|change|increase|decrease)\s+of\s*$',gap,re.I):continue
                if m.start()>=b and not re.fullmatch(r'[\s()=:]*(?:(?:of|in|for|was|is|the|a|an|mean|average|peak|maximum|minimum)\b[\s()=:]*)*',gap,re.I):
                    continue
            if re.search(r'\b(?:e50|modulus|moduli|stiffness|strain|toughness|deformation|cohesion|load|stress|pressure|density)\b',gap,re.I):
                continue
            if INDIRECT.search(gap):continue
            if re.search(r',\s*(?:and|while|whereas)\b',gap,re.I) and m.start()>=b:continue
            if unit in PRESSURE and m.start()>=b:
                # Reject an applied pressure preceding a reported strength. A
                # direct unit-first phrase or a named exception can still match.
                exception=(re.search(r'\bexcept for\b',text[:a],re.I)
                           and re.search(r'\b(?:exhibited|showed|had)\b',gap,re.I))
                if re.search(r'\b(?:pressure|modulus|stress|load|stiffness|tested at)\b[^,;]{0,20}$',text[:a],re.I):
                    continue
                if not exception and not re.fullmatch(r'[\s()=:]*(?:(?:of|in|for|was|is|the|a|an|mean|average|peak|maximum|minimum)\b[\s()=:]*)*',gap,re.I):
                    continue
            if unit=='%':
                # Avoid binding an unrelated percentage to a nearby target or a preparation quantity.
                if len(gap)>46 or re.search(r'\b(?:and|or|but|of sand|contents?|fibe?rs?|cementation|by weight|dosage|efficienc\w*)\b|[,;%]',gap,re.I):
                    continue
                if m.start()>=b and re.sub(r'[\W_]+','',gap).lower() not in ('','of','in','higher','lower','calcium','ofcalcium'):
                    continue
                if m.start()>=b and re.match(r'\s*(?:by weight|of sand|efficiency|improvement|increase|decrease|reduction)',text[b:],flags=re.I):
                    continue
            if len(gap)>90 or ';' in gap or re.search(r'\b(?:whereas|while|respectively|confining|stress|pressure|load|concentration|ratio|dosage)\b',gap,re.I):
                continue
            adjusted=metric
            if re.search(r'\b(?:increase[ds]?|decrease[ds]?|reduc(?:ed|tion)|grew|rose|fell|improve[ds]?|higher|lower)\s+by\s*$',gap,re.I):
                adjusted+=' change'
            elif unit=='%' and re.search(r'\bby\s+(?:as much as\s*)?$|\b(?:increase|decrease|improvement|reduction)\b',gap,re.I):
                adjusted+=' change'
            # More specific phrase wins a tie over a shorter suffix.
            options.append((len(gap)+(10 if m.start()>b else 0),i,adjusted))
    return min(options)[-1] if options else ''

def _paired_metric(term, unit):
    names=[k for k,expr,allowed in ENDPOINTS if unit in allowed and expr.search(term)]
    return names[0] if names else ''

def _parallel(text, candidates, previous):
    """Handle two named outcomes given in order without generating sample labels."""
    if not re.search(r'\brespectively\b', text, re.I):return {}
    for (i,a),(j,b) in zip(enumerate(candidates),enumerate(candidates[1:],1)):
        if not re.fullmatch(r'\s*(?:,?\s*and|&)\s*', text[a.end():b.start()],re.I):continue
        first,second=_unit(a['unit']),_unit(b['unit'])
        if first==second:continue
        trailing=text[b.end():]
        linked=re.match(r'\s*(?:were\s+(?:achieved|found|reported|measured)\s+)?(?:for|in)\s+([^,;]{1,60}?)\s+and\s+([^,;]{1,60}?),?\s*respectively\b',trailing,re.I)
        if linked:
            one=_paired_metric(linked[1],first)
            two=_paired_metric(linked[2],second)
        elif (previous and re.search(r'\bcontrol\b.{0,50}\bvalues?\s+of\s*$',text[:a.start()],re.I)
              and re.match(r'\s*,?\s*respectively\b',trailing,re.I)
              and [item[1] for item in previous]==[first,second]):
            one,two=previous[0][0],previous[1][0]
        else:continue
        if one and two and one!=two:
            return {i:one,j:two}
    return {}

def _target(groups):
    """For multi-endpoint questions reserve review slots for the requested outcomes."""
    targets=set()
    for g in groups:
        primary=g[0].casefold()
        for name,expr,_ in ENDPOINTS:
            if expr.search(primary):
                targets.add(name)
                break
    if 'Compressive strength' in targets:targets.add('UCS')
    return targets

def _outcome_context(text,location,m,unit,previous=()):
    """Only reuse a clearly named endpoint within the immediate context."""
    if unit in HYDRAULIC:
        before=text[:m.start()]
        if (re.search(r'\b(?:permeability|hydraulic conductivity)\b',location,re.I)
                and re.search(r'\bk\s+(?:of|was|is|reached)\b|\bk\s*[=:]',before[-210:],re.I)
                and not VELOCITY.search(before[-210:])):
            return 'Conductivity'
        if (previous==[('Conductivity',unit)] and
                re.search(r'\bit\s+(?:was\s+)?(?:reduced|decreased|increased|fell|dropped|rose|declined)\b[^.;]{0,45}\bto\s*$',before,re.I)):
            return 'Conductivity'
    if unit!='%':return ''
    before=text[:m.start()]
    if (re.search(r'\b(?:carbonate|CaCO[3₃]) content\b',location,re.I)
            and (re.search(r'\b(?:highest|lowest)\s+content\s*[( ]*$',before,re.I)
                 or re.search(r'\b(?:highest|lowest)\s+content\b[^;]{0,114}\b(?:highest|lowest)\s*[( ]*$',before,re.I))):
        return 'Carbonate content'
    if re.search(r'\b(?:carbonate|CaCO[3₃]) content\s+(?:rose|increased|decreased|fell|dropped)\s+from\s+'+DEC+r'\s*%\s+to\s*$',before,re.I):
        return 'Carbonate content'
    return ''

def _short_note(text,m,carry=''):
    # A complete short sentence preserves paired endpoints and controls.
    if len(text)<=250 and len(text.split())<=30:
        result=text
    else:
        result=note(text,m.start())
    if carry:
        result+=' [Ordered outcomes identified in the preceding sentence. Verify both sentences.]'
    return result

def extract(source,body,abstract,groups,*,diagnostics=None):
    """Return review candidates only. Never infer material, scale or sample labels."""
    ranked=[]
    requested=_target(groups)
    focused=('UCS' in requested and 'Carbonate content' in requested) or requested=={'Conductivity'}
    for passages,kind in ((body,'Open full text'),(abstract,'Abstract only')):
        previous=[]
        last_location=''
        for text,location,table_note in passages:
            parent,_,number=location.rpartition(' · sentence ')
            carry=previous if number.isdigit() and last_location==parent+' · sentence '+str(int(number)-1) else []
            last_location=location
            previous=[]
            if not re.search(r'\d',text) or (not table_note and ATTRIBUTED.search(text)):continue
            lc=text.lower()
            measurements=[m for m in MEASURE.finditer(text) if _eligible(text,m)]
            connected=_parallel(text,measurements,carry)
            observed=[]
            for i,m in enumerate(measurements):
                unit=_unit(m['unit'])
                if unit in HYDRAULIC and _velocity(text,m):continue
                value=_decimal(m['value'])
                if not value:continue
                direct=connected.get(i) or _metric(text,m,unit)
                metric=direct or _outcome_context(text,location,m,unit,carry)
                if not metric:continue
                if metric=='Carbonate content' and re.search(r'\b(?:vaterite|aragonite|crystal phase|polymorph)\b',text+' '+location,re.I):continue
                previous.append((metric,unit))
                if focused and metric not in requested:continue
                excerpt=table_note or _short_note(text,m,i in connected and carry and bool(re.search(r'\bcontrol\b',text[:m.start()],re.I)))
                if metric=='Conductivity':
                    if not direct:
                        excerpt+=' [Check the preceding sentence for the outcome.]' if re.search(r'\bit\s+(?:was\s+)?(?:reduced|decreased|increased|fell|dropped|rose|declined)\b',text[:m.start()],re.I) else ' [Check the meaning of k in the named section.]'
                    if (not FINAL.search(text[:m.start()]) and
                        re.search(r'\b(?:untreated|unmodified|baseline)\b[^,;.]{0,45}$',text[:m.start()],re.I)):
                        excerpt+=' [Baseline value. Check its role before inclusion.]'
                observed.append(dict(
                    doi=source['doi'],title=source['title'],year=source['year'],locator=location,
                    label='',product='',scale='',metric=metric,value=value,
                    unit=unit,basis='',note=excerpt,source_id=source['id'],source=kind,status='Pending'))
            paired=len({r['metric'] for r in observed if r['metric'] in requested})>=2
            for row in observed:
                score=sum(any(x.lower() in lc for x in g) for g in groups)
                if row['metric'] in requested:score+=8
                if paired:score+=10
                if table_note:score+=25
                if row['metric']=='Conductivity' and kind=='Open full text':score+=4
                if re.search(r'\bconclusions?\b',location,re.I):score-=1
                ranked.append((score*2+int(kind=='Open full text'),row, bool(table_note)))
                if len(ranked)>=350:break
            if len(ranked)>=350:break
    # Resolve neither full text/abstract unit disagreements nor numerically
    # similar conditions. Flag conflicting magnitudes even below the display cap.
    pressures={}
    for _,r,_ in ranked:
        if r['unit'] in PRESSURE:
            key=r['metric'], Decimal(r['value'])
            pressures.setdefault(key,set()).add(r['unit'])
    alerts=[]
    if any(len(u)>1 for u in pressures.values()):
        alerts.append('Equal numbers occur in different pressure units. Inspect the original table and text before comparing.')
    out=[]
    unique=set()
    table_locations=set()
    for _,r,is_table in sorted(ranked,key=lambda x:-x[0]):
        key=r['metric'],Decimal(r['value']),r['unit']
        if is_table:
            if (key,r['locator']) in table_locations:continue
            table_locations.add((key,r['locator']))
        elif key in unique:continue
        unique.add(key)
        if len(out)>=12:
            alerts.append('Only the first 12 ranked candidates are shown. Inspect the source for additional measurements.')
            break
        if r['unit'] in PRESSURE and len(pressures[key[:2]])>1:
            r['note']+=' [Pressure unit conflict]'
        out.append(r)
    if alerts and diagnostics is not None:
        diagnostics.append('Check '+source['id']+'. '+' '.join(alerts))
    return out

