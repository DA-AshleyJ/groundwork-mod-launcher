"""Machine Transport labels for the Steam 0.1.4.10 tool dial.

The transport subject is a world array index. Its packed description only
contains the native kind, shared by several models. Resolve at display time.
Do not change the subject, placement preview, pricing data or save records.
"""
from struct import pack

BASE = 0x140000000
NATIVE_TITLE = 0x7902DC0
SUBJECT = 0x756F670


def install(machine, jump, identity, titles, trailer_identity, trailers):
    # ECX = packed subject, RDX = world, R9 = selected index. The native
    # fallback needs ECX intact. Never use dealer IDs as fleet indices.
    refs = {}
    matches = []

    def cases(entries, reg, group):
        for kind, (addr, size) in entries.items():
            key = f"{group}_{kind}"
            refs[key] = addr
            matches.append(f"""
                cmp {reg},{kind}
                jne skip_{key}
                lea rax,[rip+{key}]
                mov edx,{size}
                ret
            skip_{key}:
            """)

    cases(titles, "eax", "vehicle")
    vehicle_cases = "".join(matches)
    matches.clear()
    cases(trailers, "r11d", "trailer")
    trailer_cases = "".join(matches)
    lookup = machine(f"""
        cmp cl,2
        jne equipment
        cmp r9,[rdx+0x2e58]
        jae stock
        mov r8,[rdx+0x2e50]
        test r8,r8
        jz stock
        imul r9,r9,0x620
        add r8,r9
        mov eax,ecx
        shr eax,8
        cmp al,[r8+0x616]
        jne stock
        {identity}
    matched:
        {vehicle_cases}
        jmp stock
    equipment:
        cmp cl,3
        jne stock
        cmp r9,[rdx+0x2a00]
        jae stock
        mov r8,[rdx+0x29f8]
        test r8,r8
        jz stock
        imul r9,r9,0x238
        add r8,r9
        mov eax,ecx
        shr eax,8
        cmp al,[r8+0x230]
        jne stock
        {trailer_identity}
        shr r11d,8
        {trailer_cases}
    stock:
        jmp {BASE+NATIVE_TITLE}
    """, refs, None)

    def route(site, expected, code, *, end=None, stack=None):
        resume = site + len(bytes.fromhex(expected)) if end is None else end
        jump(site, expected, machine(code + f"\njmp {BASE+resume}", {}, site, extra_stack=stack))

    def call_bytes(site, target):
        return (b"\xe8" + pack("<i", target-site-5)).hex()

    # The HUD and cycle notification read the current choice. Confirmation
    # and the cost prompt refer to the order under review instead.
    def selected(world, offset):
        return f"""
            mov rdx,{world}
            mov r9,[rdx+{offset+8}]
            mov rax,[rdx+{offset}]
            add rax,2
            cmp al,cl
            jne fallback
            call {BASE+lookup}
            jmp done
        fallback:
            call {BASE+NATIVE_TITLE}
        done:
        """

    route(0x4B7B2EA, call_bytes(0x4B7B2EA, NATIVE_TITLE), selected("r13", 0x1078))
    # RDI is the world until the original code packs the label into EDI.
    route(0x756E5D6, "0fb645e6c1e0100fb77de409c789f9e8d6473900", f"""
        mov rdx,rdi
        movzx eax,byte ptr [rbp-0x1a]
        shl eax,16
        movzx edi,word ptr [rbp-0x1c]
        or edi,eax
        mov ecx,edi
        {selected("rdx", 0x1078)}
    """)
    route(0x756E91F, "0fb689b9100000c1e11009c889c1e88e443900", f"""
        mov rdx,rcx
        movzx ecx,byte ptr [rcx+0x10b9]
        shl ecx,16
        or eax,ecx
        mov ecx,eax
        {selected("rdx", 0x1088)}
    """)
    route(0x4C8A06A, call_bytes(0x4C8A06A, NATIVE_TITLE), f"""
        mov rdx,[rbp+0x20]
        mov r9,[rbp+0x18]
        call {BASE+lookup}
    """)

    # The order list calls the subject reader before formatting each row.
    # Save that row's world and index across the call, not the last hover.
    route(0x743B7AF, call_bytes(0x743B7AF, SUBJECT), f"""
        sub rsp,0x30
        mov [rsp+0x20],rdx
        mov [rsp+0x28],r9
        call {BASE+SUBJECT}
        mov rdx,[rsp+0x20]
        mov r9,[rsp+0x28]
        add rsp,0x30
    """, stack=(4, 0x30))
    route(0x743B7E5, call_bytes(0x743B7E5, NATIVE_TITLE), f"call {BASE+lookup}")
