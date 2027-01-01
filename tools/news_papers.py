"""List new ABA papers from PubMed (NCBI E-utilities): news_papers.py [days=3]  -> JSON on stdout. Papers already in docs/news.json are left out."""
import json, re, sys, time, urllib.parse, urllib.request, datetime as dt
import xml.etree.ElementTree as ET
from pathlib import Path
days = int(sys.argv[1]) if len(sys.argv) > 1 else 3
Q = '''"applied behavior analysis"[tiab] OR "J Appl Behav Anal"[jour] OR "Behav Anal Pract"[jour] OR "J Exp Anal Behav"[jour] OR "Perspect Behav Sci"[jour]
 OR "Anal Verbal Behav"[jour] OR "functional communication training"[tiab] OR "discrete trial training"[tiab] OR "behavior analyst"[tiab] OR "behavior analysts"[tiab]
 OR "differential reinforcement"[tiab] OR "token economy"[tiab] OR "functional analysis of problem behavior"[tiab] OR "behavioral skills training"[tiab]
 OR "single-case experimental design"[tiab] OR "naturalistic developmental behavioral intervention"[tiab] OR "early intensive behavioral intervention"[tiab]'''
E = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/'
def get(path, **q):
    for k in range(4):
        try:
            with urllib.request.urlopen(E + path + '?' + urllib.parse.urlencode(q), timeout=40) as r: return r.read()
        except Exception as e:
            if k == 3: raise
            time.sleep(2 + 2 * k)
seen = (Path(__file__).resolve().parent.parent / 'docs/news.json')
seen = seen.read_text(encoding='utf-8') if seen.exists() else ''
ids = json.loads(get('esearch.fcgi', db='pubmed', term=' '.join(Q.split()), datetype='edat', reldate=days, retmax=60, retmode='json'))['esearchresult']['idlist']
out = []
if ids:
    for a in ET.fromstring(get('efetch.fcgi', db='pubmed', id=','.join(ids), retmode='xml')).iter('PubmedArticle'):
        t = lambda p: ' '.join(''.join(x.itertext()) for x in a.findall(p)).strip()
        doi = next((x.text for x in a.findall('.//PubmedData/ArticleIdList/ArticleId') if x.get('IdType') == 'doi'), '')
        pmid = t('.//MedlineCitation/PMID')
        if (doi and doi in seen) or f'/{pmid}' in seen: continue
        out.append(dict(pmid=pmid, doi=doi, url=('https://doi.org/' + doi) if doi else f'https://pubmed.ncbi.nlm.nih.gov/{pmid}/', title=t('.//ArticleTitle'), journal=t('.//Journal/ISOAbbreviation'),
            authors=[t_ for t_ in (x.findtext('LastName') for x in a.findall('.//Author')) if t_][:3], types=[x.text for x in a.findall('.//PublicationType')], abstract=t('.//Abstract/AbstractText')[:2500]))
print(json.dumps(out, ensure_ascii=False, indent=1))
