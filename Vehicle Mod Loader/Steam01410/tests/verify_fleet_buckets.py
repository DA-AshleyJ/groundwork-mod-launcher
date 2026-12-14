from pathlib import Path
import unicorn as u, unicorn.x86_const as x, pefile,struct
import sys
p=Path(sys.argv[1])
pe=pefile.PE(str(p),fast_load=True)
cpu=u.Uc(u.UC_ARCH_X86,u.UC_MODE_64)
B=0x140000000
cpu.mem_map(B,0x40000000)
def fault(c,access,a,size,value,user):
 if B<=a<B+0x40000000:
  page=a&~4095
  c.mem_write(page,pe.get_data(page-B,4096))
  return True
 return False
cpu.mem_unmap(B,0x40000000)
def fetch(c,access,a,size,value,user):
 if B<=a<B+0x40000000:
  c.mem_map(a&~4095,4096)
 return fault(c,access,a,size,value,user)
cpu.hook_add(u.UC_HOOK_MEM_UNMAPPED,fetch)
cpu.mem_map(0x100000,0x20000)
def put(a,n):cpu.mem_write(a,struct.pack('<Q',n))
def get(a):return struct.unpack('<f',cpu.mem_read(a,4))[0]
def reg(r):return getattr(x,'UC_X86_REG_'+r.upper())
def setr(r,v):cpu.reg_write(reg(r),v)
def run(a,b):
 cpu.emu_start(B+a,B+b,count=1200)
 assert cpu.reg_read(reg('rip'))==B+b
count=0
for name,k,v in [('ec950el',25,7.65),('ec530el',25,4.2),('ewr130e',0,.73),('l120h',15,9.5),('other',25,3.3),('other',0,1.45),('other',15,2.7)]:
 rec=0x104000; sp=0x110000;bp=rec-0xe88
 key=('runtime-spawn-123-volvo-'+name).encode()
 cpu.mem_write(rec+0x616,bytes([k]))
 cpu.mem_write(0x101000,key)
 put(rec+8,0x101000);put(rec+16,len(key))
 put(bp+0x2b8,rec);put(sp+0xb0,rec);put(bp+0x1e60,rec)
 setr('rbp',bp);setr('rsp',sp)
 for a,r,d in [(0x3f6979d,'rdx','rax'),(0x47d51cf,'rax','rcx'),(0x4872036,'rdx','rcx'),(0x4baf51b,'r12','rcx'),(0x739ca78,'r14','rcx'),(0x739d199,'r15','rax'),(0x748a126,'rsi','rcx'),(0x748c969,'rsi','rcx'),(0x74f3e98,'rdi','rcx'),(0x7559902,'r11','rax'),(0x7cd5427,'rax','rdx')]:
  setr(r,rec);run(a,a+7)
  z=struct.unpack('<f',pe.get_data(cpu.reg_read(reg(d))+4*k-B,4))[0]
  assert abs(z-v)<.001,(hex(a),name,z)
  count+=1
 for site in (0x4bb1efd,0x4bb4cad,0x4bb73d2):
  setr('rcx',k);run(site,site+5)
  assert cpu.reg_read(reg('xmm0'))==int.from_bytes(struct.pack('<f',v),'little')
  count+=1
 run(0x760366d,0x7530d50)
 assert abs(get(sp+0x40)-(v if name!='other' else 0))<.001
 count+=1
 for site,offer in [(0x4c86518,{'ec950el':4,'ec530el':3,'ewr130e':8,'l120h':28}.get(name)),(0x4c865fc,{'ec950el':4,'ec530el':3,'ewr130e':8,'l120h':28}.get(name))]:
  if offer is not None:
   setr('rsp',sp);setr('rcx',offer);run(site,site+5)
   assert cpu.reg_read(reg('xmm0'))==int.from_bytes(struct.pack('<f',v),'little')
   count+=1
 setr('rbp',sp+0x40-0x380);setr('rsp',sp-0x3c0);setr('rax',B+0xb3d6240);setr('rcx',k)
 run(0x7531988,0x753198e)
 assert cpu.reg_read(reg('xmm14'))==int.from_bytes(struct.pack('<f',v),'little')
 count+=1
print(count,'passed')
