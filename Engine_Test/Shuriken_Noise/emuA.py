import struct, numpy as np
from unicorn import *
from unicorn.arm64_const import *
import lu, emu
d=lu.d
def run(mod, pos, rvec, curves, octaves=1, freq=0.5, damping=1, oct_mult=0.5, oct_scale=2.0, remap=0, scroll=0.0, n=4):
    uc=emu.mk()
    for base,size in ((0x61000000,0x1000),(0x61100000,0x1000),(0x61200000,0x1000),(0x62000000,0x100000)):
        uc.mem_map(base,size)
    J,M,X,A=0x61000000,0x61100000,0x61200000,0x62000000
    # modul
    b=bytearray(0x400)
    struct.pack_into('<f',b,0x70,freq); b[0x75]=damping; struct.pack_into('<i',b,0x78,octaves)
    struct.pack_into('<f',b,0x7c,oct_mult); struct.pack_into('<f',b,0x80,oct_scale); b[0x108]=remap; struct.pack_into('<f',b,0x170,scroll)
    struct.pack_into('<f',b,0x13c,0.0)
    uc.mem_write(M,bytes(b))
    # job
    jb=bytearray(0x100)
    struct.pack_into('<QQQQQ',jb,0,M,X,0,4,n)
    struct.pack_into('<4f',jb,0x30,*rvec,0.0); struct.pack_into('<4f',jb,0x40,0.016,0,0,0)
    uc.mem_write(J,bytes(jb))
    # arrays
    xb=bytearray(0x1000)
    def arr(off,idx): struct.pack_into('<Q',xb,off,A+idx*0x1000)
    for off,idx in ((0x0,0),(0x20,1),(0x40,2),(0x380,3),(0x3c0,4),(0xc0,5),(0xe0,6),(0x100,7),(0x460,8),(0x480,9),(0x4a0,10)): arr(off,idx)
    xb[0x7d7]=1
    uc.mem_write(X,bytes(xb))
    for k in range(3): uc.mem_write(A+k*0x1000,np.asarray(pos[k],np.float32).tobytes())
    uc.mem_write(A+3*0x1000,struct.pack('<4I',1,2,3,4)); uc.mem_write(A+4*0x1000,np.full(4,0.3,np.float32).tobytes())
    # hook Kurven-Auswertung 0xcec418 (x0 = Kurve)
    log=[]
    def hk(uc_,addr,size,ud):
        x0=uc_.reg_read(UC_ARM64_REG_X0); off=x0-M
        v=curves.get(off,1.0); log.append(off)
        uc_.reg_write(UC_ARM64_REG_Q0, int.from_bytes(np.full(4,v,np.float32).tobytes(),'little'))
        uc_.reg_write(UC_ARM64_REG_PC, uc_.reg_read(UC_ARM64_REG_X30))
    uc.hook_add(UC_HOOK_CODE,hk,begin=0xcec418,end=0xcec418)
    uc.reg_write(UC_ARM64_REG_SP,0x700F0000); uc.reg_write(UC_ARM64_REG_X0,J); uc.reg_write(UC_ARM64_REG_X1,0)
    uc.reg_write(UC_ARM64_REG_X30,0x60000F00); uc.mem_write(0x60000F00,b'\0\0\0\0')
    try: uc.emu_start(0xcf5ba8,0x60000F00,count=200000)
    except UcError as e: print('err',e,hex(uc.reg_read(UC_ARM64_REG_PC)))
    rd=lambda idx:np.frombuffer(bytes(uc.mem_read(A+idx*0x1000,16)),np.float32)
    return dict(dx=rd(5),dy=rd(6),dz=rd(7),rx=rd(8),ry=rd(9),rz=rd(10),log=log)
if __name__=='__main__':
    pos=np.array([[0.1,0.5,1.2,2.3],[0.3,0.7,0.9,1.1],[0.2,0.4,0.6,0.8]],np.float32)
    r=run(None,pos,(0.3,0.6,0.9),{0x10:1.0,0x30:1.0,0x50:1.0,0x110:1.0},octaves=1,freq=0.5)
    for k,v in r.items(): print(k,v if k!='log' else sorted(set(v)))
