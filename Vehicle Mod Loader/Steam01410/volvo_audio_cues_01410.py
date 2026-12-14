"""Route spawned Volvo and Scania voices to the recording mixer when ready.

The Volvo DLL supplies these voices. Native EX-76 and other machine audio
must continue using the game's mixer.
"""
import fw30x

SITE = 0x48AC1A0
ORIGINAL = bytes.fromhex("4801c14c89b570050000")
RESUME = SITE + len(ORIGINAL)


# update_gameplay_loop_audio sets an independent local MachineAudioLoop
# gain on every frame, even when no shared vehicle loops were spawned.
GAIN_SITE = 0x487BE9B
GAIN_ORIGINAL = bytes.fromhex("0f57c00f2e85e0060000")
GAIN_RESUME = GAIN_SITE + len(GAIN_ORIGINAL)

# RDX is the machine. Both callers save the scratch registers below.
# The native gain path also has live volatile SIMD values across the call.
_READY_GUARD = """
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
{vehicle_check}    digits:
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
"""
_CALL_READY = """
        push rax
        push rcx
        push rbx
        mov rbx,rsp
        and rsp,-16
        sub rsp,128
        movaps [rsp+32],xmm0
        movaps [rsp+48],xmm1
        movaps [rsp+64],xmm2
        movaps [rsp+80],xmm3
        movaps [rsp+96],xmm4
        movaps [rsp+112],xmm5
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
        movaps xmm0,[rsp+32]
        movaps xmm1,[rsp+48]
        movaps xmm2,[rsp+64]
        movaps xmm3,[rsp+80]
        movaps xmm4,[rsp+96]
        movaps xmm5,[rsp+112]
        mov rsp,rbx
        pop rbx
        pop rcx
        pop rax
        test r11d,r11d
        jz keep
"""


_FW46_GUARD = _READY_GUARD.format(vehicle_check="""        mov r11,0x7261776c6c65662d
        cmp qword ptr [r10],r11
        jne keep
        cmp word ptr [r10+12],0x7836
        jne keep
        cmp dword ptr [r10+8],0x34662d64
        jne keep
""") + _CALL_READY
_FW_GUARD = _READY_GUARD.format(vehicle_check="""        mov r11,0x7261776c6c65662d
        cmp qword ptr [r10],r11
        jne keep
        cmp word ptr [r10+12],0x7830
        jne keep
        cmp dword ptr [r10+8],0x33662d64
        jne keep
""") + _CALL_READY
_READY_GUARD = _READY_GUARD.format(vehicle_check="""        mov r11,0x652d6f766c6f762d
        cmp qword ptr [r10],r11
        jne keep
        cmp word ptr [r10+12],0x6c65
        jne keep
        cmp dword ptr [r10+8],0x30333563
        je digits
        cmp dword ptr [r10+8],0x30353963
        jne keep
""") + _CALL_READY


def truck_guard(match_numbered, *, local):
    # The active and world audio paths are independent. The controller starts
    # the dual-perspective stream before either path may yield engine cues.
    # Keep hydraulic and reverse voices live, including in the cabin.
    check = match_numbered("rdx", 8, 16, b"runtime-spawn-", b"-scania-xt-6x4",
                           "truck_digits", "truck_keep")
    select = """
        mov rdx,[rbp+0x7a0]
        cmp byte ptr [rdx+r15*8+4],18
        jne truck_keep
        movzx eax,byte ptr [rdx+r15*8+5]
        sub eax,7
        cmp eax,2
        ja truck_keep
        mov rdx,[rbp+0x8e0]
    """ if local else """
        mov rdx,[rbp+0x5f8]
        cmp r13,[rdx+0x3178]
        jne truck_keep
        cmp r13,[rdx+0x2e58]
        jae truck_keep
        mov rdx,[rdx+0x2e50]
        test rdx,rdx
        jz truck_keep
        imul r8,r13,0x620
        add rdx,r8
    """
    kind = "byte ptr [rbp+0x8d0]" if local else "r14d"
    effect = "xorps xmm3,xmm3" if local else """
        lea rax,[rip+retained_cues]
        mov [rsp+48],rax
        lea rcx,[rax+2]
        mov [rsp+40],rcx
        jmp truck_keep
    retained_cues:
        .byte 2,10
    """
    ready = (_CALL_READY.replace("audio_ready", "truck_ready")
             .replace("keep", "truck_keep").replace("restore", "truck_restore")
             .replace("no_custom", "truck_no_custom"))
    return f"""
        cmp {kind},18
        jne check_volvo
        push rax
        push rcx
        push rdx
        push r8
        push r9
        push r10
        push r11
        {select}
        test rdx,rdx
        jz truck_keep
        cmp byte ptr [rdx+0x616],18
        jne truck_keep
        {check}
        {ready}
        cmp r11d,1
        jne truck_keep
        {effect}
    truck_keep:
        pop r11
        pop r10
        pop r9
        pop r8
        pop rdx
        pop rcx
        pop rax
        jmp finish
    check_volvo:
    """


def loader_guard(match_numbered, *, local, q52=False):
    # The shared mixer returns the ID of the active, ready stream. Keep both
    # native loader kinds audible during startup, device loss or a seat swap.
    native, slug, stream = (29, b"-dunfell-q52", 3) if q52 else (15, b"-volvo-l120h", 2)
    check = match_numbered("rdx", 8, 16, b"runtime-spawn-", slug, "loader_digits", "loader_keep")
    select = f"""
        mov rdx,[rbp+0x7a0]
        cmp byte ptr [rdx+r15*8+4],{native}
        jne loader_keep
        movzx eax,byte ptr [rdx+r15*8+5]
        cmp eax,7
        ja loader_keep
        mov r8d,0xac
        bt r8d,eax
        jnc loader_keep
        mov rdx,[rbp+0x8e0]
    """ if local else """
        mov rdx,[rbp+0x5f8]
        test rdx,rdx
        jz loader_keep
        cmp r13,[rdx+0x3178]
        jne loader_keep
        cmp r13,[rdx+0x2e58]
        jae loader_keep
        mov rdx,[rdx+0x2e50]
        test rdx,rdx
        jz loader_keep
        imul r8,r13,0x620
        add rdx,r8
    """
    ready = (_CALL_READY.replace("audio_ready", "loader_ready")
             .replace("keep", "loader_keep").replace("restore", "loader_restore")
             .replace("no_custom", "loader_no_custom"))
    # Overwrite the saved end of the world cue range, leaving other machines intact.
    effect = "xorps xmm3,xmm3" if local else "mov rax,[rsp+48]\nmov [rsp+40],rax"
    kind = "byte ptr [rbp+0x8d0]" if local else "r14d"
    code = f"""
        cmp {kind},{native}
        jne not_loader
        push rax
        push rcx
        push rdx
        push r8
        push r9
        push r10
        push r11
        {select}
        test rdx,rdx
        jz loader_keep
        cmp byte ptr [rdx+0x616],{native}
        jne loader_keep
        {check}
        {ready}
        cmp r11d,{stream}
        jne loader_keep
        {effect}
    loader_keep:
        pop r11
        pop r10
        pop r9
        pop r8
        pop rdx
        pop rcx
        pop rax
        jmp finish
    not_loader:
    """
    # Both routes share a thunk. Give the second route distinct labels and
    # a separate relocation for the same readiness callback.
    return code.replace("loader", "q52") if q52 else code


def install(base, thunk, patch, rel, audio_ready_proc, *, truck_mixer=False, match_numbered=None, q52=False):
    guard = _FW46_GUARD if fw30x.large() else _FW_GUARD if fw30x.active() else _READY_GUARD
    refs = {"audio_ready": audio_ready_proc}
    if truck_mixer:
        refs["truck_ready"] = refs["loader_ready"] = audio_ready_proc + 8
        if q52:
            refs["q52_ready"] = audio_ready_proc + 8
    # The native sound loop has already selected a fleet machine (r13) and
    # its cue range (rax..rcx). Emptying the range skips its six EX-76 voices.
    # Guard with the exact runtime-spawn ID format; stock kind 25 remains live.
    branch = thunk(f"""
        add rcx,rax
        {truck_guard(match_numbered, local=False) if truck_mixer else ""}
        {loader_guard(match_numbered, local=False) if truck_mixer else ""}
        {loader_guard(match_numbered, local=False, q52=True) if truck_mixer and q52 else ""}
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
        {guard}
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
    """, hook_inside=SITE, refs=refs)
    patch(SITE, ORIGINAL, rel(b"\xe9", SITE, branch).ljust(len(ORIGINAL), b"\x90"))
    # The active fleet pointer and kind are saved at 0x4873ea4 / 0x4873f2e.
    # [rbp+0x7a0][r15] = {current_gain:f32, machine_kind:u8, cue:u8, ...}.
    # Set just the matching target gain to zero, before the native fade.
    gain = thunk(f"""
        {truck_guard(match_numbered, local=True) if truck_mixer else ""}
        {loader_guard(match_numbered, local=True) if truck_mixer else ""}
        {loader_guard(match_numbered, local=True, q52=True) if truck_mixer and q52 else ""}
        cmp byte ptr [rbp+0x8d0],25
        jne finish
        push rdx
        push r8
        push r9
        push r10
        push r11
        mov rdx,[rbp+0x7a0]
        cmp byte ptr [rdx+r15*8+4],25
        jne keep
        mov rdx,[rbp+0x8e0]
        {guard}
        xorps xmm3,xmm3
    keep:
        pop r11
        pop r10
        pop r9
        pop r8
        pop rdx
    finish:
        xorps xmm0,xmm0
        ucomiss xmm0,dword ptr [rbp+0x6e0]
        jmp {base + GAIN_RESUME:#x}
    """, hook_inside=GAIN_SITE, refs=refs)
    patch(GAIN_SITE, GAIN_ORIGINAL, rel(b"\xe9", GAIN_SITE, gain).ljust(len(GAIN_ORIGINAL), b"\x90"))
    return {"volvo-native-cue-suppression": branch, "volvo-active-cue-gain": gain}
