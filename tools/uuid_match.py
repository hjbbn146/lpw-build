import re, os, sys
def uuids(fn):
    d=open(fn,'rb').read()
    return set(m.decode() for m in re.findall(rb'[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}',d))
def first_uuid(fn):
    d=open(fn,'rb').read()
    m=re.search(rb'[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}',d)
    return m.group().decode() if m else None
base='../_evidence/'
for stem in ['p0066','p0065','p0061','p0063','q0073','q0074','IMG_0109','IMG_0110']:
    h=base+stem+'.HEIC'; v=base+stem+'.MOV'
    if not os.path.exists(h) or not os.path.exists(v): continue
    hu=uuids(h); cv=first_uuid(v)
    print(f'{stem:10} MOV.cid={str(cv):38} HEIC.has={cv in hu}  HEIC.uuids={list(hu)[:2]}')
# 我方产物
print('--- 我方产物 ---')
pairs=[('../_diag/container2/Documents/out_live_1794983552160.jpg','../_diag/container2/Documents/out_live_1794983552160.mov')]
for h,v in pairs:
    if os.path.exists(h) and os.path.exists(v):
        print(os.path.basename(h),'MOV.cid=',first_uuid(v),'HEIC.has=',first_uuid(v) in uuids(h))
