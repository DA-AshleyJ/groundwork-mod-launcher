"""Drive the MAN's ten resident hook meshes independently from the tipper."""
from struct import unpack_from

from man_pto_01410 import HOOK_LINK, HOOK_OWNER, HOOK_PHASE
from vehicle_man import (HOOK_PART_COUNT as PART_COUNT, HOOK_STEPS as STEPS,
                         HOOK_TRACK_BYTES as TRACK_BYTES, validate_hook_motion)

BASE = 0x140000000
SPAWN = 0x484317B
POSE = 0x3FB6515
MATERIAL = b"MAN_Stowed_Hook/"
SCALE_TAG = 0x3F7FFC00
POSE_BYTES = "498b12483b95e0010000"


def install_truck_hooklift(read, append, machine, jump, *, state, track):
    validate_hook_motion(track)
    # Only omit this runtime ID from the stock rigid dump-bed iterator.
    # RDX points one machine past the candidate. Leave the actual kind alone.
    from man_drawbar_01410 import MAN_ID, compare_bytes
    site = 0x728512A
    receptor = machine(f"""
        push r11
        movzx ecx,byte ptr [rdx-10]
        cmp ecx,9
        jne done
        cmp qword ptr [rdx-0x620],0
        jl done
        cmp qword ptr [rdx-0x610],{len(MAN_ID)}
        jne done
        mov r11,[rdx-0x618]
        test r11,r11
        jz done
        {compare_bytes("r11",MAN_ID,"done")}
        mov ecx,23
    done:
        pop r11
        cmp ecx,22
        jmp {BASE+site+7}
    """, {}, site, extra_stack=(2,8))
    jump(site,"0fb649f683f916",receptor)

    # Read the detachable volume directly in the HUD. Writing the same
    # number to Machine.payload_m3 would generate a duplicate rigid load.
    for site, signature, actor, stock, volume, capacity in (
        (0x4BB1F05,"f30f10bee8050000","rsi","movss xmm7,[rsi+0x5e8]","xmm7","xmm6"),
        (0x4BB74B9,"f30f1080e8050000","rax","movss xmm0,[rax+0x5e8]","xmm0",None),
        (0x4BB73E6,"0f57c90f2e05e00cd404","rax","","xmm6","xmm0"),
    ):
        limit = f"movss {capacity},[rip+limit]" if capacity else ""
        after = ""
        if site==0x4BB73E6:
            after = f"xorps xmm1,xmm1; lea r11,[rip+epsilon]; ucomiss xmm0,[r11]"
        refs = {"hook_state":state}
        if after:
            refs["epsilon"] = site+10+0x4d40ce0
        hud = machine(f"""
            pushfq
            push r11
            {stock}
            cmp byte ptr [{actor}+0x616],9
            jne done
            cmp qword ptr [{actor}],0
            jl done
            cmp qword ptr [{actor}+16],{len(MAN_ID)}
            jne done
            mov r11,[{actor}+8]
            test r11,r11
            jz done
            {compare_bytes("r11",MAN_ID,"done")}
            lea r11,[rip+hook_state]
            cmp dword ptr [r11+0x1c4],0
            je done
            movss {volume},[r11+0x1c4]
            {limit}
        done:
            pop r11
            popfq
            {"push r11" if after else ""}
            {after}
            {"pop r11" if after else ""}
            jmp {BASE+site+len(bytes.fromhex(signature))}
        limit: .float 11.51
        """,refs,site,extra_stack=(3,16))
        jump(site,signature,hud)
    samples = append(track, 16)
    first, second = unpack_from("<QQ", MATERIAL)
    spawn = machine(f"""
        mov rax,qword ptr [rbp+0xfd0]
        test rax,rax
        jz stock
        cmp qword ptr [rax+0x10],19
        jb stock
        mov rax,qword ptr [rax+8]
        test rax,rax
        jz stock
        mov r10,{first}
        cmp qword ptr [rax],r10
        jne stock
        mov r10,{second}
        cmp qword ptr [rax+8],r10
        jne stock
        cmp byte ptr [rax+17],0x2f
        jne stock
        movzx r11d,byte ptr [rax+16]
        sub r11d,0x30
        cmp r11d,{PART_COUNT-1}
        ja stock
        cmp dword ptr [r8+0x1c],0x3f7fffef
        jb stock
        cmp dword ptr [r8+0x1c],0x3f800009
        ja stock
        or r11d,{SCALE_TAG}
        mov dword ptr [r8+0x1c],r11d
        mov dword ptr [r8+0x20],r11d
        mov dword ptr [r8+0x24],r11d
        call {BASE+0x61574B0}
        mov rcx,qword ptr [rbp+0x198]
        test rcx,rcx
        cmove rcx,qword ptr [rbp+0x1a0]
        mov rdx,qword ptr [rcx+0x10]
        mov rax,qword ptr [rcx]
        sub rax,rdx
        cmp rax,0x18
        jae append_joint
        mov qword ptr [rsp+0x20],1
        mov r8d,0x18
        mov r9d,1
        call {BASE+0x94D48E0}
        mov rcx,qword ptr [rbp+0x198]
        test rcx,rcx
        cmove rcx,qword ptr [rbp+0x1a0]
        mov rdx,qword ptr [rcx+0x10]
    append_joint:
        mov r8,qword ptr [rcx+8]
        lea rax,[rip+joint_command]
        mov qword ptr [r8+rdx],rax
        mov rax,0x0900000000000e00
        mov qword ptr [r8+rdx+8],rax
        mov rax,qword ptr [rbp+0x180]
        mov qword ptr [r8+rdx+0x10],rax
        add rdx,0x18
        mov qword ptr [rcx+0x10],rdx
        jmp {BASE+SPAWN+5}
    stock:
        call {BASE+0x61574B0}
        jmp {BASE+SPAWN+5}
    """, {"joint_command":0x528E440}, SPAWN)
    jump(SPAWN, "e830439101", spawn)

    if read(0x3FB62D4, 7) != bytes.fromhex("80bd9801000000"):
        raise ValueError("Unexpected resident hook iteration target")
    pose = machine(f"""
        mov rdx,qword ptr [r10]
        cmp dword ptr [r13],14
        jne stock
        cmp word ptr [r13+4],0
        jne stock
        cmp byte ptr [r13+6],9
        jne stock
        mov edx,dword ptr [r14+0x1c]
        cmp dword ptr [r14+0x20],edx
        jne stock
        cmp dword ptr [r14+0x24],edx
        jne stock
        and edx,-16
        cmp edx,{SCALE_TAG}
        jne stock
        mov rdx,qword ptr [r10]
        mov qword ptr [rsp+0x10],rax
        movups xmmword ptr [rsp],xmm0
        mov qword ptr [rsp+0x18],rcx
        inc rdx
        xor eax,eax
        lea r8,[rip+hook_state]
        cmp qword ptr [r8+{HOOK_OWNER}],rdx
        jne resident_sample
        movss xmm0,dword ptr [r8+{HOOK_PHASE}]
        mulss xmm0,dword ptr [rip+steps]
        cvtss2si eax,xmm0
        cmp eax,{STEPS}
        ja reset_step
        jmp resident_sample
    reset_step:
        xor eax,eax
    resident_sample:
        mov r9d,dword ptr [r14+0x1c]
        and r9d,15
        imul r9d,r9d,{TRACK_BYTES}
        shl eax,5
        add r9d,eax
        lea r8,[rip+arm_samples]
        movups xmm0,xmmword ptr [r8+r9]
        movups xmmword ptr [r14],xmm0
        mov eax,dword ptr [r8+r9+16]
        mov dword ptr [r14+0x10],eax
        mov eax,dword ptr [r8+r9+20]
        mov dword ptr [r14+0x14],eax
        mov eax,dword ptr [r8+r9+24]
        mov dword ptr [r14+0x18],eax
        mov rcx,qword ptr [rsp+0x18]
        mov eax,dword ptr [rbp+0x250]
        mov dword ptr [rcx],eax
        movups xmm0,xmmword ptr [rsp]
        mov rax,qword ptr [rsp+0x10]
        mov r11,r15
        mov r15,rax
        jmp {BASE+0x3FB62D4}
    stock:
        mov rdx,qword ptr [r10]
        cmp rdx,qword ptr [rbp+0x1e0]
        jmp {BASE+POSE+10}
    steps: .float {float(STEPS)}
    """, {"hook_state":state, "arm_samples":samples}, POSE)
    jump(POSE, POSE_BYTES, pose)

    # The low-loader solver normally pulls the truck backwards in mode 5
    # and sinks the chassis datum with deck progress. The MAN has a rigid
    # chassis. Keep its datum seated while the hook drives the deck locally.
    # ManDragStep restores the saved travel before publishing the next pose.
    solver = 0x73ED31E
    rigid = machine(f"""
        pushfq
        push r11
        push rax
        lea r11,[rip+hook_state]
        cmp qword ptr [r11+{HOOK_LINK}],rdi
        jne stock
        cmp qword ptr [rdi],1
        jne stock
        cmp byte ptr [rdi+0x230],0
        jne stock
        mov rax,qword ptr [rdi+8]
        inc rax
        cmp qword ptr [r11+{HOOK_OWNER}],rax
        jne stock
        movzx eax,byte ptr [rdi+0x232]
        sub eax,3
        cmp eax,2
        ja stock
        mov eax,dword ptr [rdi+0x1e4]
        cmp eax,0x3f800000
        ja stock
        mov qword ptr [r11+0x188],rdi
        mov dword ptr [r11+0x190],eax
        mov al,byte ptr [rdi+0x232]
        mov byte ptr [r11+0x194],al
        mov byte ptr [rdi+0x232],2
        mov dword ptr [rdi+0x1e4],0
    stock:
        pop rax
        pop r11
        popfq
        movzx esi,byte ptr [rdi+0x232]
        jmp {BASE+solver+7}
    """, {"hook_state":state},solver,extra_stack=(5,24))
    jump(solver,"0fb6b732020000",rigid)

    # The hydraulic update supplies the exact MAN body's travel every frame.
    # Disable the native automatic deck step for that one controlled body.
    for site, signature, body, operation in (
        (0x73EDACF, "f30f588570670000", "rdi", "addss xmm0,dword ptr [rbp+0x6770]"),
        (0x73EDB7A, "f30f5c8570670000", "rdi", "subss xmm0,dword ptr [rbp+0x6770]"),
        (0x791588C, "f30f5805d07e9503", "r13", "addss xmm0,dword ptr [r11]"),
        (0x791585B, "f30f5805fd7e9503", "r15", "addss xmm0,dword ptr [r11]"),
    ):
        refs = {"hook_state":state}
        if "r11" in operation:
            displacement = unpack_from("<i", bytes.fromhex(signature), 4)[0]
            refs["stock_step"] = site + 8 + displacement
            operation = "lea r11,[rip+stock_step]; " + operation
        branch = machine(f"""
            push r11
            lea r11,[rip+hook_state]
            cmp qword ptr [r11+{HOOK_LINK}],{body}
            je linked
            cmp qword ptr [r11+0x68],{body}
            jne stock
        linked:
            cmp dword ptr [r11+{HOOK_PHASE}],0
            jne finish
        stock:
            {operation}
        finish:
            pop r11
            jmp {BASE+site+8}
        """, refs, site, extra_stack=(2,8))
        jump(site, signature, branch)
