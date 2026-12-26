"""Live discovery. Queries and article identifiers are the only outgoing data."""
from queue import SimpleQueue, Empty
from threading import Thread, Event, BoundedSemaphore
from xml.etree import ElementTree as ET
from datetime import datetime, timezone
from http.client import HTTPException
import json
import re
import ssl
import time
import unicodedata
from urllib.error import HTTPError
from urllib.parse import urlencode, quote, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, HTTPSHandler

from lit_extract import plain, lines, extract, open_sections, note, valid_doi

EUROPE = 'https://www.ebi.ac.uk/europepmc/webservices/rest/'
CROSSREF = 'https://api.crossref.org/works'
CLOUD = 'https://pmc-oa-opendata.s3.amazonaws.com/'
MAX_SOURCES = 20
MAX_FULLTEXT = 6
_READERS = BoundedSemaphore(3)
_FULLTEXT_SECONDS = 20
MAX_HITS = 35
MAX_BYTES = 6_000_000

# These are query equivalents, never observations or sample studies.
MICP = ('MICP', 'microbially induced carbonate precipitation',
        'microbially induced calcium carbonate precipitation',
        'microbially induced calcite precipitation',
        'microbial induced carbonate precipitation')
TERMS = [
 (r'微生物(?:诱导|介导)?(?:的)?(?:碳酸钙|方解石|碳酸盐)(?:沉淀|矿化)|\bmicp\b|\bmicrob(?:ial(?:ly)?|e)[\s-]+induced[\s-]+(?:calcium[\s-]+)?(?:carbonat[e]|calcite)[\s-]+precipitation\b', MICP),
 (r'\b(?:hydraulic conductivity|permeability)\b', ('hydraulic conductivity','permeability')),
 (r'\b(?:carbon footprint|carbon emissions|global warming potential|gwp)\b', ('carbon footprint','carbon emissions','GWP')),
 (r'\b(?:crack healing|crack repair|crack closure)\b', ('crack healing','crack repair','crack closure')),
 (r'\b(?:calcium carbonate content|caco3 content|carbonate content)\b', ('carbonate content','CaCO3 content')),
 (r'\b(?:fly ash)\b', ('fly ash',)),
 (r'碳酸钙沉淀|碳酸盐沉淀', ('carbonate precipitation','calcite precipitation')),
 (r'粉煤灰', ('fly ash',)),
 (r'修复', ('repair','healing')),
 (r'无侧限抗压强度|\bucs\b|\bunconfined compressive strength\b', ('UCS','unconfined compressive strength')),
 (r'抗压强度|\bcompressive strength\b', ('compressive strength','UCS')),
 (r'固化砂土|固化砂|胶结砂', ('sand','biocemented sand','cemented sand')),
 (r'再生混凝土', ('recycled concrete',)),
 (r'混凝土', ('concrete',)), (r'砂浆', ('mortar',)), (r'水泥', ('cement',)),
 (r'裂缝修复|裂缝愈合|裂缝自愈', ('crack healing','crack repair','crack closure')),
 (r'裂缝|裂纹', ('crack','cracks')), (r'自修复|自愈合', ('self healing',)),
 (r'粘土|黏土', ('clay',)), (r'沙漠|荒漠', ('desert',)),
 (r'砂土|砂子|沙土|沙子|砂', ('sand','sandy soil')),
 (r'土壤|土体|地基', ('soil','soils')), (r'抗剪强度', ('shear strength',)),
 (r'弯曲强度|抗折强度', ('flexural strength',)), (r'抗拉强度', ('tensile strength',)),
 (r'强度', ('strength','UCS')), (r'耐久性|耐久', ('durability',)),
 (r'碳酸钙含量|碳酸盐含量', ('carbonate content','CaCO3 content')),
 (r'碳酸钙|方解石', ('calcium carbonate','calcite','CaCO3')),
 (r'渗透系数|渗透性|水力传导度', ('hydraulic conductivity','permeability')),
 (r'抗侵蚀|侵蚀|防风固沙|水土流失', ('erosion','erosion resistance')),
 (r'固沙|固化|加固|胶结', ('stabilization','reinforcement','cementation','treatment')),
 (r'孔隙率', ('porosity',)), (r'吸水率', ('water absorption',)),
 (r'现场|原位', ('field','in situ')), (r'中试', ('pilot',)),
 (r'工业化|产业化|规模化|放大', ('scale up','industrial','large scale')),
 (r'生命周期|全生命周期', ('life cycle','LCA')),
 (r'碳排放|碳足迹|温室气体|全球变暖潜势', ('carbon footprint','emissions','GWP')),
 (r'成本|造价|经济性', ('cost','costs','economic')), (r'能源消耗|能耗|能源', ('energy',)),
 (r'环境影响', ('environmental impact',)), (r'环境', ('environmental',)),
 (r'生物制造', ('biomanufacturing',)), (r'生物基', ('bio based','biobased')),
 (r'生物矿化', ('biomineralization',)), (r'生物水泥', ('biocement','biocementation')),
 (r'玻璃', ('glass',)), (r'塑料', ('plastic','plastics')), (r'微塑料', ('microplastics',)),
 (r'废旧|再生|回收|废弃', ('recycled','waste')),
 (r'建筑材料|建材', ('building materials','construction materials')),
 (r'材料', ('material','materials')), (r'污水|废水', ('wastewater',)),
 (r'水质', ('water quality',)), (r'水处理', ('water treatment',)),
 (r'重金属', ('heavy metal','heavy metals')), (r'空气污染', ('air pollution',)),
 (r'气候变化', ('climate change',)), (r'可再生能源', ('renewable energy',)),
 (r'太阳能|光伏', ('solar','photovoltaic')), (r'风电', ('wind power',)),
 (r'储能', ('energy storage',)), (r'锂离子电池|锂电池', ('lithium ion battery','lithium batteries')),
 (r'电池', ('battery','batteries')), (r'热导率|导热系数', ('thermal conductivity',)),
 (r'机器学习', ('machine learning',)), (r'人工智能', ('artificial intelligence',)),
 (r'深度学习', ('deep learning',)), (r'建模|模型', ('model','models')),
 (r'预测', ('prediction','predicting')), (r'准确率|精度', ('accuracy',)),
 (r'农业', ('agriculture',)), (r'作物', ('crop','crops')),
 (r'水稻', ('rice',)), (r'小麦', ('wheat',)), (r'产量', ('yield',)),
 (r'食品', ('food',)), (r'包装', ('packaging',)), (r'降解', ('degradation',)),
 (r'运输|交通', ('transport','transportation')), (r'建筑', ('building','buildings')),
 (r'教育', ('education',)), (r'学习成绩|学业成绩', ('academic achievement','academic performance')),
 (r'生态系统', ('ecosystem','ecosystems')), (r'水污染', ('water pollution',)),
 (r'水资源', ('water resources',)), (r'污泥', ('sludge',)),
 (r'土壤改良|土体改良', ('soil improvement','soil stabilization')),
 (r'可持续性|可持续', ('sustainability','sustainable',)),
 (r'比容量', ('specific capacity',)), (r'能量密度', ('energy density',)),
 (r'循环寿命', ('cycle life',)), (r'回收率', ('recycling rate','recovery rate')),
 (r'效率', ('efficiency',)), (r'城市', ('urban',)), (r'绿色屋顶', ('green roof','green roofs')),
]
STOP = frozenset(('what which when where why how does do did can should could may would are were is was '
 'to and in on with of by for from at over about under as between or versus vs a an the any other these '
 'it those that this their be been have has there some please examine investigate determine find show give '
 'me quantitative compare comparing compared changes change affects affect affecting influences influence '
 'effects effect impact impacts role relationship research papers paper published reports reported values '
 'value studies study articles evidence review literature data results result question average improve '
 'improves improving improved enhancement enhance on obtained using treated based used use measured '
 'measurements new different much more many high higher low lower range observed does help us known '
 'recent latest years past last describe assess most performance properties typical usually findings report '
 'achieved treatment reach achieve increase increases increased decreased '
 'reduces reduce reduced differences vary variation varies level levels terms use utilizing important '
 'per support indicate available').split())
CH_STOP = re.compile(r'用于|处理|评价|怎么样|研究问题|发表|以来|目前|可靠|表明|表征|发现|知道|想看|帮我|请问|哪些|使用|采用|应用|如何|怎样|通过|与否|是否|提高|增强|改变|达到|多少|怎样|什么|'
                     r'有何|对于|影响|效果|性能|研究|比较|关系|相关|文献|数据|整理|总结|不同|方式|之间|进行了?|'
                     r'可否|可以|能否|技术|方法|最高|平均|水平|变化|分析|问题|最大|改善|提升|作用|'
                     r'主要|要求|已发表|情况|给出|证据|查找|最新|结果|关于|报告|大小|如何|测得|为例|'
                     r'[的了与和对在有中及用为下是把能吗哪将或请会能后做来从前]|[「」『』·]')
WORD = re.compile(r'[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-z0-9À-ÖØ-öø-ÿ]*|[\u4e00-\u9fff]+|[^\W\d_]+')
DOMAIN = re.compile(r'\b(?:carbonat\w*|calcit\w*|cement\w*|biocement\w*|minerali[sz]\w*|soil|sand|'
                    r'concrete|mortar|grout\w*|caco3)\b', re.I)
EXPLICIT_MICP = re.compile(r'\b(?:micp|microb\w*.{0,26}(?:carbonat\w*|calcit\w*).{0,14}precipitation)\b', re.I)

def terms(question):
    if not isinstance(question, str) or not question.strip() or len(question) > 1000:
        raise ValueError('Enter one research question or a few keywords, up to 1,000 characters.')
    text = ' ' + unicodedata.normalize('NFKC',question).lower() + ' '
    # Latin abbreviations may be surrounded directly by Chinese words.
    text = re.sub(r'(?<=[\u4e00-\u9fff])(?=[a-z])|(?<=[a-z])(?=[\u4e00-\u9fff])',' ',text)
    groups = []
    # Resolve a longer term before a Chinese substring (for example, mortar vs sand).
    found=[]
    for pattern,equivalents in TERMS:
        for m in re.finditer(pattern,text):
            found.append((m.start(),m.end(),equivalents))
    for start,end,equivalents in sorted(found,key=lambda item:item[0]-item[1]):
        if '\0' not in text[start:end]:
            if equivalents not in groups:groups.append(equivalents)
            text=text[:start]+'\0'*(end-start)+text[end:]
    text=text.replace('\0',' ')
    text=CH_STOP.sub(' ',text)
    for token in WORD.findall(text):
        if token in STOP or len(token)<2 or token in ('co','of','or','and','not'):
            continue
        if len(token) > 70:
            raise ValueError('Shorten the search terms or separate them with spaces.')
        if not any(token in (s.lower() for s in g) for g in groups):
            groups.append((token,))
    if not groups:
        raise ValueError('Specify a research topic, material or outcome in the question.')
    if MICP in groups:
        groups.remove(MICP)
        groups.insert(0,MICP)
    return groups

def _query(groups):
    return ' AND '.join('('+' OR '.join('TITLE_ABS:"'+t+'"' for t in g)+')' for g in groups)

def _rankgroups(groups):
    # A bounded literal search avoids transmitting entire free-text prompts.
    tokens=[]
    for g in groups:
        if len(tokens)==6 or len(_query(tokens+[g]))>1200:
            break
        tokens.append(g)
    return tokens

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class Withdrawn(ValueError):
    pass

class DiscoveryError(ValueError):
    """Index or approved open-article interface unavailable."""

def _get(url, timeout):
    parsed = urlsplit(url)
    if (parsed.scheme!='https' or parsed.netloc not in ('www.ebi.ac.uk','api.crossref.org','pmc-oa-opendata.s3.amazonaws.com')
            or len(url)>4800):
        raise DiscoveryError('Unsupported literature service request.')
    request=Request(url,headers={'User-Agent':'MICP-Atlas/2.0 (desktop research workbench)',
                                 'Accept':'application/json, application/xml, text/xml'})
    deadline = time.monotonic()+timeout
    try:
        opener=build_opener(NoRedirect(),HTTPSHandler(context=ssl.create_default_context()))
        with opener.open(request,timeout=timeout) as response:
            output=bytearray()
            while True:
                block=response.read1(65536)
                if not block:
                    return bytes(output)
                output.extend(block)
                if len(output)>MAX_BYTES:
                    raise DiscoveryError('Response exceeded the size limit.')
                if time.monotonic()>deadline:
                    raise DiscoveryError('The service timed out.')
    except HTTPError as exc:
        exc.close()
        if exc.code==429:
            raise DiscoveryError('Request limit reached. Try again later.') from None
        raise DiscoveryError(f'Service returned HTTP {exc.code}.') from None
    except (OSError,HTTPException) as exc:
        raise DiscoveryError('Network or TLS error. Check connectivity and try again.') from exc

def _index(url,timeout=10):
    try:
        response=json.loads(_get(url,timeout))
        if not isinstance(response,dict):
            raise TypeError
        return response
    except DiscoveryError:
        raise
    except (ValueError,TypeError,RecursionError):
        raise DiscoveryError('Unexpected index response.') from None

def _record(title,doi,year,abstract,provider,pmid='',pmcid='',license='',oa=False):
    title,doi=plain(title)[:1500],valid_doi(doi)
    year=plain(str(year))
    if not re.fullmatch(r'[1-9][0-9]{3}',year):
        year=''
    if not re.fullmatch(r'[0-9]{1,16}',str(pmid)):
        pmid=''
    if not re.fullmatch(r'PMC[0-9]{1,16}',str(pmcid)):
        pmcid=''
    if not title or not re.search(r'\w',title) or not (doi or pmid or pmcid):
        return None
    if pmcid and oa:
        url='https://pmc.ncbi.nlm.nih.gov/articles/'+pmcid+'/'
    elif doi:
        url='https://doi.org/'+quote(doi,safe='/():-._;')
    elif pmid:
        url='https://pubmed.ncbi.nlm.nih.gov/'+str(pmid)+'/'
    else:
        url='https://europepmc.org/articles/'+pmcid
    if len(url)>1800:
        return None
    return dict(title=title,doi=doi,year=year,url=url,provider=provider,license=plain(license)[:120],
                pmid=str(pmid),pmcid=pmcid,_open=bool(pmcid and oa),_abstract=plain(abstract)[:18000])

def _notice(record, item):
    """Use only explicit provider fields or notice-like titles. Never guess a status from the abstract."""
    types=item.get('pubTypeList')
    types=types.get('pubType',[]) if isinstance(types,dict) else []
    if isinstance(types,str):types=[types]
    tags={v.strip().casefold() for v in types if isinstance(v,str)} if isinstance(types,list) else set()
    if str(item.get('isRetracted','')).upper() in {'Y','TRUE'} or 'retracted publication' in tags:
        return 'Europe PMC marks this record as retracted. Check the linked publication and its notice.'
    for kind in ('retraction of publication','expression of concern','published erratum','corrected and republished article'):
        if kind in tags:
            return 'Europe PMC publication type: '+kind+'. Check the notice and the version it covers.'
    match=re.match(r'^\s*[\[(]?\s*((?:editorial\s+)?expression of concern|(?:author |publisher )?correction|retraction(?: notice)?|withdrawal|withdrawn|retracted|corrigendum|erratum)\s*(?:[:：\]\)–—-]|\b(?:to|for)\b|$)',record['title'],re.I)
    if match:
        return 'The title begins with a possible publication notice ('+match[1]+'). Verify its scope and the article version.'
    return ''

def _europe(query):
    data=_index(EUROPE+'search?'+urlencode(dict(query=query,format='json',resultType='core',pageSize=MAX_HITS)))
    try:
        count=int(data['hitCount'])
        items=data['resultList'].get('result',[])
        if count<0 or not isinstance(items,list) or (count and not items):
            raise TypeError
        records=[]
        for item in items[:MAX_HITS]:
            if not isinstance(item,dict):
                continue
            rec=_record(item.get('title'),item.get('doi'),item.get('pubYear'),item.get('abstractText'),
                        'Europe PMC',item.get('pmid'),item.get('pmcid'),item.get('license'),
                        item.get('isOpenAccess')=='Y')
            if rec:
                notice=_notice(rec,item)
                if notice:rec['notice']=notice
                records.append(rec)
        return count, records
    except (KeyError,AttributeError,ValueError,TypeError):
        raise DiscoveryError('Unrecognized Europe PMC response.') from None

def _crossref(text):
    data=_index(CROSSREF+'?'+urlencode({'query.bibliographic':text,'rows':MAX_HITS,
        'select':'DOI,title,published,abstract','filter':'type:journal-article'}))
    try:
        message=data['message']
        count=int(message['total-results'])
        items=message['items']
        if not isinstance(items,list) or count<0:
            raise TypeError
        records=[]
        for item in items[:MAX_HITS]:
            if not isinstance(item,dict):
                continue
            title=item.get('title')
            if not isinstance(title,list) or not title:
                continue
            try:
                year=item['published']['date-parts'][0][0]
            except (IndexError,KeyError,TypeError):
                year=''
            rec=_record(title[0],item.get('DOI'),year,item.get('abstract'),'Crossref')
            if rec:
                notice=_notice(rec,item)
                if notice:rec['notice']=notice
                records.append(rec)
        return count, records
    except (KeyError,AttributeError,ValueError,TypeError):
        raise DiscoveryError('Unrecognized Crossref response.') from None

def _hit(t,text):
    if re.search(r'[\u4e00-\u9fff]',t):
        return t.lower() in text
    return bool(re.search(r'(?<!\w)'+re.escape(t.lower()).replace(r'\ ',r'[-\s]+')+r's?(?!\w)',text))

def _screen(items,groups):
    candidates=[]
    for record in items:
        title=record['title'].lower()
        body=title+' '+record['_abstract'].lower()
        if MICP in groups and not (EXPLICIT_MICP.search(body) and DOMAIN.search(body)):
            continue
        # Crossref returns fuzzy matches. A record must still match the requested subject.
        hits=sum(any(_hit(t,body) for t in g) for g in groups)
        if record['provider']=='Crossref' and hits<len(groups):
            continue
        score=hits*4 + sum(any(_hit(t,title) for t in g) for g in groups)
        score+=2*bool(record['_abstract']) + int(record['_open'])
        candidates.append((score,record))
    results=[]
    for _,r in sorted(candidates,key=lambda x:-x[0]):
        other=None
        for existing in results:
            ids=[(r[k],existing[k]) for k in ('doi','pmid','pmcid') if r[k] and existing[k]]
            if any(left!=right for left,right in ids):continue
            same_title=(r['year']==existing['year'] and re.sub(r'\W','',r['title'].casefold())==
                        re.sub(r'\W','',existing['title'].casefold()))
            if ids or same_title:
                other=existing
                break
        if other is not None:
            if r.get('notice') and (not other.get('notice') or 'marks this record as retracted' in r['notice']):
                other['notice']=r['notice']
        elif len(results)<MAX_SOURCES:
            results.append(r)
    for r in results:
        if r.get('notice'):r['_open']=False
    return results

def _versions(pmcid):
    raw=_get(CLOUD+'?'+urlencode({'list-type':'2','prefix':pmcid+'.','delimiter':'/'}),5)
    if b'<!ENTITY' in raw.upper() or b'\0' in raw:
        raise DiscoveryError('Invalid version response.')
    try:
        listing=ET.fromstring(raw)
    except (ET.ParseError,LookupError) as exc:
        raise DiscoveryError('Invalid version response.') from exc
    versions=[]
    for element in listing.findall('{*}CommonPrefixes/{*}Prefix'):
        m=re.fullmatch(re.escape(pmcid)+r'\.([1-9][0-9]{0,5})/',element.text or '')
        if m:versions.append(int(m[1]))
    return versions

def _load(record):
    pmcid=record['pmcid']
    if not record['_open'] or not re.fullmatch(r'PMC[0-9]{1,16}',pmcid):
        raise ValueError('An open article identifier is required.')
    try:
        versions=_versions(pmcid)
        if not versions:raise DiscoveryError('No public version listed.')
        version=max(versions)
        key=f'{pmcid}.{version}'
        base=CLOUD+key+'/'+key
        meta=_index(base+'.json',5)
        if meta.get('pmcid')==pmcid and meta.get('is_retracted') is True:
            raise Withdrawn('Retracted article.')
        if (meta.get('pmcid')!=pmcid or meta.get('version')!=version or
            meta.get('is_pmc_openaccess') is not True or meta.get('is_retracted') is not False or
            (record['doi'] and meta.get('doi') and valid_doi(meta['doi'])!=record['doi'])):
            raise ValueError('Ineligible or mismatched open article.')
        raw=_get(base+'.xml',6)
        provider='Europe PMC · PMC Open Access v'+str(version)
        license=plain(meta.get('license_code'))[:120]
    except DiscoveryError:
        # Public Europe PMC fullTextXML is only attempted for indexed open articles.
        raw=_get(EUROPE+pmcid+'/fullTextXML',6)
        provider='Europe PMC · Open XML'
        license=''
    return open_sections(raw,record),provider,license

def _retrieve(sources,progress,warnings):
    targets=[s for s in sources if s['_open']]
    if not targets:return {}
    if len(targets)>MAX_FULLTEXT:
        warnings.append(f'Open XML was requested for the first {MAX_FULLTEXT} eligible matches. Other records use their public index entries.')
    targets=targets[:MAX_FULLTEXT]
    progress(f'Checking {len(targets)} open articles for reported outcomes…')
    # Only the calling thread can apply results to a project. A timed-out
    # read on a remote server must not keep the Windows process alive at exit.
    pending={r['id']:r for r in targets}
    stop=Event()
    finished=SimpleQueue()
    results={}
    missed=[]
    end=time.monotonic()+_FULLTEXT_SECONDS
    def read_article(snapshot):
        while not stop.is_set() and time.monotonic()<end:
            if not _READERS.acquire(timeout=.1):
                continue
            try:
                if stop.is_set() or time.monotonic()>=end:
                    return
                value=_load(snapshot)
            except Exception as exc:
                finished.put((snapshot['id'],None,exc))
            else:
                finished.put((snapshot['id'],value,None))
            finally:
                _READERS.release()
            return
    try:
        for r in targets:
            Thread(target=read_article,args=(dict(r),),daemon=True).start()
        while pending and time.monotonic()<end:
            try:
                key,value,error=finished.get(timeout=max(0,min(.5,end-time.monotonic())))
            except Empty:
                pass
            else:
                record=pending.pop(key)
                if error is None:
                    results[key]=value
                elif isinstance(error,Withdrawn):
                    record['notice']='PMC Open Access metadata marks this record as retracted. Check the publication and its notice.'
                elif isinstance(error,(ValueError,OSError,RecursionError)):
                    missed.append(key)
                else:
                    raise error
            progress(f'Checked {len(targets)-len(pending)} of {len(targets)} open articles…')
        missed.extend(record['id'] for record in pending.values())
    finally:
        stop.set()
    if missed:
        warnings.append('Open XML unavailable or not verifiable for '+', '.join(sorted(missed))+'. Only public index material was used for these sources.')
    return results

def search(question,progress=None):
    """Resolve one topic from current public services. Never access a local dataset."""
    progress=progress or (lambda msg:None)
    all_groups=terms(question)
    groups=_rankgroups(all_groups)
    warnings=[]
    if len(groups)<len(all_groups):
        warnings.append('The question was shortened for the index. Check the terms used or submit a more focused question.')
    if len(groups)==1:
        warnings.append('A broad topic can include different study settings. Use a specific outcome or material for a narrower search.')
    started=datetime.now(timezone.utc).isoformat(timespec='seconds')
    strategy=_query(groups)
    index='Europe PMC'
    progress('Searching Europe PMC for public citations and abstracts…')
    valid=False
    try:
        count,items=_europe(strategy)
        valid=True
        sources=_screen(items,groups)
    except DiscoveryError as error:
        warnings.append(f'Europe PMC unavailable. {error}')
        sources=[]
    if not sources:
        progress('Checking Crossref for matching publications…')
        fallback=' '.join(g[0] for g in groups)
        try:
            alt_count,alt_items=_crossref(fallback)
            secondary=_screen(alt_items,groups)
            if secondary or not valid:
                strategy='query.bibliographic = '+fallback
                index='Crossref'
                warnings.append('Crossref was used as a fallback. This index supplies citations and available abstracts only.')
                count,items,sources=alt_count,alt_items,secondary
            valid=True
        except DiscoveryError as error:
            warnings.append(f'Crossref unavailable. {error}')
    if not valid:
        raise DiscoveryError(' '.join(warnings)+' No live results could be retrieved. Retry or import your own evidence.')
    for i,record in enumerate(sources,1):
        record['id']='S'+str(i)
    full=_retrieve(sources,progress,warnings)
    progress('Checking reported values and their source locations…')
    rows=[]
    for record in sources:
        raw_abstract=record.pop('_abstract')
        record.pop('_open')
        if record.get('notice'):
            record.update(access='Metadata only',excerpt='',locator='Publication notice')
            warnings.append('Check '+record['id']+'. '+record['notice']+' Only the citation was retained.')
            continue
        abstract=lines(raw_abstract,'Abstract')
        body=None
        if record['id'] in full:
            body,record['provider'],license=full[record['id']]
            record['license']=license or record['license']
        record['access']='Open full text' if body is not None else 'Abstract only' if abstract else 'Metadata only'
        candidates=extract(record,body or [],abstract,groups,diagnostics=warnings)
        for row in candidates:
            row['id']='L'+str(len(rows)+1)
            rows.append(row)
        if candidates:
            record.update(excerpt=candidates[0]['note'], locator=candidates[0]['locator'])
        elif abstract or body:
            excerpt,location=(abstract or body)[0][:2]
            record.update(excerpt=note(excerpt),locator=location)
        else:
            record.update(excerpt='',locator='Citation')
    if not sources:
        warnings.append('No matching records were retained. Try fewer keywords or an English equivalent. No records were substituted.')
    elif not rows:
        warnings.append('No supported numeric outcome with an explicit unit was identified. Review the sources and add values manually.')
    return dict(query=' AND '.join(g[0] for g in groups),sources=sources,rows=rows,warnings=warnings,
                index=index,searched_at=started,strategy=strategy,matches=count,screened=len(items),retrieved=len(full))

