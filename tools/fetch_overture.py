"""Saves Karnataka health-related places from Overture Maps as JSON.
usage: python3 fetch_overture.py release/2026-12-16.0/ overture.json   (needs pyarrow, fsspec, aiohttp)"""
import sys,re,json,urllib.request,concurrent.futures as cf,fsspec,pyarrow.parquet as pq
B="https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/";rel,out=sys.argv[1:3]
x=urllib.request.urlopen(f"{B}?list-type=2&prefix={rel}theme=places/type=place/").read().decode()
h=fsspec.filesystem('https',client_kwargs={'trust_env':True});op=lambda k,s:pq.ParquetFile(h.open(B+k,block_size=s,cache_type='readahead'))
def groups(k):
    m=op(k,2**20).metadata;ix={m.row_group(0).column(j).path_in_schema:j for j in range(m.num_columns)};o=[]
    for g in range(m.num_row_groups):
        s=lambda c:m.row_group(g).column(ix[c]).statistics
        if s('bbox.xmin').min<78.6 and s('bbox.xmax').max>74 and s('bbox.ymin').min<18.5 and s('bbox.ymax').max>11.5: o.append((k,g))
    return o
def read(a):
    o=[]
    for r in op(a[0],2**22).read_row_group(a[1],columns=['names','bbox','confidence','addresses']).to_pylist():
        n=(r['names'] or {}).get('primary') or '';b=r['bbox'];ad=(r['addresses'] or [{}])[0] or {}
        if 74<b['xmin']<78.6 and 11.5<b['ymin']<18.5 and re.search('hospital|phc|chc|health|bbmp|institute',n,re.I):
            o.append([n,b['ymin'],b['xmin'],round(r['confidence'] or 0,2),ad.get('freeform') or '',ad.get('postcode') or ''])
    return o
with cf.ThreadPoolExecutor(16) as e: gs=[g for o in e.map(groups,re.findall(r'<Key>([^<]+parquet)</Key>',x)) for g in o]
with cf.ThreadPoolExecutor(6) as e: rows=[r for o in e.map(read,gs) for r in o]
json.dump(rows,open(out,'w'),ensure_ascii=False);print(len(rows))
