import json,numpy as np,cv2,sys,subprocess
def render_sprite(*a, **k):
    raise NotImplementedError('outdated - poses come from story_render.Scene.sprite')
def _old_render_sprite(skeldir,name,anim,t,tex,out_h,ss=2,node='render.js'):
    r=subprocess.run(['node',node,skeldir,name,anim,str(t)],capture_output=True,text=True,check=True)
    return json.loads(r.stdout)
def draw(data,tex,H,W,scale,ox,oy,ss=2):
    """ox,oy: Skelett-Ursprung (0,0) liegt bei Pixel (ox,oy) im Zielbild; y nach oben im Skelett."""
    allv=np.concatenate([np.array(e['verts'],np.float32).reshape(-1,2) for e in data['draw']]) if data['draw'] else np.zeros((1,2),np.float32)
    px=ox+allv[:,0]*scale; py=oy+allv[:,1]*scale
    bx0=int(max(np.floor(px.min())-2,0)); by0=int(max(np.floor(py.min())-2,0)); bx1=int(min(np.ceil(px.max())+2,W)); by1=int(min(np.ceil(py.max())+2,H))
    if bx1<=bx0 or by1<=by0: return np.zeros((H,W,4),np.float32)
    FW,FH=W,H; W,H=bx1-bx0,by1-by0; ox-=bx0; oy-=by0
    canvas=np.zeros((H*ss,W*ss,4),np.float32)  # premultiplied RGBA 0..1
    T=tex.astype(np.float32)/255.0
    for e in data['draw']:
        v=np.array(e['verts'],np.float32).reshape(-1,2); uv=np.array(e['uvs'],np.float32).reshape(-1,2)
        dst=np.stack([(ox+v[:,0]*scale)*ss,(oy+v[:,1]*scale)*ss],1)
        col=e['col']; add=(e['blend']==1); mul=(e['blend']==2)
        tr=e['tris']
        ex0=int(max(np.floor(dst[:,0].min()),0)); ey0=int(max(np.floor(dst[:,1].min()),0)); ex1=int(min(np.ceil(dst[:,0].max()),canvas.shape[1])); ey1=int(min(np.ceil(dst[:,1].max()),canvas.shape[0]))
        if ex1<=ex0 or ey1<=ey0: continue
        layer=np.zeros((ey1-ey0,ex1-ex0,4),np.float32); mask_all=np.zeros((ey1-ey0,ex1-ex0),np.float32)
        dst=dst-np.array([ex0,ey0],np.float32)
        for k in range(0,len(tr),3):
            i0,i1,i2=tr[k:k+3]
            d=dst[[i0,i1,i2]]; s_=uv[[i0,i1,i2]]
            x0,y0=np.floor(d.min(0)).astype(int); x1,y1=np.ceil(d.max(0)).astype(int)
            x0=max(x0,0);y0=max(y0,0);x1=min(x1,layer.shape[1]);y1=min(y1,layer.shape[0])
            if x1<=x0 or y1<=y0: continue
            M=cv2.getAffineTransform(s_,d-np.array([x0,y0],np.float32))
            w,h=x1-x0,y1-y0
            patch=cv2.warpAffine(T,M,(w,h),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
            m=np.zeros((h,w),np.uint8); cv2.fillConvexPoly(m,np.round((d-np.array([x0,y0],np.float32))*16).astype(np.int32),255,cv2.LINE_AA,4)
            mf=(m.astype(np.float32)/255.0)[...,None]
            sub=layer[y0:y1,x0:x1]
            layer[y0:y1,x0:x1]=np.where(mf>0.5,patch,sub)
            mask_all[y0:y1,x0:x1]=np.maximum(mask_all[y0:y1,x0:x1],mf[...,0])
        cov=mask_all[...,None]*col[3]
        fp=data.get('farbe')
        if fp:      # Zauber-Effekte (magic_colour.py): Farbe je Bildpunkt wie das ColorConvert-Programm, dann Abdeckung
            import magic_colour
            prgb=magic_colour.wandeln(layer[...,:3]*np.array(col[:3],np.float32)*np.float32(col[3]),fp)*mask_all[...,None]
        else: prgb=layer[...,:3]*np.array(col[:3],np.float32)*cov
        al=layer[...,3:4]*cov
        reg=canvas[ey0:ey1,ex0:ex1]
        if add:
            reg[...,:3]+=prgb
        else:
            reg[...,:3]=prgb+reg[...,:3]*(1-al); reg[...,3:4]=al+reg[...,3:4]*(1-al)
    out=cv2.resize(canvas,(W,H),interpolation=cv2.INTER_AREA)
    full=np.zeros((FH,FW,4),np.float32); full[by0:by1,bx0:bx1]=out
    return np.clip(full,0,1)  # premultiplied
if __name__=='__main__':
    D="/mnt/user-data/uploads/LegeClo Project/Export/Spine/characters/014803105/avatar/standing/export"
    anim=sys.argv[1]; t=float(sys.argv[2])
    data=render_sprite(D,'st_claudette_akazukin',anim,t,None,0)
    tex=cv2.imread("/mnt/user-data/uploads/LegeClo Project/Export/Bild/characters/014803105/avatar/standing/export/st_claudette_akazukin_material/st_claudette_akazukin.png",cv2.IMREAD_UNCHANGED)
    tex=cv2.cvtColor(tex,cv2.COLOR_BGRA2RGBA)
    H,W=1000,700; sc=0.55
    img=draw(data,tex,H,W,sc,W/2,H*0.97)
    bg=np.full((H,W,3),0.35,np.float32)
    rgb=img[...,:3]+bg*(1-img[...,3:4])
    cv2.imwrite(sys.argv[3],cv2.cvtColor((rgb*255).astype(np.uint8),cv2.COLOR_RGB2BGR))
