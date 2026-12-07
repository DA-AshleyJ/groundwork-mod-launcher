"""Keep trailer dealer actions keyed to the individual delivered body."""

from runtime.man_wagon_drag import DRAWBAR_ID
from runtime.vehicle_dealer_ids import MAN_BODY_DEALER_IDS, MAN_DRAWBAR_DEALER_ID, TIPPER_DEALER_ID


def trailer_product(record, prefix_match, *, man, tipper, drawbar=False):
    """Produce category in R11B and dealer kind in R11D bits 8–15."""
    prefix = b"runtime-low-loader-"
    uk_prefix = b"runtime-aggregate-tipper-"
    code = f"""
        movzx r11d, byte ptr [{record} + 0x230]
        inc r11b
        mov rax, qword ptr [{record} + 0x48]
        test rax, rax
        jz trailer_product_done
    """
    if drawbar:
        code += f"""
            cmp r11b, 2
            jne trailer_try_man_body
            cmp qword ptr [{record} + 0x50], {len(DRAWBAR_ID)}
            jne trailer_try_man_body
            {prefix_match("rax", DRAWBAR_ID, "trailer_try_man_body")}
            mov r11d, {(MAN_DRAWBAR_DEALER_ID << 8) | 2}
            jmp trailer_product_done
        trailer_try_man_body:
        """
    if man:
        tipper_body = MAN_BODY_DEALER_IDS["man-tipper-body"]
        flatbed_body = MAN_BODY_DEALER_IDS["man-flatbed-body"]
        code += f"""
            cmp r11b, 1
            jne trailer_try_uk
            cmp qword ptr [{record} + 0x50], {len(prefix) + 1}
            jne trailer_product_done
            {prefix_match("rax", prefix, "trailer_product_done")}
            cmp byte ptr [rax + {len(prefix)}], '0'
            je trailer_tipper_body
            cmp byte ptr [rax + {len(prefix)}], '1'
            je trailer_flatbed_body
            cmp byte ptr [rax + {len(prefix)}], 'A'
            jb trailer_product_done
            cmp byte ptr [rax + {len(prefix)}], 'Z'
            jbe trailer_flatbed_body
            cmp byte ptr [rax + {len(prefix)}], 'a'
            jb trailer_product_done
            cmp byte ptr [rax + {len(prefix)}], 'z'
            ja trailer_product_done
        trailer_tipper_body:
            mov r11d, {(tipper_body << 8) | 2}
            jmp trailer_product_done
        trailer_flatbed_body:
            mov r11d, {(flatbed_body << 8) | 2}
            jmp trailer_product_done
        trailer_try_uk:
        """
    if tipper:
        code += f"""
            cmp r11b, 2
            jne trailer_product_done
            cmp qword ptr [{record} + 0x50], {len(uk_prefix) + 1}
            jb trailer_product_done
            cmp qword ptr [{record} + 0x50], {len(uk_prefix) + 20}
            ja trailer_product_done
            {prefix_match("rax", uk_prefix, "trailer_product_done")}
            mov r11d, dword ptr [{record} + 0x50]
            sub r11d, {len(uk_prefix)}
            add rax, {len(uk_prefix)}
        trailer_uk_digit:
            cmp byte ptr [rax], '0'
            jb trailer_stock_platform
            cmp byte ptr [rax], '9'
            ja trailer_stock_platform
            inc rax
            dec r11d
            jnz trailer_uk_digit
            mov r11d, {(TIPPER_DEALER_ID << 8) | 2}
            jmp trailer_product_done
        trailer_stock_platform:
            mov r11d, 2
        """
    return code + "\ntrailer_product_done:\n"


def patch_trailer_fleet(jump, stub, prefix_match, *, man, tipper, drawbar=False):
    # The stock resolver supplies the Product enum and the kind byte both to
    # the detail card and to the sale confirmation's per-record revalidation.
    # Keep the native instance index and stable-ID hash on that path.
    resolver = stub(f"""
        lea r10, [rax + rcx]
        {trailer_product("r10", prefix_match, man=man, tipper=tipper, drawbar=drawbar)}
        movzx eax, r11b
        mov edx, r11d
        shr edx, 8
        ret
    """)
    jump(0x144C992ED, bytes.fromhex("0fb6840830020000fec0"), resolver)

    # Category 2 cards include multiple vehicles, just as categories 0 and
    # 0x13 already do. Reuse the game's existing dealer-kind comparison.
    compare_site = 0x144C4C9A6
    compare_kind = stub("""
        cmp dword ptr [rbp + 0x758], 2
        je 0x144c4c940
        cmp dword ptr [rbp + 0x758], 0x13
        je 0x144c4c940
        cmp dword ptr [rbp + 0x758], 0
        je 0x144c4c940
        jmp 0x144c4c9b8
    """, compare_site)
    jump(compare_site, bytes.fromhex("83bd5807000013749183bd58070000007488"), compare_kind)

    # The pending-order ledger counts records before and after a delivery.
    # Counting the entire low-loader vector can falsely complete another
    # product's pending delivery as well as inflate the owned count.
    count_site = 0x144B87010
    count = stub(f"""
        cmp dl, 1
        jb stock_count
        cmp dl, 4
        ja stock_count
        xor r10d, r10d
        mov r9, qword ptr [rcx + 0x29f8]
        test r9, r9
        jz count_done
        mov rcx, qword ptr [rcx + 0x29f0]
    next_trailer:
        {trailer_product("rcx", prefix_match, man=man, tipper=tipper, drawbar=drawbar)}
        cmp r11b, dl
        jne advance_trailer
        cmp dl, 2
        jne count_trailer
        shr r11d, 8
        cmp r11b, r8b
        jne advance_trailer
    count_trailer:
        inc r10
    advance_trailer:
        add rcx, 0x238
        dec r9
        jnz next_trailer
    count_done:
        mov rax, r10
        ret
    stock_count:
        push rsi
        push rdi
        movzx eax, dl
        jmp 0x144b87015
    """)
    jump(count_site, bytes.fromhex("56570fb6c2"), count)


def patch_man_machine_fleet(jump, stub, prefix_match, *, spawn_id, dealer_kind, native_kind):
    # Machine cards enumerate the actual fleet array and save its index in
    # each action row. Match the MAN's durable identity before that stock
    # machinery creates an owned row or queues a sale.
    compare_site = 0x144C4CFF3
    compare = stub(f"""
        cmp byte ptr [r14 + 0x616], {native_kind}
        jne stock_machine
        cmp qword ptr [r14 + 0x10], {len(spawn_id)}
        jne stock_machine
        mov rax, qword ptr [r14 + 8]
        test rax, rax
        jz stock_machine
        {prefix_match("rax", spawn_id, "stock_machine")}
        mov eax, {dealer_kind}
        jmp machine_card
    stock_machine:
        movzx eax, byte ptr [r14 + 0x616]
    machine_card:
        cmp al, byte ptr [rbp + 0x798]
        movzx eax, byte ptr [rbp + 0x798]
        lea r14, [r14 + 0x620]
        jne 0x144c4cfe0
        jmp 0x144c4d00a
    """, compare_site)
    jump(compare_site, bytes.fromhex("0fb68598070000413886160600004d8db62006000075d6"), compare)
