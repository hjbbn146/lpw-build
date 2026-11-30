"""实况壁纸可用性体检：对每个 MOV+封面 逐条核对 iOS 锁屏动态壁纸的硬门槛。
输出 PASS/WARN/FAIL + 一句大白话原因。用法：
  python check_wallpaper_gate.py <still.HEIC|JPG> <paired.MOV>
"""
import sys, struct, os, re

def boxes(d,o,e):
    r=[]
    while o+8<=e:
        s,t=struct.unpack('>I4s',d[o:o+8]);h=8
        if s==1:s=struct.unpack('>Q',d[o+8:o+16])[0];h=16
        elif s==0:s=e-o
        if s<h or o+s>e:break
        r.append((t.decode('latin1','replace'),o,s,h));o+=s
    return r
def kids(d,b):return boxes(d,b[1]+b[3],b[1]+b[2])
def walk(d,b,n):
    for x in n:
        nxt=next((c for c in kids(d,b) if c[0]==x),None)
        if not nxt:return None
        b=nxt
    return b
def pl(b,e=0):return b[1]+b[3]+e

def check(still, mov):
    rows=[]
    def add(name,ok,detail,level='FAIL'):
        rows.append((name, ('PASS' if ok is True else ('WARN' if ok=='warn' else 'FAIL')),detail))
    d=open(mov,'rb').read()
    top=boxes(d,0,len(d))
    moov=next((x for x in top if x[0]=='moov'),None)
    if not moov:
        print('FAIL: 无 moov');return rows
    # 分辨率 + 编码 + tkhd
    traks=[c for c in kids(d,moov) if c[0]=='trak']
    hdlrs=[]
    W=H=0;codec='?';rot=0
    for tk in traks:
        h=walk(d,tk,['mdia','hdlr'])
        hd=d[pl(h)+8:pl(h)+12].decode('latin1','replace') if h else '?'
        hdlrs.append(hd)
        stsd=walk(d,tk,['mdia','minf','stbl','stsd'])
        if stsd and hd=='vide':
            P=pl(stsd);esz,et=struct.unpack('>I4s',d[P+8:P+16]);codec=et.decode('latin1')
            blob=d[P+8:P+8+esz];W,H=struct.unpack('>HH',blob[32:36])
            tkhd=walk(d,tk,['tkhd']);p=pl(tkhd);v=d[p];m=p+(40 if v==0 else 52)
            a=struct.unpack('>i',d[m:m+4])[0]>>16;b=struct.unpack('>i',d[m+4:m+8])[0]>>16
            rot=90 if b else (180 if a<0 else 0)
    # 时长
    mvhd=walk(d,moov,['mvhd']);P=pl(mvhd);v=d[P]
    ts=struct.unpack('>I',d[P+12:P+16])[0] if v==0 else struct.unpack('>I',d[P+20:P+24])[0]
    du=struct.unpack('>I',d[P+16:P+20])[0] if v==0 else struct.unpack('>Q',d[P+24:P+32])[0]
    dur=du/ts if ts else 0
    # 封面尺寸
    sd=open(still,'rb').read();ext=os.path.splitext(still)[1].lower();sw=sh=0
    if ext in ('.heic','.heif'):
        cand=[];pos=0
        while True:
            i=sd.find(b'ispe',pos)
            if i<0:break
            if i+16<=len(sd):cand.append(struct.unpack('>II',sd[i+8:i+16]))
            pos=i+4
        if cand:sw,sh=max(cand,key=lambda p:p[0]*p[1])
    else:
        i=2
        while i+9<len(sd):
            if sd[i]!=0xFF:i+=1;continue
            mk=sd[i+1]
            if mk in (0xC0,0xC1,0xC2):sh,sw=struct.unpack('>HH',sd[i+5:i+9]);break
            if mk in (0xD8,0xD9) or 0xD0<=mk<=0xD7:i+=2;continue
            i+=2+struct.unpack('>H',sd[i+2:i+4])[0]
    # UUID 配对
    def fu(fn):
        m=re.search(rb'[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}',open(fn,'rb').read())
        return m.group().decode() if m else None
    cvm=fu(mov);cvs=fu(still)
    # 元数据轨
    has_lpi='live-photo-info' in d.decode('latin1','replace')
    has_sit='still-image-time' in d.decode('latin1','replace')

    # ---- 判定 ----
    add('视频物理竖屏', W<H and rot==0, f'{W}x{H} rot={rot} · 要求物理竖屏(宽<高)+单位矩阵')
    add('封面与视频同尺寸', (sw,sh)==(W,H) or abs(sw-W)<=2 and abs(sh-H)<=2,
        f'封面{sw}x{sh} vs 视频{W}x{H} · 必须一致')
    add('UUID 配对', bool(cvm) and cvm==cvs, f'视频={cvm} 封面={cvs}')
    add('元数据轨齐全', has_lpi and has_sit, f'LPI={has_lpi} SIT={has_sit}')
    add('编码', codec in ('hvc1','avc1','hev1'), f'{codec} · H.264/H.265 均可')
    add('时长≤3秒', 0.5<=dur<=3.05, f'{dur:.3f}s · 须 0.5–3 秒')
    # 分辨率门槛：真机可用样本全是 1080x1920
    add('分辨率达门槛', min(W,H)>=720, f'{W}x{H} · 真机可用样本均1080x1920，<720会被拒', 'warn' if min(W,H)<1080 else True)
    return rows

if __name__=='__main__':
    still,mov=sys.argv[1],sys.argv[2]
    print(f'体检: {os.path.basename(still)} + {os.path.basename(mov)}')
    print('-'*80)
    rows=check(still,mov)
    nf=0
    for name,res,detail in rows:
        mark={'PASS':'[OK]  ','WARN':'[注意]','FAIL':'[失败]'}[res]
        print(f'{mark} {name:<14} {detail}')
        if res=='FAIL':nf+=1
    print('-'*80)
    print(('结论: 存在 '+str(nf)+' 项硬伤 → 锁屏动态会显示「不可用」') if nf else '结论: 全部硬门槛通过')
