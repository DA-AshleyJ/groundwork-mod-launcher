"""Dealer-only record expansion for the two Fellward crawler offers.

The 31 Steam machine identifiers (0..30) are unchanged. Dealer slot 31
denotes an absent hire. Only the shop sees slot 32. Both machines are
delivered and saved with physical kind 25 and their separate numbered IDs.
"""
from struct import pack

BASE = 0x140000000
NATIVE_COUNT = 31
DONOR = 25


def install_billing(machine, jump, append, compare, crawlers):
    """Persist only legal machine enums, resolving a contract by its own ID."""
    active = {o.kind for o in crawlers}
    # Both Preview 48 profiles used retired BKM317 (17) for the contract.
    # A purchase is keyed by its fleet slot. A rental has a separate spawn
    # ID, so keep that legacy enum and retain the distinct dealer ID only
    # for the live checkout, notification and pending delivery.
    if 32 in active:
        rental = machine(f"""
            movzx eax,byte ptr [rbp+0x30]
            cmp al,32
            jne store
            mov al,17
        store:
            mov byte ptr [rbp+0x15],al
            jmp {BASE+0x4B538EE}
        """, {}, 0x4B538E7)
        jump(0x4B538E7, "0fb64530884515", rental)
        purchase = machine(f"""
            mov byte ptr [rax+rcx*8+0x10],r14b
            test r14b,r14b
            jnz original
            cmp bl,32
            jne original
            mov byte ptr [rax+rcx*8+0x11],17
            jmp {BASE+0x4B55391}
        original:
            mov byte ptr [rax+rcx*8+0x11],bl
            jmp {BASE+0x4B55391}
        """, {}, 0x4B55388)
        jump(0x4B55388, "448874c810885cc811", purchase)

        # The native formatter's dealer-hire-<slug>-<index> ID is also
        # needed before the optional fleet_spawn_id becomes available.
        key = b"fellward-f46x"
        hire = machine(f"""
            movzx eax,r8b
            cmp eax,32
            jne native
            lea rax,[rip+key]
            mov edx,{len(key)}
            jmp {BASE+0x5939408}
        native:
            shl eax,3
            jmp {BASE+0x59393F2}
        """, {"key": append(key, 1)}, 0x59393EB)
        jump(0x59393EB, "410fb6c0c1e003", hire)

    # R8 points one past a 96-byte machine hire. RAX returns its display
    # kind. Never inspect the uninitialised payload of an absent Rust String.
    prefix, suffix = b"runtime-spawn-", b"-fellward-f46x"
    pending = b"dealer-hire-fellward-f46x-"
    resolve = machine(f"""
        movzx eax,byte ptr [r8-3]
        cmp al,17
        jne done
        xor r10d,r10d
        cmp r10,qword ptr [r8-0x30]
        jo pending
        mov r10,[r8-0x20]
        cmp r10,{len(prefix)+len(suffix)+1}
        jb done
        cmp r10,{len(prefix)+len(suffix)+20}
        ja done
        mov r11,[r8-0x28]
        test r11,r11
        jz done
        {compare('r11', prefix, 'done')}
        lea r10,[r11+r10-{len(suffix)}]
        {compare('r10', suffix, 'done')}
        add r11,{len(prefix)}
        jmp digits
    pending:
        mov r10,[r8-0x50]
        cmp r10,{len(pending)+1}
        jb done
        cmp r10,{len(pending)+20}
        ja done
        mov r11,[r8-0x58]
        test r11,r11
        jz done
        {compare('r11', pending, 'done')}
        add r10,r11
        add r11,{len(pending)}
    digits:
        cmp byte ptr [r11],48
        jb done
        cmp byte ptr [r11],57
        ja done
        inc r11
        cmp r11,r10
        jb digits
        mov eax,{32 if 32 in active else DONOR}
    done:
        ret
    """, {})

    # Preserve all temporaries used by the native loops and reserve the
    # Win64 call shadow space. The original conditional branches consume
    # the comparison flags after the register restores.
    for site, expected, address, field in (
        (0x31274EE, "410fb647fd", "r15", None),               # rental register
        (0x4C8EE0D, "3843fd75de", "rbx", "[rsp+32]"),         # owned contract
        (0x4C92B79, "403874105d", "rax+rdx+0x60", "sil"),     # active hire
        (0x4C6FD87, "42385c005d", "rax+r8+0x60", "bl"),       # awaiting delivery
    ):
        end = BASE + site + len(bytes.fromhex(expected))
        resume = f"jmp {end}"
        if site == 0x4C8EE0D:
            resume = f"jne {BASE+0x4C8EDF0}; jmp {end}"
        route = machine(f"""
            sub rsp,64
            mov [rsp+32],rax
            mov [rsp+40],r8
            mov [rsp+48],r10
            mov [rsp+56],r11
            lea r8,[{address}]
            call {BASE+resolve}
            {f'cmp al,{field}; mov rax,[rsp+32]' if field else ''}
            mov r8,[rsp+40]
            mov r10,[rsp+48]
            mov r11,[rsp+56]
            lea rsp,[rsp+64]
            {resume}
        """, {}, site, extra_stack=(4,64))
        jump(site, expected, route)

    # Steam checks the machine kind before comparing the full numbered
    # spawn ID on return. The physical machine is always an EX-76.
    physical = machine(f"""
        movzx eax,byte ptr [rsp+0x2f]
        cmp al,17
        jne original
        mov eax,{DONOR}
    original:
        jmp {BASE+0x4BC4E9B}
    """, {}, 0x4BC4E96)
    jump(0x4BC4E96, "0fb644242f", physical)


def extend_dealer(read, write, append, machine, jump, offers, names, compare):
    crawlers = [o for o in offers if o.numbered_slug in (b"fellward-f30x", b"fellward-f46x")]
    if any(o.kind not in (17, 32) or o.stock_kind != DONOR for o in crawlers):
        raise ValueError("Unexpected Fellward dealer assignment")

    install_billing(machine, jump, append, compare, crawlers)

    def cases(register, destination):
        return "\n".join(f"cmp {register},{o.kind}; je {destination}" for o in crawlers)

    # The machine summary receives the dealer ID directly. Supply the
    # excavator category and title before the native 31-entry jump table.
    summary = "".join(f"""
        cmp r9b,{o.kind}
        jne next_{o.kind}
        mov rdx,[rdx+0x20]
        xor eax,eax
        lea r9,[rip+name_{o.kind}]
        mov r8d,{len(o.title)}
        jmp {BASE+0x4C82254}
    next_{o.kind}:
    """ for o in crawlers)
    entry = machine(summary + f"""
        mov al,5
        cmp r9b,31
        jae {BASE+0x4C82129}
        jmp {BASE+0x4C8211D}
    """, {f"name_{o.kind}": names[f"name_{o.kind}"] for o in crawlers})
    jump(0x4C82115, "b0054180f91f730c", entry)

    # Use the EX-76's actual daily hire calculation in the shop, order and
    # owned detail views, leaving the original transaction ID intact.
    for site, signature, reg, fallback in (
        (0x4C80EB0, "80f91e775a", "cl", 0x4C80F0F),
        (0x4C6C1F9, "83f91e0f87ae010000", "ecx", 0x4C6C3B0),
    ):
        route = machine(f"""
            {cases(reg, 'excavator')}
            cmp {reg},30
            ja {BASE+fallback}
            jmp {BASE+site+len(bytes.fromhex(signature))}
        excavator:
            mov ecx,{DONOR}
            jmp {BASE+site+len(bytes.fromhex(signature))}
        """, {}, site if reg == "ecx" else None)
        jump(site, signature, route)

    for site, signature, reg, fallback, native_case in (
        (0x4C95211, "4183fc1e0f87e5fdffff", "r12d", 0x4C95000, 0x4C95838),
        (0x4C958CA, "4180fc1e0f87c4010000", "r12b", 0x4C95A98, 0x4C95940),
    ):
        route = machine(f"""
            {cases(reg, BASE+native_case)}
            cmp {reg},30
            ja {BASE+fallback}
            jmp {BASE+site+len(bytes.fromhex(signature))}
        """, {}, site)
        jump(site, signature, route)

    extended = [o for o in crawlers if o.kind >= NATIVE_COUNT]
    if not extended:
        return ()
    offer, = extended
    # Pending order IDs are resolved by the numbered constructor. Fetch
    # the EX-76 template first, so no initial slug read can index past 30.
    route = machine(f"""
        movzx eax,r9b
        cmp eax,{offer.kind}
        jne original
        mov eax,{DONOR}
    original:
        shl eax,3
        jmp {BASE+0x4BC4C35}
    """, {}, 0x4BC4C2E)
    jump(0x4BC4C2E, "410fb6c1c1e003", route)

    # Some rental and owned views index tables directly rather than call
    # the title helpers. Copy only those tables, preserving already-patched
    # offers. Extend the copies, never overwrite the next native table.
    relocations = []

    def extend(source, sites, value, *, pointer=False):
        original = read(source, NATIVE_COUNT * 8)
        unused = original[DONOR*8:(DONOR+1)*8]
        expanded = original + unused + pack("<Q", value)
        table = append(expanded, 8)
        if pointer:
            relocations.extend(table+i for i in range(0, len(expanded), 8))
        for site in sites:
            write(site+3, pack("<i", source-site-7), pack("<i", table-site-7))

    title = BASE + names[f"name_{offer.kind}"]
    extend(0xA23D078, (0x4B40C54, 0x4B50447, 0x4B53A5D, 0x4BC2043, 0x4C8FE00, 0x4C90CDE),
           title, pointer=True)
    extend(0xA238B48, (0x31274F6, 0x4B4E126), title, pointer=True)
    extend(0xA23CF80, (0x3127501, 0x4B40C42, 0x4B4E131, 0x4B50452, 0x4B53A52, 0x4BC204E,
                       0x4C8FE0B, 0x4C90CE9), len(offer.title))
    extend(0xA238C40, (0x312750C, 0x4B4E13C), BASE+append(offer.description, 1), pointer=True)
    extend(0xA238D38, (0x3127517, 0x4B4E147), len(offer.description))
    return tuple(relocations)
