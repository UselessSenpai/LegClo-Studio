"""Unity-ParticleSystem Noise-Modul (quality 2 = 3D, kein Remap): Rotation (Curl) dreier verbesserter Perlin-Felder.
Aus libunity.so (Unity 2022.3.62f2 arm64), Job 0xcf5ba8, Rauschkern 0xcecf5c - gegen die Emulation des echten Codes geprueft (pruefe_noise.py)."""
import struct, numpy as np, os
perm=np.array([151,160,137,91,90,15,131,13,201,95,96,53,194,233,7,225,140,36,103,30,69,142,8,99,37,240,21,10,23,190,6,148,247,120,234,75,0,26,197,62,94,252,219,203,117,35,11,32,57,177,33,88,237,149,56,87,174,20,125,136,171,168,68,175,74,165,71,134,139,48,27,166,77,146,158,231,83,111,229,122,60,211,133,230,220,105,92,41,55,46,245,40,244,102,143,54,65,25,63,161,1,216,80,73,209,76,132,187,208,89,18,169,200,196,135,130,116,188,159,86,164,100,109,198,173,186,3,64,52,217,226,250,124,123,5,202,38,147,118,126,255,82,85,212,207,206,59,227,47,16,58,17,182,189,28,42,223,183,170,213,119,248,152,2,44,154,163,70,221,153,101,155,167,43,172,9,129,22,39,253,19,98,108,110,79,113,224,232,178,185,112,104,218,246,97,228,251,34,242,193,238,210,144,12,191,179,162,241,81,51,145,235,249,14,239,107,49,192,214,31,181,199,106,157,184,84,204,176,115,121,50,45,127,4,150,254,138,236,205,93,222,114,67,29,24,72,243,141,128,195,78,66,215,61,156,180]*2,dtype=np.int64)
G=np.array([(1,1,0),(-1,1,0),(1,-1,0),(-1,-1,0),(1,0,1),(-1,0,1),(1,0,-1),(-1,0,-1),(0,1,1),(0,-1,1),(0,1,-1),(0,-1,-1),(1,1,0),(-1,1,0),(0,-1,1),(0,-1,-1)],float)
def _fade(t): return t*t*t*(t*(t*6-15)+10)
def _dfade(t): return 30*t*t*(t-1)**2
def dnoise(p):
    """Ableitungen (dx,dy,dz) des verbesserten Perlin-Rauschens an p (3,)"""
    f=np.floor(p); X,Y,Z=(f.astype(np.int64)&255); xf,yf,zf=p-f
    u,v,w=_fade(xf),_fade(yf),_fade(zf); du,dv,dw=_dfade(xf),_dfade(yf),_dfade(zf)
    wx=[(1-u,-du),(u,du)]; wy=[(1-v,-dv),(v,dv)]; wz=[(1-w,-dw),(w,dw)]; d=np.zeros(3)
    for cx in (0,1):
        for cy in (0,1):
            for cz in (0,1):
                g=G[perm[perm[perm[X+cx]+Y+cy]+Z+cz]&15]; val=g[0]*(xf-cx)+g[1]*(yf-cy)+g[2]*(zf-cz)
                ax,dax=wx[cx]; ay,day=wy[cy]; az,daz=wz[cz]
                d+=np.array([dax*ay*az*val+ax*ay*az*g[0], ax*day*az*val+ax*ay*az*g[1], ax*ay*daz*val+ax*ay*az*g[2]])
    return d
def kern(p,f):
    """wie 0xcecf5c: f * (dN/da, dN/db) fuer Eingang p=(a,b,c), N bei p*f"""
    d=dnoise(np.asarray(p,float)*f); return f*d[0], f*d[1]
def curl(X,Y,Z,S,freq,octaves=1,oct_mult=0.5,oct_scale=2.0):
    """X,Y,Z = Position + 100*Zufallsversatz des Systems, S = Scroll-Summe. Rueckgabe Rotation (cx,cy,cz), durch Amplitudensumme geteilt."""
    f=max(freq,1e-6); a=[0.0]*6; w=1.0; wsum=0.0
    for k in range(max(octaves,1)):
        fk=f*oct_scale**k; wk=oct_mult**k; wsum+=wk
        a1,b1=kern((Z,Y,X+S),fk); a2,b2=kern((X+100,Z,Y+S),fk); a3,b3=kern((Y,X+100,Z+S),fk)
        for i,v in enumerate((a1,b1,a2,b2,a3,b3)): a[i]+=wk*v
    a=[v/wsum for v in a]
    return (a[4]-a[3], a[0]-a[5], a[2]-a[1])      # (a3-b2, a1-b3, a2-b1)
def position_delta(pos,rvec,S,freq,strength,damping,pos_amount,octaves=1,oct_mult=0.5,oct_scale=2.0):
    X=pos[0]+100*rvec[0]; Y=pos[1]+100*rvec[1]; Z=pos[2]+100*rvec[2]
    c=curl(X,Y,Z,S,freq,octaves,oct_mult,oct_scale); dmp=(1.0/max(freq,1e-6)) if damping else 1.0
    return tuple(pos_amount*dmp*strength[i]*c[i] for i in range(3))
