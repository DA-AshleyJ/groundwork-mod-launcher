"""Per-record interaction titles for the checked Steam 0.1.4.10 layout."""

BASE = 0x140000000

# Both the standard interaction and the context hint format "Enter the ...".
# The second hint still has its machine array base and byte offset separately.
DETAILS = (
    (0x4B83E42, "e8d9a2fcff", "mov r8,rdi", "rsi"),  # enter
    (0x4BB90C4, "0fb69408160600004889d9e84c50f9ff", "lea r8,[rax+rcx]", "rbx"),
    (0x4BB5BA8, "e87385f9ff", "mov r8,rax", "rsi"),  # exit
    (0x4B84931, "e8ea97fcff", "mov r8,rdi", "rsi"),  # inspect
    (0x4BB707B, "e8a070f9ff", "mov r8,rsi", "rdi"),  # equipment
)
INLINE = (
    (0x4B7E607, "30a56b05", "5de96b05"),  # fuel warning
    (0x4BB15D7, "60756805", "8db96805"),  # current machine
    (0x4BB3EA5, "924c6805", "bf906805"),  # vehicle controls
)
TITLES = (
    (0x4BB36D0, "e8cbb2d302", "rsi"),
    (0x4BB47CA, "e8d1a1d302", "rdx"),
)


def install(machine, jump, identity, titles):
    """Resolve a machine in R8 to a UTF-8 slice in RAX/RDX, retaining R8.

    The hire contract has a separate billing ID. Both hire and purchase use
    the same numbered machine constructor. Only a matching physical kind AND
    spawn ID may change the title. Keep stock descriptions and controls.
    """
    # The existing spawn matchers use R10/R11 as temporaries. Restrict the
    # leaf to registers also clobbered by the inlined stock lookups.
    identity = identity.replace("r10", "rdx").replace("r11", "r9")
    cases = []
    refs = {}
    for kind, (address, length) in titles.items():
        refs[f"title_{kind}"] = address
        cases.append(f"""
            cmp eax,{kind}
            jne next_{kind}
            lea rax,[rip+title_{kind}]
            mov edx,{length}
            ret
        next_{kind}:
        """)
    resolve = machine(identity + "\nmatched:\n" + "\n".join(cases) + """
    stock:
        movzx eax,byte ptr [r8+0x616]
        lea rdx,[rip+lengths]
        mov rdx,[rdx+rax*8]
        lea r9,[rip+names]
        mov rax,[r9+rax*8]
        ret
    """, {**refs, "names": 0xA238B48, "lengths": 0xA23CF80}, None)

    def route(site, expected, code):
        resume = BASE + site + len(bytes.fromhex(expected))
        jump(site, expected, machine(code + f"\njmp {resume}", {}, site))

    for site, expected, record, dest in DETAILS:
        route(site, expected, f"""
            {record}
            call {BASE + resolve}
            mov rcx,{dest}
            mov r9,rdx
            mov rdx,rax
            movzx eax,byte ptr [r8+0x616]
            shl eax,3
            mov r8,r9
            call {BASE + 0x4B4E13C}
        """)

    for site, names, lengths in INLINE:
        expected = "0fb68016060000c1e003488d0d" + names + "488b0c08488d15" + lengths + "488b1410"
        route(site, expected, f"""
            mov r8,rax
            call {BASE + resolve}
            mov rcx,rax
            movzx eax,byte ptr [r8+0x616]
            shl eax,3
        """)

    for site, expected, record in TITLES:
        route(site, expected, f"""
            mov r8,{record}
            call {BASE + resolve}
        """)
