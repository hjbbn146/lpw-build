"""实况壁纸资源体检：对比真机可用样本 vs 我方产物，定位「不可用」门槛。
读取 MOV 的分辨率/编码/时长/轨结构/旋转矩阵/content.identifier，
读取 HEIC/JPG 封面尺寸，输出对照表。
"""
import sys, struct, os, glob

def bparse(buf, off, end):
    out = []
    while off + 8 <= end:
        sz, typ = struct.unpack('>I4s', buf[off:off+8]); hdr = 8
        if sz == 1:
            sz = struct.unpack('>Q', buf[off+8:off+16])[0]; hdr = 16
        elif sz == 0:
            sz = end - off
        if sz < hdr or off + sz > end: break
        out.append((typ.decode('latin1','replace'), off, sz, hdr)); off += sz
    return out

def children(buf, box):
    t,o,s,h = box
    if t == 'meta':
        r = bparse(buf, o+h, o+s)
        if r and all(c.isalnum() or c in ' -_' for c in r[0][0]): return r
        return bparse(buf, o+h+4, o+s)
    return bparse(buf, o+h, o+s)

def walk(buf, box, names):
    cur = box
    for nm in names:
        nxt = next((c for c in children(buf, cur) if c[0] == nm), None)
        if nxt is None: return None
        cur = nxt
    return cur

def payload(box, extra=0): return box[1]+box[3]+extra

def parse_mov(fn):
    d = open(fn,'rb').read(); top = bparse(d,0,len(d))
    moov = next((x for x in top if x[0]=='moov'), None)
    if not moov: return {'err':'NO MOOV','size':len(d)}
    mvhd = walk(d, moov, ['mvhd']); dur=ts=0
    if mvhd:
        P=payload(mvhd); v=d[P]
        if v==0: ts=struct.unpack('>I',d[P+12:P+16])[0]; du=struct.unpack('>I',d[P+16:P+20])[0]
        else: ts=struct.unpack('>I',d[P+20:P+24])[0]; du=struct.unpack('>Q',d[P+24:P+32])[0]
        dur=du/ts if ts else 0
    traks=[c for c in children(d,moov) if c[0]=='trak']
    handlers=[]; codec='?'; w=h=0; rot=0; has_meta=False
    for tk in traks:
        hdl=walk(d,tk,['mdia','hdlr'])
        hd=d[payload(hdl)+8:payload(hdl)+12].decode('latin1','replace') if hdl else '?'
        handlers.append(hd)
        if hd=='meta': has_meta=True
        stsd=walk(d,tk,['mdia','minf','stbl','stsd'])
        if stsd and hd=='vide':
            P=payload(stsd); esz,etyp=struct.unpack('>I4s',d[P+8:P+16]); codec=etyp.decode('latin1')
            blob=d[P+8:P+8+esz]; w,h=struct.unpack('>HH',blob[32:36])
            tkhd=walk(d,tk,['tkhd'])
            if tkhd:
                TP=payload(tkhd); tv=d[TP]
                base=TP+(4 if tv==0 else 8)  # version 0: creation(4)+mod(4)+trackid(4)+res(4)=16 -> matrix @ +40 from P; simplify
                # tkhd matrix is at fixed offset from payload: v0=40, v1=52
                moff = TP + (40 if tv==0 else 52)
                if moff+36<=len(d):
                    a=struct.unpack('>i',d[moff:moff+4])[0]>>16
                    b=struct.unpack('>i',d[moff+4:moff+8])[0]>>16
                    rot=90 if b!=0 else (180 if a<0 else 0)
    # content.identifier
    cid=''; meta=walk(d,moov,['meta'])
    if meta:
        keys=walk(d,meta,['keys']); ilst=walk(d,meta,['ilst'])
        if keys and ilst:
            KP=payload(keys); n=struct.unpack('>I',d[KP+4:KP+8])[0]; p=KP+8; names=[]
            for _ in range(n):
                ksz=struct.unpack('>I',d[p:p+4])[0]; names.append(d[p+8:p+ksz].rstrip(b'\x00').decode('latin1','replace')); p+=ksz
            IP=payload(ilst)
            for idx,(t,o,s,hh) in enumerate(bparse(d,IP,ilst[1]+ilst[2])):
                if 0<=idx<len(names) and 'identifier' in names[idx]:
                    cid=d[o+8:o+min(s,60)].hex()[:40]
    mdats=sum(1 for x in top if x[0]=='mdat')
    return {'size':len(d),'dur':round(dur,3),'codec':codec,'w':w,'h':h,'rot':rot,
            'traks':len(traks),'handlers':'+'.join(h[0] for h in handlers),'meta':has_meta,
            'cid':cid[:16],'mdats':mdats}

def parse_image(fn):
    d=open(fn,'rb').read(); ext=os.path.splitext(fn)[1].lower()
    wh=None; maker=None
    if ext in ('.heic','.heif'):
        # 取所有 ispe 中面积最大的（主图），其余是缩略图
        cand=[]; pos=0
        while True:
            idx=d.find(b'ispe',pos)
            if idx<0: break
            if idx+16<=len(d):
                w,h=struct.unpack('>II',d[idx+8:idx+16]); cand.append((w,h))
            pos=idx+4
        if cand: wh=max(cand,key=lambda p:p[0]*p[1])
        # content.identifier string in heic
        cidpos=d.find(b'com.apple.quicktime.content.identifier')
        mkpos=d.find(b'MakerNote')
        if mkpos<0: mkpos=d.find(b'maker')
        maker = 'has' if cidpos>0 or mkpos>0 else 'none'
    elif ext in ('.jpg','.jpeg'):
        i=2
        while i+9<len(d):
            if d[i]!=0xFF: i+=1; continue
            m=d[i+1]
            if m in (0xC0,0xC1,0xC2,0xC3):
                h,w=struct.unpack('>HH',d[i+5:i+9]); wh=(w,h); break
            if m in (0xD8,0xD9) or 0xD0<=m<=0xD7: i+=2; continue
            seglen=struct.unpack('>H',d[i+2:i+4])[0]; i+=2+seglen
        mkpos=d.find(b'MakerNote'); maker='has' if mkpos>0 else 'none'
    return {'size':len(d),'wh':wh,'maker':maker}

if __name__=='__main__':
    files=sys.argv[1:]
    rows=[]
    for f in files:
        ext=os.path.splitext(f)[1].lower()
        name=os.path.basename(f)
        try:
            if ext=='.mov':
                r=parse_mov(f); tag='视频'
            else:
                r=parse_image(f); tag='封面'
            rows.append((name,tag,r))
        except Exception as e:
            rows.append((name,'ERR',{'err':str(e)}))
    hdr=f"{'文件':<32}{'类型':<6}{'尺寸/分辨率':<16}{'编码/UUID':<12}{'时长':<8}{'轨':<4}{'旋转':<6}{'maker':<7}{'大小':<10}"
    print(hdr); print('-'*len(hdr))
    for name,tag,r in rows:
        if 'err' in r: print(f'{name:<32}{tag:<6}ERR {r["err"]}'); continue
        if tag=='视频':
            wh=f'{r["w"]}x{r["h"]}'; codec=r['codec']; dur=r['dur']; traks=r['traks']; rot=r['rot']; size=r['size']
            maker='-'
        else:
            wh='x'.join(map(str,r['wh'])) if r['wh'] else '?'; codec='-'; dur='-'; traks='-'; rot='-'; maker=r['maker']; size=r['size']
        print(f'{name:<32}{tag:<6}{wh:<16}{codec:<12}{str(dur):<8}{str(traks):<4}{str(rot):<6}{maker:<7}{size:<10}')
