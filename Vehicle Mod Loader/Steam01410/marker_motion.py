"""Align Dada's native lamps to the moving local lens positions."""
from struct import pack,unpack
from man_drawbar_01410 import BASE
from uk_tipper_dealer_01410 import DADA
# Native slot order, two banks of eight. Fractions agree with the moving mesh carriers.
LENSES = [
 ('TailBrake',1.017,.388,-6.226,180,.184,.106,1,False),
 ('FrontMarker',1.060,1.464,6.515,0,.122,.046,0,False),
 ('SideMarker',1.278,.701,2.5665,90,.115,.044,0,True),
 ('SideMarker',1.280,.693,1.432,90,.114,.045,1/3,True),
 ('SideMarker',1.280,.693,.298,90,.114,.045,2/3,True),
 ('SideMarker',1.278,.693,-.8366,90,.115,.044,1,True),
 ('SideMarker',1.277,.693,-3.3766,90,.112,.044,1,True),
 ('SideMarker',1.280,.570,-5.535,90,.114,.045,1,False)]
def layout():
    return [dict(kind=kind,position=[side*x,y,z],yaw_degrees=side*angle if angle==90 else angle,mount='Body',size=[w,h])
            for side in [-1,1] for kind,x,y,z,angle,w,h,_,_ in LENSES]
def install(machine,jump,compare,deck):
    # Reuse the stock lighting, brake strength, world transform and culling.
    # Only change the frame-local coordinates, never the shared fixture definition.
    site=0x3c4695e
    stock='f3410f10442414'
    p=len(DADA.prefix)
    cases=[]
    for i,(*_,z,angle,w,h,ratio,widen) in enumerate(LENSES):
        code=f"cmp dword ptr [r12+0x14],{unpack('<I',pack('<f',z))[0]}\njne next{i}\n"
        if ratio:
            code+='movss xmm2,dword ptr [rdx]\n'
            if ratio!=1:code+=f'mulss xmm2,dword ptr [rip+fraction{i}]\n'
            code+='subss xmm0,xmm2\n'
        code+='jmp lateral\n' if widen else 'jmp done\n'
        if ratio not in (0,1):code+=f'fraction{i}: .float {ratio}\n'
        cases.append(code+f'next{i}:\n')
    route=machine(f"""
        pushfq
        push rax
        push rcx
        push rdx
        sub rsp,16
        movups [rsp],xmm2
        movss xmm0,dword ptr [r12+0x14]
        cmp byte ptr [rsi+0x10],1
        jne done
        mov rax,[rbp+0x300]
        test rax,rax
        jz done
        mov rcx,[rsi+8]
        cmp rcx,[rax+0x2a00]
        jae done
        mov rax,[rax+0x29f8]
        test rax,rax
        jz done
        imul rcx,rcx,0x238
        add rax,rcx
        cmp byte ptr [rax+0x230],1
        jne done
        mov rcx,[rax+0x50]
        sub rcx,{p+1}
        cmp rcx,1
        ja done
        mov rax,[rax+0x48]
        test rax,rax
        jz done
        {compare('rax',DADA.prefix,'done')}
        movzx edx,byte ptr [rax+{p}]
        sub edx,48
        cmp edx,9
        ja done
        test ecx,ecx
        je matched
        test edx,edx
        je done
        imul edx,edx,10
        movzx ecx,byte ptr [rax+{p+1}]
        sub ecx,48
        cmp ecx,9
        ja done
        add edx,ecx
        cmp edx,27
        ja done
    matched:
        imul rdx,rdx,20
        lea rcx,[rip+decks]
        add rdx,rcx
        {''.join(cases)}
        jmp done
    lateral:
        movss xmm2,dword ptr [rbp+0x2b0]
        cmp dword ptr [r12+0xc],0
        jl left
        addss xmm2,dword ptr [rdx+4]
        jmp store
    left:
        subss xmm2,dword ptr [rdx+4]
    store:
        movss dword ptr [rbp+0x2b0],xmm2
    done:
        movups xmm2,[rsp]
        add rsp,16
        pop rdx
        pop rcx
        pop rax
        popfq
        jmp {BASE+site+7}
    """,{'decks':deck},site,extra_stack=(8,48))
    jump(site,stock,route)
