"""Builds facilities.json and places.json for Karnataka from openly licensed data only.
usage: python3 build_data.py NIN.parquet overture.json OUTDIR
NIN = national health facility registry (GODL-India). Positions marked OSM were read from OpenStreetMap (ODbL),
those marked OVT from Overture Maps places (CDLA-Permissive; fetch_overture.py), and reviewed by name.
Pincodes sit at the middle of the registry centres, or of the health places on Overture, that carry them."""
import json,re,sys,math,collections,difflib
import pyarrow.parquet as pq
nin,ovt,out=sys.argv[1:4]  # add -v to list dropped rows
D={'Bagalkot':'Bagalkote','Bangalore':'Bengaluru Urban','Bangalore Rural':'Bengaluru Rural','Belgaum':'Belagavi','Bellary':'Ballari','Bijapur':'Vijayapura','Chamarajanagar':'Chamarajanagara','Chikmagalur':'Chikkamagaluru','Gulbarga':'Kalaburagi','Mysore':'Mysuru','Shimoga':'Shivamogga','Tumkur':'Tumakuru'}
def km(a,b,c,d):
    r=math.radians;h=math.sin(r(c-a)/2)**2+math.cos(r(a))*math.cos(r(c))*math.sin(r(d-b)/2)**2
    return 12742*math.asin(math.sqrt(h))
class Grid:
    def __init__(s): s.g=collections.defaultdict(list)
    def add(s,a,b,v): s.g[int(a*10),int(b*10)].append((a,b,v))
    def near(s,a,b,R):  # R up to 10 km
        i,j=int(a*10),int(b*10)
        return sorted(((km(a,b,x,y),v) for p in(-1,0,1) for q in(-1,0,1) for x,y,v in s.g.get((i+p,j+q),()) if km(a,b,x,y)<=R),key=lambda t:t[0])
def clean(n):
    n=re.sub(r'(?<=[a-z])(CHC|PHC)\b','',re.sub(r'\s+',' ',n or '').strip())
    n=re.sub(r'\(?\b(24 ?[xX*/] ?7|FRU|UPHC|UCHC|UHC|PHC|CHC|PHU|TH|TLH|SDH|GGH|GH|DH)\b\)?','',n,flags=re.I)
    n=re.sub(r'\b(Primary Health Cent(er|re)|Community Health Cent(er|re)|Urban Health Cent(er|re)|Taluka?)\b','',n,flags=re.I)
    n=re.sub(r'\bMat\.? ?Hosp(ital)?\b\.?','Maternity Hospital ',n,flags=re.I)
    n=re.sub(r'\(all ?india.*','',n,flags=re.I)
    n=re.sub(r'\(\s*\)|\[\s*\]','',n);n=re.sub(r'\s+',' ',n).strip(' ,-.')
    return ' '.join(w if re.fullmatch(r'([A-Z]\.)+[A-Z]?\.?',w) else re.sub(r'[A-Za-z]+',lambda m:m[0].capitalize() if m[0].isupper() and len(m[0])>2 or m[0].islower() else m[0],w) for w in n.split())
T=pq.read_table(nin,columns=['health_facility_name','facility_type','state_name','district_name','taluka_name','pincode','xmin','ymin']).to_pylist()
rows=[];drop=collections.Counter()
for r in T:
    if (r['state_name'] or '').strip().lower()!='karnataka': continue
    raw=re.sub(r'\s+',' ',r['health_facility_name'] or '').strip();lat,lon=r['ymin'],r['xmin']
    if lat is None or not(11.5<lat<18.5 and 74<lon<78.65): drop['outside the state']+=1;continue
    if re.search(r'private unit|srs betta|gcr colony|speech and hearing',raw,re.I): drop['not a public hospital']+=1;continue
    d=(r['district_name'] or '').strip();rows.append(dict(raw=raw,n=clean(raw),ty=r['facility_type'],d=D.get(d,d),tk=(r['taluka_name'] or '').strip(),pin=str(r['pincode'] or '').split('.')[0].strip(),lat=lat,lon=lon))
ds=sorted({r['d'] for r in rows});assert len(ds)==30,ds
med={d:tuple(sorted(r[k] for r in rows if r['d']==d)[sum(r['d']==d for r in rows)//2] for k in('lat','lon')) for d in ds}
ok=[r for r in rows if km(r['lat'],r['lon'],*med[r['d']])<160];drop['far from own district']+=len(rows)-len(ok);rows=ok
# A row more than 45 km from the middle of its own taluk carries a wrong position.
tk=collections.defaultdict(list)
for r in rows: tk[r['d'],r['tk'].lower()].append(r)
far=[]
for (d,t),q in tk.items():
    c=[sorted(r[k] for r in q)[len(q)//2] for k in('lat','lon')]
    if t and len(q)>=8: far+=[(r['raw'],d,t,r['ty'],round(km(r['lat'],r['lon'],*c)),round(r['lat'],3),round(r['lon'],3),id(r)) for r in q if km(r['lat'],r['lon'],*c)>45]
drop['far from own taluk']=len(far);FAR={f[-1] for f in far};rows=[r for r in rows if id(r) not in FAR]
if '-v' in sys.argv: print(*[f[:-1] for f in far],sep='\n');print(sum(len(q) for (d,t),q in tk.items() if not t or len(q)<8),'rows without a usable taluk')
G=Grid()
Gd=G
for r in rows: G.add(r['lat'],r['lon'],r['d'])
def district(a,b):
    q=G.near(a,b,10)[:7];return collections.Counter(v for _,v in q).most_common(1)[0][0] if q else None
fac=[];LV=[Grid() for _ in range(6)]  # fac row: [level,name,district,lat,lon,24x7,note,source]
def add(l,n,a,b,src,d=None,h=0,note=''):
    LV[l].add(a,b,n);fac.append([l,n,d or district(a,b),round(a,5),round(b,5),h,note,src])
# Taluk level. The registry files many taluk hospitals as PHC, CHC or "Others"; their names give them away.
TH=r'\b(TH|TLH|SDH|GGH|GH)\b|\bTaluka? Hosp|G\.H\.|General Hospital'
fix={'Siragppa':'Siruguppa','Siddlaghatta':'Sidlaghatta','Hospet':'Hosapete','Gourib':'Gaurib','T Narasipur':'T. Narasipura','Krishnarajpet':'K. R. Pete','Krishnarajanagara':'K. R. Nagara','Heggadadevankote':'H. D. Kote','Supa':'Joida','Jaglur':'Jagalur','Chikkaayakanhalli':'Chikkanayakanahalli'}
# Registry rows whose position or name is wrong are replaced by these, found on the named open map.
TK=[('Gokak',16.16264,74.81499),('Hosakote',13.07702,77.80112),('Channapatna',12.65714,77.20396),('Karkala',13.21111,75.00086),('Kundapura',13.62926,74.69101),('Raibag',16.49084,74.77905),('Yelandur',12.05871,77.03278),('Surapura',16.52523,76.75413),('Sedam',17.17633,77.27803),('Honnavara',14.2773,74.4425),('Periyapatna',12.3374,76.1024),('Devanahalli',13.2572,77.7264),('K.G.F.',12.9542,78.2706)]
for n,a,b in TK: add(2,n+' Taluk Hospital',a,b,'OSM')
add(2,'Mudhol Taluk Hospital',16.3355,75.2846,'NIN')
for n,a,b in [('Magadi',12.9545,77.225),('Nelamangala',13.0987,77.3912),('Harapanahalli',14.7993,75.9936),('Nagamangala',12.8302,76.7594),('Shahapur',16.6932,76.8467),('Khanapur',15.6392,74.5056)]: add(2,n+' Taluk Hospital',a,b,'OVT')
used=set()
SP=r'women|district|maternity|all india|project|\bDH\b|medical|national'
for i,r in enumerate(sorted(rows,key=lambda r:r['ty']!='Sub-District Hospital')):
    if not(r['ty']=='Sub-District Hospital' or re.search(TH,r['raw'],re.I) and r['ty']!='SubCentre') or re.search(SP,r['raw'],re.I) and r['ty']!='Sub-District Hospital': continue
    used.add(id(r))
    n=re.sub(r'\b(Hospital|Hosp|General|Urban|FRU)\b|^G\.H\.','',r['n'],flags=re.I).strip(' ,-.')
    for a,b in fix.items(): n=re.sub('^'+a,b,n)
    if n=='Yadgir' or re.match('Sedam|Khanapur|Shahpur|Nagamangala',n) or n.startswith('Bagepalli') and r['lon']>77.8: continue
    if LV[2].near(r['lat'],r['lon'],3): continue
    add(2,n+' Taluk Hospital',r['lat'],r['lon'],'NIN',r['d'])
# District and medical college hospitals: a reviewed list, each position taken from OSM (or Overture where OSM has none).
H={'Bagalkote':(16.1658,75.66),'Belagavi':(15.8683,74.5097),'Ballari':(15.1441,76.9328),'Bidar':(17.9178,77.5146),'Vijayapura':(16.8283,75.6916),'Chamarajanagara':(11.9264,76.9440),'Chikkamagaluru':(13.3157,75.7755),'Chikkaballapura':(13.4375,77.7282),'Chitradurga':(14.2207,76.4062),'Davanagere':(14.4573,75.9148),'Dharwad':(15.464,75.0093),'Gadag':(15.4321,75.6345),'Kalaburagi':(17.3297,76.8401),'Hassan':(13.0042,76.1021),'Haveri':(14.7856,75.4024),'Madikeri':(12.4187,75.742),'Kolar':(13.1291,78.1343),'Koppal':(15.3484,76.1774),'Mandya':(12.5257,76.9001),'Raichur':(16.2232,77.3572),'Ramanagara':(12.7223,77.2832),'Shivamogga':(13.9325,75.5669),'Tumakuru':(13.3392,77.0976),'Udupi':(13.33402,74.7423),'Karwar':(14.8163,74.1288),'Yadgir':(16.7523,77.1384),'Mysuru':(12.3504,76.6277)}
HD={'Madikeri':'Kodagu','Karwar':'Uttara Kannada'}
nm={'Davanagere':'Chigateri District Hospital, Davanagere','Kolar':'SNR District Hospital, Kolar','Shivamogga':'McGann District Hospital, Shivamogga'}
S={'Chamarajanagara':'NIN','Raichur':'NIN','Vijayapura':'OVT','Mandya':'OVT','Kolar':'OVT','Bidar':'OVT'}
for c,(a,b) in H.items(): add(3,nm.get(c,'District Hospital, '+c),a,b,S.get(c,'OSM'),HD.get(c,c))
for n,a,b in [('Wenlock District Hospital, Mangaluru',12.8669,74.8414),('K C General Hospital, Malleshwaram',12.9965,77.5686),('Jayanagar General Hospital',12.9253,77.5916),('Sir C V Raman General Hospital, Indiranagar',12.9834,77.6437)]: add(3,n,a,b,'OSM')
for n,a,b in [('Victoria Hospital (BMCRI), Bengaluru',12.9637,77.5734),('Bowring and Lady Curzon Hospital, Bengaluru',12.983,77.6034),('K R Hospital (MMCRI), Mysuru',12.31339,76.64973),('KMC-RI (KIMS), Hubballi',15.36145,75.13263)]: add(4,n,a,b,'OSM')
add(4,'VIMS, Ballari',15.15432,76.89722,'NIN')
for c,n,note in [('Belagavi','BIMS, Belagavi',''),('Hassan','HIMS, Hassan',''),('Mandya','MIMS, Mandya',''),('Bidar','BRIMS, Bidar',''),('Raichur','RIMS, Raichur',''),('Shivamogga','SIMS, Shivamogga',''),('Gadag','GIMS, Gadag',''),('Kalaburagi','GIMS, Kalaburagi',''),('Koppal','Koppal Institute of Medical Sciences',''),('Chamarajanagara','CIMS, Chamarajanagara',''),('Madikeri','Kodagu Institute of Medical Sciences, Madikeri',''),('Karwar','Karwar Institute of Medical Sciences',''),('Chikkaballapura','Chikkaballapura Institute of Medical Sciences','new'),('Chikkamagaluru','Chikkamagaluru Institute of Medical Sciences','new'),('Chitradurga','Chitradurga Medical College Hospital','new'),('Haveri','Haveri Institute of Medical Sciences','new'),('Yadgir','Yadgir Institute of Medical Sciences','new')]: add(4,n,*H[c],S.get(c,'OSM'),HD.get(c,c),note=note)
for n,k,a,b,s in [("Kidwai Memorial Institute of Oncology, Bengaluru","cancer",12.9351,77.5966,'OSM'),("Sri Jayadeva Institute, Bengaluru","heart",12.9169,77.5986,'OSM'),("Sri Jayadeva Institute, Mysuru","heart",12.3427,76.6298,'OVT'),("Sri Jayadeva Institute, Kalaburagi","heart",17.3278,76.839,'OSM'),("Indira Gandhi Institute of Child Health, Bengaluru","child",12.9375,77.5914,'OSM'),("Institute of Nephro-Urology, Bengaluru","kidney",12.96203,77.57261,'OSM'),("Sanjay Gandhi Institute of Trauma and Orthopaedics, Bengaluru","trauma",12.936,77.5928,'OSM'),("Rajiv Gandhi Institute of Chest Diseases, Bengaluru","chest",12.9383,77.5911,'OVT'),("Vanivilas Hospital, Bengaluru","women",12.9616,77.5732,'OSM'),("HSIS Gosha Hospital, Bengaluru","women",12.98377,77.59969,'OSM'),("Cheluvamba Hospital, Mysuru","women",12.31389,76.64901,'OSM'),("Lady Goschen Hospital, Mangaluru","women",12.8649,74.8385,'OVT'),("Women and Children Hospital, Davanagere","women",14.4704,75.9216,'OSM'),("Minto Eye Hospital, Bengaluru","eye",12.9611,77.572,'OSM'),("DIMHANS, Dharwad","mind",15.4663,74.996,'OSM'),("NIMHANS, Bengaluru","mind",12.93966,77.59789,'OSM')]: add(5,n,a,b,s,note=k)
# CHC and PHC from the registry
skip=r'\b(DH|district hospital|all india|medical colleg|NIMHANS)\b'
def same(a,b): return difflib.SequenceMatcher(None,a.lower(),b.lower()).ratio()>.75
for want,l in (('Community Health Center',1),('Primary Health Centre',0),('Urban Health Centre',0),('Maternity Home',0)):
    for r in rows:
        if r['ty']!=want or id(r) in used or re.search(skip,r['raw'],re.I) or len(r['n'])<2: continue
        a,b=r['lat'],r['lon']
        if any(d<1 and same(v,r['n']) for d,v in LV[l].near(a,b,1)): drop['repeated']+=1;continue
        if l==1 and (LV[2].near(a,b,.15) or LV[3].near(a,b,.15)): drop['CHC row on a taluk hospital']+=1;continue
        if l==0 and re.search(r'\bCHC\b',r['raw']): continue
        add(l,r['n'],a,b,'NIN',r['d'],int(bool(re.search(r'24 ?[xX*/] ?7',r['raw']))),'urban' if want!='Primary Health Centre' and l==0 or re.search(r'\bU(PHC|HC|CHC)\b',r['raw']) else '')
base=collections.Counter(f[0] for f in fac)
# Urban centres the registry lacks, mostly in Bengaluru. Each is named as a public centre on the open map.
# (PMGSY's rural survey was tried here and left out: only about 1 in 8 of its extra "PHCs" could be confirmed.)
for l,n,a,b,s in [(0,'Agrahara Layout',13.0953,77.6275,'OVT'),(0,'Banashankari',12.923,77.5643,'OVT'),(0,'Devarajeevanahalli',13.0103,77.6112,'OSM'),(0,'Govindarajanagar Maternity Home',12.964,77.5189,'OVT'),(0,'Halasuru',12.9788,77.6265,'OSM'),(0,'Koramangala',12.9503,77.618,'OSM'),(0,'Kumaraswamy Layout',12.9055,77.5632,'OSM'),(0,'Mallasandra',13.0537,77.5017,'OVT'),(0,'Mattikere',13.0278,77.5536,'OVT'),(0,'Prakash Nagar',12.9963,77.557,'OVT'),(0,'Veerasandra',12.8377,77.6742,'OVT'),(0,'Vidyapeeta Circle',12.9358,77.5603,'OVT'),(0,'Viveknagar',12.9515,77.6251,'OSM'),(0,'Kodigehalli',13.0683,77.5781,'OVT'),(0,'K. Narayanapura',13.0629,77.6424,'OVT'),(0,'Laggere',13.0096,77.523,'OVT'),(0,'Vibhutipura',12.9648,77.6779,'OVT'),(0,'Yemalur',12.9446,77.6787,'OVT'),(0,'Halanayakanahalli',12.8969,77.6816,'OVT'),(0,'Varthur',12.9375,77.7464,'OVT'),(0,'Sarjapura',12.86,77.784,'OSM'),(0,'Tindlu',13.075,77.567,'OSM'),(0,'Kamakshipalya Government Hospital',12.983,77.5307,'OVT'),(0,'J. C. Nagar Government Hospital',13.0099,77.5941,'OVT'),(0,'Doddakallasandra Government Hospital',12.8842,77.5663,'OVT'),(0,'Ramachandrapura Government Hospital',13.0602,77.5579,'OVT'),(0,'Yeshwanthpur Government Hospital',13.0216,77.5536,'OVT'),(0,'N. R. Colony Maternity Hospital',12.9378,77.5699,'OVT'),(0,'Adugodi BBMP Dispensary',12.9439,77.6078,'OVT'),(0,'Austin Town Maternity Home',12.9604,77.615,'OSM'),(0,'Azad Nagar Maternity Hospital',12.956,77.5487,'OVT'),(0,'Dasappa Maternity Hospital',12.964,77.584,'OSM'),(0,'Magadi Road Maternity Hospital',12.9742,77.5618,'OVT'),(0,'Nandini Layout Maternity Hospital',13.0132,77.5281,'OVT'),(0,'Yediyur Maternity Hospital',12.927,77.5764,'OSM'),(0,'Vasanth Nagar BBMP Hospital',12.9948,77.5935,'OSM'),(0,'Kempegowda Nagar BBMP Hospital',12.9475,77.5625,'OVT'),(0,'Malleshwaram West BBMP Health Centre',13.0011,77.5623,'OSM'),(0,'Rajajinagar BBMP Health Centre',12.9935,77.5505,'OVT'),(0,'Bharathinagar BBMP Maternity Home',12.9901,77.6095,'OSM'),(0,'Wilson Garden BBMP Maternity Hospital',12.9493,77.5963,'OSM'),(0,'Kodihalli',12.9591,77.6463,'OSM'),(0,'Frazer Town',13.0003,77.6137,'OSM'),(0,'Hegde Nagar',13.097,77.6474,'OSM'),(0,'Vidyaranyapura Government Hospital',13.0802,77.5535,'OVT'),(0,'Arekere Government Maternity Hospital',12.8872,77.6033,'OVT'),(0,'Thippenahalli Government Hospital',13.0311,77.4838,'OVT'),(0,'Kaggalipura Government Hospital',12.8045,77.5115,'OSM'),(0,'Shivajinagar',12.9883,77.604,'OSM'),(0,'Seshadripuram',12.9913,77.5728,'OVT'),(0,'Jayanagar 3rd Block',12.9359,77.5766,'OSM'),(0,'Wilson Garden Namma Clinic',12.9468,77.5956,'OSM'),(0,'Ejipura Namma Clinic',12.9562,77.6207,'OSM'),(1,'Agrahara Dasarahalli Referral Hospital',12.977,77.5424,'OSM'),(1,'H Siddaiah Road Referral Hospital',12.9568,77.5825,'OVT'),(1,'Halasuru Referral Hospital',12.9736,77.6264,'OVT'),(1,'Hosahalli Referral Hospital',12.9491,77.5391,'OVT'),(1,'Srirampura Referral Hospital',12.9909,77.5649,'OVT'),(1,'Arehalli',13.045,75.802,'OSM')]:
    if l==1 or not LV[0].near(a,b,.25): add(l,n,a,b,s,note='' if n=='Arehalli' else 'urban')
# Optional: Bengaluru lists from OpenCity (source KSRSAC, labelled public domain there). Delete data/opencity and rebuild to drop them.
import os,xml.etree.ElementTree as ET
def kml(f,k):
    p=os.path.join(os.path.dirname(os.path.abspath(__file__)),'../data/opencity',f);ns='{http://www.opengis.net/kml/2.2}'
    if os.path.exists(p):
        for m in ET.parse(p).iter(ns+'Placemark'):
            b,a=next(m.iter(ns+'coordinates')).text.strip().split(',')[:2]
            yield next((x.text or '').strip() for x in m.iter(ns+'SimpleData') if x.get('name')==k),float(a),float(b)
RH={'Sirsi':'Sirsi Road Referral Hospital','Govind':'Govindarajanagar Referral Hospital','Banash':'Banashankari Referral Hospital'}
for n,a,b in kml('referral_hospitals.kml','UCHC_HospitalName'):
    if not LV[1].near(a,b,.3): add(1,next((v for k,v in RH.items() if n.startswith(k)),n),a,b,'KSRSAC','Bengaluru Urban',note='urban')
for n,a,b in kml('namma_clinics_2023.kml','NammaClinicName'):
    if any('Namma Clinic' in v for _,v in LV[0].near(a,b,.03)): drop['clinic listed twice at one spot']+=1;continue
    add(0,re.sub(r'^Aecs\b','AECS',re.sub(r'^Kr\b','K. R.',n))+' Namma Clinic',a,b,'KSRSAC','Bengaluru Urban',note='urban')
print('dropped',dict(drop));print('registry',dict(base));print('after gaps',dict(collections.Counter(f[0] for f in fac)),collections.Counter((f[0],f[7]) for f in fac if f[7]!='NIN' and f[0]<2))
fac.sort(key=lambda f:(f[0],f[2],f[1]))
# Places people can search: districts, taluk towns, every registry village, and pincodes placed at the middle of their centres.
places=[];seen=set()
def place(n,d,a,b,k):
    key=(n.lower(),round(a,1),round(b,1))
    if len(n)>2 and key not in seen: seen.add(key);places.append([n,d,round(a,4),round(b,4),k])
for f in fac:
    if f[0]==2: place(f[1].replace(' Taluk Hospital',''),f[2],f[3],f[4],1)
for r in rows:
    if r['ty'] in('SubCentre','Primary Health Centre','Community Health Center','Urban Health Centre') and id(r) not in used: place(re.sub(r'[ -]*\(?\b[A-E]\)?$','',re.sub(r'\b(Hospital|Maternity|District)\b','',r['n'])).strip(' ,-'),r['d'],r['lat'],r['lon'],2)
for f in fac:
    if f[0]<2 and f[7]!='NIN' and not f[1].startswith('Near '): place(re.sub(r' (Referral Hospital|Namma Clinic)$','',f[1]),f[2],f[3],f[4],2)
for d in ds:
    q=[f for f in fac if f[2]==d and f[0] in(3,4)];q.sort(key=lambda f:('Victoria' not in f[1],-f[0]));places.append([d,'',*(q[0][3:5] if q else [round(x,4) for x in med[d]]),0])
places_v=[p for p in places if p[4] in(1,2)]
PN=collections.defaultdict(list)
for r in rows:
    if re.fullmatch(r'5[6-9]\d{4}',r['pin']): PN[r['pin']].append(r)
OV=collections.defaultdict(list)
for n,a,b,c,ad,z in json.load(open(ovt)):
    z=re.sub(r'\D','',z)
    if re.fullmatch(r'5[6-9]\d{4}',z) and c>=.5 and Gd.near(a,b,8): OV[z].append((a,b))
st=collections.Counter()
def middle(q,R):  # largest group lying within R km of one of its members; None if the points disagree
    best=max(([s for s in q if km(*r,*s)<R] for r in q),key=len,default=[])
    return (best,*(sorted(s[i] for s in best)[len(best)//2] for i in(0,1))) if len(best)*2>=len(q) and len(best)>1 else None
base_n=lambda r:re.sub(r'[ -]*\(?\b[A-E]\)?$','',r['n'])
# A pincode carried by a single centre could be a typing error: it must sit within 35 km of the middle of those that share its first five digits.
pre=collections.defaultdict(list)
for p in sorted(set(PN)|set(OV),key=lambda p:(len(PN.get(p,[]))<2,p)):
    q=PN.get(p,[]);m=middle(OV.get(p,[]),5) if len(OV.get(p,[]))>=4 else None;src='by open map'
    if not m: m=middle([(r['lat'],r['lon']) for r in q],12);src='by registry'
    if not m and len(q)==1 and pre[p[:5]] and km(q[0]['lat'],q[0]['lon'],*(sorted(t[i] for t in pre[p[:5]])[len(pre[p[:5]])//2] for i in(0,1)))<35: m=(0,q[0]['lat'],q[0]['lon']);src='by one centre'
    if not m: st['left out']+=1;continue
    _,a,b=m;st[src]+=1
    if src!='by one centre': pre[p[:5]].append((a,b))
    nm=[base_n(r) for r in sorted(q,key=lambda r:km(a,b,r['lat'],r['lon'])) if km(a,b,r['lat'],r['lon'])<12] or [district(a,b) or '']
    places.append([p,', '.join(list(dict.fromkeys(nm))[:2]),round(a,4),round(b,4),3])
print('pincodes',dict(st),'places',len(places))
def dump(f,rows): open(f'{out}/{f}','w',encoding='utf8').write('[\n'+',\n'.join(json.dumps(r,ensure_ascii=False,separators=(',',':')) for r in rows)+'\n]\n')
dump('facilities.json',fac);dump('places.json',places)
