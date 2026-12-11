"""Suppress native excavator cue loops only for spawned Volvo mods.

The Volvo DLL supplies these voices. Native EX-76 and other machine audio
must continue using the game's mixer.
"""

SITE = 0x48AC1A0
ORIGINAL = bytes.fromhex("4801c14c89b570050000")
RESUME = SITE + len(ORIGINAL)


def install(base, thunk, patch, rel, audio_ready_proc):
    # The native sound loop has already selected a fleet machine (r13) and
    # its cue range (rax..rcx). Emptying the range skips its six EX-76 voices.
    # Guard with the exact runtime-spawn ID format; stock kind 25 remains live.
    branch = thunk(f"""
        add rcx,rax
        cmp r14d,25
        jne finish
        push rdx
        push r8
        push r9
        push r10
        push r11
        mov rdx,[rbp+0x5f8]
        mov rdx,[rdx+0x2e50]
        imul r8,r13,0x620
        add rdx,r8
        mov r8,[rdx+0x10]
        cmp r8,29
        jb keep
        cmp r8,48
        ja keep
        mov r9,[rdx+8]
        test r9,r9
        jz keep
        mov r11,0x2d656d69746e7572
        cmp qword ptr [r9],r11
        jne keep
        cmp dword ptr [r9+8],0x77617073
        jne keep
        cmp word ptr [r9+12],0x2d6e
        jne keep
        lea r10,[r9+r8-14]
        mov r11,0x652d6f766c6f762d
        cmp qword ptr [r10],r11
        jne keep
        cmp word ptr [r10+12],0x6c65
        jne keep
        cmp dword ptr [r10+8],0x30333563
        je digits
        cmp dword ptr [r10+8],0x30353963
        jne keep
    digits:
        lea r8,[r9+14]
    digit_loop:
        cmp r8,r10
        jae suppress
        movzx r11d,byte ptr [r8]
        cmp r11d,48
        jb keep
        cmp r11d,57
        ja keep
        inc r8
        jmp digit_loop
    suppress:
        push rax
        push rcx
        push rbx
        mov rbx,rsp
        and rsp,-16
        sub rsp,32
        lea r11,[rip+audio_ready]
        mov rax,[r11]
        test rax,rax
        jz no_custom
        call rax
        mov r11d,eax
        jmp restore
    no_custom:
        xor r11d,r11d
    restore:
        mov rsp,rbx
        pop rbx
        pop rcx
        pop rax
        test r11d,r11d
        jz keep
        mov rcx,rax
    keep:
        pop r11
        pop r10
        pop r9
        pop r8
        pop rdx
    finish:
        mov [rbp+0x570],r14
        jmp {base + RESUME:#x}
    """, hook_inside=SITE, refs={"audio_ready": audio_ready_proc})
    patch(SITE, ORIGINAL, rel(b"\xe9", SITE, branch).ljust(len(ORIGINAL), b"\x90"))
    return {"volvo-native-cue-suppression": branch}
