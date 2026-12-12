"""Cabin eye and field of view adjustments for shared Steam 0.1.4.10 sessions."""

DLL = "GroundworkCabCamera.dll"
EYE, FOV = 0x448476A, 0x4484FAB
SITES = {EYE: bytes.fromhex("488bbc2490010000"), FOV: bytes.fromhex("0f58f7f3450f58d1")}
REGS = ("rax","rcx","rdx","r8","r9","r10","r11")
SAVE = "\n".join([f"mov [rsp+{32+8*i}],{r}" for i,r in enumerate(REGS)]
                 + [f"movups [rsp+{96+16*i}],xmm{i}" for i in range(6)])
RESTORE = "\n".join([f"mov {r},[rsp+{32+8*i}]" for i,r in enumerate(REGS)]
                    + [f"movups xmm{i},[rsp+{96+16*i}]" for i in range(6)])


def install_camera(machine, jump, append, imports, cache):
    # Both points are exclusive to Cabin. The first is AFTER the extra crane cab
    # selection and slew composition but BEFORE native local -> world rotation.
    # The second includes the default as well as the user-configured FOV path.
    path = append((DLL + "\0").encode("utf-16-le"), 2)
    export = append(b"CabCamera\0", 1)
    for site, signature in SITES.items():
        refs = {"slot":cache}
        if site == EYE:
            refs.update(path=path, proc=export, load=imports[b"LoadLibraryExW"],
                        lookup=imports[b"GetProcAddress"], store=cache)
            resolve = """
                jnz ready
                lea rcx,[rip+path]
                xor edx,edx
                mov r8d,0x200
                lea rax,[rip+load]
                call qword ptr [rax]
                test rax,rax
                jz failed
                mov rcx,rax
                lea rdx,[rip+proc]
                lea rax,[rip+lookup]
                call qword ptr [rax]
                test rax,rax
                jnz cache_proc
            failed:
                mov rax,-1
            cache_proc:
                lea r10,[rip+store]
                mov [r10],rax
            """
            before = "movss [rsp+0xc0],xmm6\nmovq [rsp+0xc4],xmm13\nxor r9d,r9d"
            after = "movss xmm6,[rsp+0xc0]\nmovq xmm13,[rsp+0xc4]"
            replay = "mov rdi,[rsp+0x190]"
        else:
            resolve = "jz done"
            before = "movss [rsp+0xc0],xmm14\nmov r9d,1"
            after = "movss xmm14,[rsp+0xc0]"
            replay = "addps xmm6,xmm7\naddss xmm10,xmm9"
        code = machine(f"""
            sub rsp,0xd0
            {SAVE}
            lea r10,[rip+slot]
            mov rax,[r10]
            test rax,rax
            {resolve}
        ready:
            cmp rax,-1
            je done
            {before}
            mov rcx,rbp
            mov rdx,[rsp+0x158]
            lea r8,[rsp+0xc0]
            call rax
            {after}
        done:
            {RESTORE}
            add rsp,0xd0
            {replay}
            jmp {0x140000000+site+len(signature):#x}
        """, refs, site, extra_stack=(7, 0xd0))
        jump(site, signature.hex(), code)
