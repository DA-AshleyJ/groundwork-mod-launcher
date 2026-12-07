"""Compile the enabled WL-19-compatible packages into one isolated 0.1.4.8 runtime."""

from dataclasses import dataclass
from hashlib import sha256
import re
from struct import iter_unpack, pack, pack_into, unpack_from

from runtime.build_volvo_additive_probe import CLOUD_APP_ENABLED, CLOUD_APP_IAT, STOCK_PROFILE, assemble
from runtime.build_volvo_override import STEAM_0148, STEAM_0148_INDEX_CALLS, aligned, pefile
from runtime.build_man_body_orders import DRAWBAR_TOKEN, UK_TIPPER_TOKEN, install_man_body_orders, patch_pending_trailer_ids
from runtime.man_body_dealer_fleet import patch_man_machine_fleet, patch_trailer_fleet
from runtime.man_pickup_admission import patch_man_pickup
from runtime.vehicle_dealer_ids import (
    MAN_BODY_DEALER_IDS, MAN_DEALER_ID, MAN_DRAWBAR_DEALER_ID, OFFER_SLOTS, TIPPER_DEALER_ID,
    loader_offers, runtime_save_profile,
)
from runtime.man_wagon_drag import DRAWBAR_ID as DRAWBAR_SPAWN


INPUT_SHA256 = "1d9af76cfa431bcac7af652fec4f59ca5d39a5e071b3caaa6dde8a1d7309d28d"
CATALOGUE = 0x14A0D49C8
ROW_SIZE = 56
ROW_COUNT = 40
STOCK_INDEX = 9
STOCK_KIND = 15
MAN_BASE_KIND = 9
MAN_BASE_ROW = 18
MAN_SPAWN = b"hooklift-probe-truck"
MAN_MODEL_ALIASES = (
    (b"models/manhl.glb", b"models/dt-88.glb"),
    (b"models/manhl.bc7.glb", b"models/dt-88.bc7.glb"),
)
PROFILE = b"groundwork-mods-test"


@dataclass(frozen=True)
class EnabledVehicle:
    mod_id: str
    name: str
    model: bytes
    thumbnail: bytes | None = None


TIPPER_INPUT_SHA256 = {
    "ea1458a1a26ba8dec6fe7e349ba8feb8e7b901c305b643d9467ada5ab1c86680",
    "2b086fe5da426c56d588926fdcdcf91b17e2b38ac8b53d33286cfcd33306401d",
}


def map_profile(value):
    if not isinstance(value, str) or not re.fullmatch(r"gws-map-[0-9a-f]{12}", value):
        raise ValueError("Invalid map save profile")
    return value.encode("ascii")


def build(source, target, enabled, *, tipper=False, profile_name=None, man_seed=None, man_art=None,
          body_art=None, man_lights=False, man_drawbar=False, drawbar_art=None, drawbar_assets=None):
    row_count = ROW_COUNT + int(tipper)
    if man_drawbar and not man_seed:
        raise ValueError("The MAN drawbar requires the MAN runtime")
    if drawbar_assets is not None and not man_drawbar:
        raise ValueError("Drawbar assets require a distinct drawbar dealer offer")
    mods = sorted(enabled, key=lambda mod: mod.mod_id)
    if not (mods or man_seed) or len(mods) > len(OFFER_SLOTS):
        raise ValueError(f"Enable between 1 and {len(OFFER_SLOTS)} vehicle packages")
    dealer_ids = loader_offers((mod.mod_id for mod in mods), man=man_seed is not None)
    if sum(len(mod.model) for mod in mods) > 512 * 1024 * 1024:
        raise ValueError("The enabled vehicle models exceed 512 MiB in total")
    if len(PROFILE) != len(b"groundwork-vlv-probe"):
        raise ValueError("The isolated profile must have the native profile length")
    image = bytearray(source.read_bytes())
    source_hash = sha256(image).hexdigest()
    permitted_seeds = ({man_seed} if man_seed is not None else
                       TIPPER_INPUT_SHA256 if tipper else {INPUT_SHA256, STEAM_0148})
    if source_hash not in permitted_seeds:
        raise ValueError("Shared vehicles require the verified Steam 0.1.4.8 build")
    from_stock = source_hash == STEAM_0148
    pe = pefile.PE(data=image, fast_load=True)
    optional = pe.OPTIONAL_HEADER
    base = optional.ImageBase
    tail = pe.sections[-1]
    if from_stock:
        section_header = tail.get_file_offset() + 40
        if (section_header + 80 > min(section.PointerToRawData for section in pe.sections)
                or any(image[section_header:section_header + 80])):
            raise ValueError("No free section headers in the checked Steam executable")
        data_rva = aligned(max(section.VirtualAddress + max(section.SizeOfRawData, section.Misc_VirtualSize)
                               for section in pe.sections), optional.SectionAlignment)
        data_offset = aligned(len(image), optional.FileAlignment)
        code_rva = data_rva + optional.SectionAlignment
        code_offset = data_offset + optional.FileAlignment
        flag = base + data_rva
        origin = base + code_rva
    else:
        flags_section = b".ptodata" if tipper else (b".manptoi" if man_seed is not None else b".cabdata")
        tail_section = b".tipshop" if tipper else (b".manpad" if man_seed is not None else b".lcdrpm")
        flags = next(section for section in pe.sections if section.Name.rstrip(b"\0") == flags_section)
        if tail.Name.rstrip(b"\0") != tail_section or tail.PointerToRawData + tail.SizeOfRawData != len(image):
            raise ValueError("Unexpected private PE layout")
        flag_offset = 0x40 if tipper else (0x3b8 if man_seed is not None else 0x18)
        allowed_sizes = (flag_offset, 0x180) if tipper else ((0x3b6,) if man_seed is not None else (flag_offset,))
        if (flags.Misc_VirtualSize not in allowed_sizes or flags.SizeOfRawData <= flag_offset
                or pe.get_data(flags.VirtualAddress + flag_offset, 1) != b"\0"):
            raise ValueError("No reserved writable byte for the delivery tag")
        flag = base + flags.VirtualAddress + flag_offset
        pack_into("<I", image, flags.get_field_absolute_offset("Misc_VirtualSize"), max(flags.Misc_VirtualSize, flag_offset + 1))
        origin = base + tail.VirtualAddress + tail.SizeOfRawData
    body = bytearray()
    unwind_directory = optional.DATA_DIRECTORY[3]
    relocation_directory = optional.DATA_DIRECTORY[5]
    functions = list(iter_unpack("<III", pe.get_data(unwind_directory.VirtualAddress, unwind_directory.Size)))
    aliases = []

    def read(address, count):
        rva = address - base
        offset = pe.get_offset_from_rva(rva)
        return bytes(image[offset:offset + count])

    def write(address, data):
        offset = pe.get_offset_from_rva(address - base)
        image[offset:offset + len(data)] = data

    def need(address, original):
        if read(address, len(original)) != original:
            raise ValueError(f"Unexpected native bytes at {address:#x}")

    def append(data, alignment=1):
        body.extend(bytes(-len(body) % alignment))
        address = origin + len(body)
        body.extend(data)
        return address

    def stub(source_code, frame_site=None, *, extra_stack=None):
        address = origin + aligned(len(body), 16)
        code = assemble(source_code, address)
        append(code, 16)
        if frame_site is not None:
            parents = [entry for entry in functions if entry[0] <= frame_site - base < entry[1]]
            if len(parents) != 1:
                raise ValueError(f"Expected one native frame at {frame_site:#x}")
            aliases.append((address, len(code), parents[0], extra_stack))
        return address

    def jump(address, original, target):
        need(address, original)
        replacement = b"\xe9" + pack("<i", target - address - 5)
        write(address, replacement.ljust(len(original), b"\x90"))

    def redirect_call(address, old_target, new_target):
        need(address, b"\xe8" + pack("<i", old_target - address - 5))
        write(address, b"\xe8" + pack("<i", new_target - address - 5))

    def rip_ref(site, register_bytes, old_target, new_target):
        need(site, register_bytes + pack("<i", old_target - site - 7))
        write(site + 3, pack("<i", new_target - site - 7))

    def immediate(address, old, new, fmt="<i"):
        need(address, pack(fmt, old))
        write(address, pack(fmt, new))

    def stub_with_refs(code, refs, frame_site=None, *, extra_stack=None):
        markers = {name: (0xb89392132943ca01 + i).to_bytes(8, "little")
                   for i, name in enumerate(refs)}
        trailer = "\n".join(
            f"{name}:\n.byte {','.join(map(str, marker))}"
            for name, marker in markers.items()
        )
        address = stub(code + "\n" + trailer, frame_site, extra_stack=extra_stack)
        start = address - origin
        end = len(body)
        for name, target in refs.items():
            marker = body.index(markers[name], start, end)
            uses = 0
            for pos in range(start, end - 6):
                if body[pos] >> 4 == 4 and body[pos + 1] == 0x8d and body[pos + 2] & 0xc7 == 5:
                    operand, instruction_end = pos + 3, pos + 7
                elif body[pos] == 0x88 and body[pos + 1] & 0xc7 == 5:
                    operand, instruction_end = pos + 2, pos + 6
                else:
                    continue
                if instruction_end + unpack_from("<i", body, operand)[0] == marker:
                    pack_into("<i", body, operand, target - origin - instruction_end)
                    uses += 1
            if uses != 1:
                raise ValueError(f"Expected one relocation for {name}, found {uses}")
        return address

    def literal(label, value):
        return f"{label}:\n.byte {','.join(map(str, value))}"

    def compare(pointer, value, mismatch, offset=0):
        checks = []
        for position in range(0, len(value), 4):
            part = value[position:position + 4]
            at = offset + position
            if len(part) == 4:
                checks.append(f"cmp dword ptr [{pointer}+{at}], {int.from_bytes(part, 'little')}")
                checks.append(f"jne {mismatch}")
            else:
                for i, byte in enumerate(part):
                    checks.append(f"cmp byte ptr [{pointer}+{at+i}], {byte}")
                    checks.append(f"jne {mismatch}")
        return "\n".join(checks)

    entries = [(dealer_ids[mod.mod_id], mod) for mod in mods]
    if man_seed:
        entries.append((MAN_DEALER_ID, EnabledVehicle("man-hooklift", "MAN TGS Hooklift", b"", man_art)))
    offer_mask = sum(1 << kind for kind, _ in entries)
    bodies = []
    if man_seed:
        for i, (key, kind) in enumerate(MAN_BODY_DEALER_IDS.items()):
            label = ("MAN Hooklift Tipper Body", "MAN Hooklift Flatbed Body")[i]
            bodies.append((len(entries), kind, label.encode("ascii"), f"runtime-low-loader-{i}".encode("ascii"), 0x90+i))
            entries.append((kind, EnabledVehicle(key, label, b"", body_art[key] if body_art else None)))
    if man_drawbar:
        key, kind, label = "man-hooklift-drag", MAN_DRAWBAR_DEALER_ID, "MAN Hooklift Drawbar"
        bodies.append((len(entries), kind, label.encode("ascii"), DRAWBAR_SPAWN, DRAWBAR_TOKEN))
        entries.append((kind, EnabledVehicle(key, label, b"", drawbar_art)))
    trailer_offers = {kind for _, kind, _, _, _ in bodies}
    thumbnails = []
    for index, (kind, mod) in enumerate(entries):
        artwork = mod.thumbnail
        if artwork is None:
            continue
        if not artwork.startswith(b"\x89PNG\r\n\x1a\n") or not 24 < len(artwork) <= 2_000_000:
            raise ValueError(f"Invalid PNG dealer thumbnail for {mod.mod_id}")
        image_slug = f"gwm{index:02d}".encode("ascii")
        thumbnails.append((index, kind, image_slug, artwork))
    if profile_name is not None:
        map_profile(profile_name)
    if man_seed is None:
        profile = append(runtime_save_profile(profile_name, dealer_ids, tipper).encode("ascii"))
    table_site = 0x144C16AD3
    table_address = table_site + 7 + unpack_from("<i", read(table_site, 7), 3)[0] if tipper else CATALOGUE
    stock = read(table_address, ROW_SIZE * row_count)
    row = stock[STOCK_INDEX * ROW_SIZE:(STOCK_INDEX + 1) * ROW_SIZE]
    if row[52:54] != bytes([0, STOCK_KIND]):
        raise ValueError("Unexpected WL-19 catalogue record")
    offers = bytearray()
    for kind, mod in entries:
        man = kind == MAN_DEALER_ID and man_seed is not None
        body_offer = kind in trailer_offers
        template = 22 if body_offer else MAN_BASE_ROW if man else STOCK_INDEX
        desc = ("Drawbar trailer for detachable hooklift bodies" if kind == MAN_DRAWBAR_DEALER_ID else
                "Detachable hooklift body" if body_offer else
                "Hooklift truck" if man else f"{mod.name} · Articulated wheel loader").encode("utf-8")
        model_row = stock[template * ROW_SIZE:(template + 1) * ROW_SIZE]
        if man and model_row[52:54] != bytes([0, MAN_BASE_KIND]):
            raise ValueError("Unexpected DT-88 catalogue record")
        offer = bytearray(model_row)
        pack_into("<QQ", offer, 16, append(desc), len(desc))
        offer[53] = kind
        offers.extend(offer)
    # The late texture binding pass scans two catalogue rows per iteration.
    # Keep its second comparison in bounds when the final row is unpaired.
    count = row_count + len(entries)
    padding = bytes(52) + b"\xff\xff" + bytes(2) if count % 2 else b""
    catalogue = append(stock + offers + padding, 8)
    for site, register, index in (
        (0x144C16AD3, b"\x48\x8d\x15", 0),
        (0x144C16AF4, b"\x48\x8d\x15", 35),
        (0x144C16B2E, b"\x48\x8d\x15", 0),
    ):
        offset = index * ROW_SIZE
        rip_ref(site, register, table_address + offset, catalogue + offset)
    immediate(0x144C16B5B, -(row_count + 1) * ROW_SIZE, -(count + 1) * ROW_SIZE)
    immediate(0x144C16BAB, -(row_count + 1) * ROW_SIZE, -(count + 1) * ROW_SIZE)
    immediate(0x144C16C14, row_count * ROW_SIZE, count * ROW_SIZE)
    for site in (0x144C16B8A, 0x144C3264A):
        immediate(site, 0x108211B0, 0x108211B0 & ~offer_mask)

    lookup = 0x144C3EE98
    checks = []
    refs = {}
    for index, (kind, _) in enumerate(entries):
        if kind in trailer_offers:
            continue
        refs[f"row_{index}"] = catalogue + (row_count + index) * ROW_SIZE
        checks.append(f"""
            cmp dl, {kind}
            jne row_next_{index}
            lea rax, [rip + row_{index}]
            ret
        row_next_{index}:
        """)
    jump(lookup, bytes.fromhex("80fa1f730f"), stub_with_refs("".join(checks) + """
        cmp dl, 0x1f
        jae 0x144c3eeac
        jmp 0x144c3ee9d
    """, refs))

    # The showroom uses the catalogue row to address its preview vector.
    # Extend the vector and keep the additional offer IDs distinct in the
    # image asset names. Offers without artwork retain the stock fallback.
    if thumbnails or tipper:
        for site, old, new, fmt in (
            (0x143B54A07, row_count, count, "<b"),
            (0x143B54A2E, row_count - 1, count - 1, "<b"),
            (0x143B54A43, row_count, count, "<i"),
            (0x143B54A4A, -row_count, -count, "<b"),
            (0x143B54A5F, row_count * 24, count * 24, "<i"),
            (0x143B54A6A, row_count * 24 + 8, count * 24 + 8, "<i"),
            (0x143B54B10, row_count, count, "<i"),
            (0x143B54B76, row_count - 1, count - 1, "<b"),
            (0x143B54B83, row_count - 1, count - 1, "<b"),
            (0x143B54B9A, row_count - 2, count - 2, "<b"),
            (0x143B54BF4, -(row_count - 1), -(count - 1), "<b"),
            (0x143B54C22, row_count - 1, count - 1, "<i"),
            (0x143B54CD7, row_count, count, "<b"),
            (0x143B54CD9, row_count, count, "<i"),
        ):
            immediate(site, old, new, fmt)
        rip_ref(0x143B54CFD, b"\x4c\x8d\x35", table_address + 53, catalogue + 53)
        immediate(0x143B54D8F, 0x108211B0, 0x108211B0 & ~offer_mask)

        rip_ref(0x143B54F88, b"\x4c\x8d\x3d", table_address, catalogue)
        pair_end = 0x6D + ((count + 1) // 2) * (2 * ROW_SIZE)
        for site in (0x143B55396, 0x143B553D2):
            immediate(site, 0x6D + ((row_count + 1) // 2) * (2 * ROW_SIZE), pair_end)

        names, slugs = [], []
        for index, kind, image_slug, _ in thumbnails:
            category = 2 if kind in trailer_offers else 0
            names.append(f"""
                cmp cl, {category}
                jne slug_next_{index}
                cmp dl, {kind}
                jne slug_next_{index}
                lea rax, [rip + image_slug_{index}]
                mov edx, {len(image_slug)}
                ret
            slug_next_{index}:
            """)
            slugs.append(literal(f"image_slug_{index}", image_slug))
        art_site = 0x144C3EBE0
        art_before = read(art_site, 7) if tipper else bytes.fromhex("89d0ba0a000000")
        art_fallback = (f"jmp {art_site + 5 + unpack_from('<i', art_before, 1)[0]}" if tipper else
                        "mov eax, edx; mov edx, 0xa; jmp 0x144c3ebe7")
        jump(art_site, art_before, stub(f"""
            {"".join(names)}
        stock:
            {art_fallback}
            {"\n".join(slugs)}
        """))

    preview_rows = []
    for index, kind, _, _ in thumbnails:
        if kind in trailer_offers:
            continue
        preview_rows.append(f"""
            cmp ebx, {kind}
            jne preview_next_{index}
            mov eax, {row_count + index}
            jmp 0x144c16d6c
        preview_next_{index}:
        """)
    card = 0x144C16C88
    jump(card, bytes.fromhex("4883ff150f8716010000"), stub(f"""
        mov eax, {offer_mask}
        bt eax, ebx
        jnc stock
        test edi, edi
        jne stock
        {"".join(preview_rows)}
        mov eax, {STOCK_INDEX}
        jmp 0x144c16d6c
    stock:
        cmp rdi, 0x15
        ja 0x144c16da8
        jmp 0x144c16c92
    """, card))

    label = 0x147874690
    names, literals = [], []
    for index, (kind, mod) in enumerate(entries):
        if kind in trailer_offers:
            continue
        name = mod.name.encode("utf-8")
        names.append(f"""
            cmp cl, {kind}
            jne name_next_{index}
            lea rax, [rip + name_{index}]
            mov edx, {len(name)}
            ret
        name_next_{index}:
        """)
        literals.append(literal(f"name_{index}", name))
    jump(label, bytes.fromhex("0fb6c1c1e003"), stub("".join(names) + """
        movzx eax, cl
        shl eax, 3
        jmp 0x147874696
    """ + "\n".join(literals)))

    if bodies:
        from runtime.man_body_identity import install_body_identity_matches

        install_body_identity_matches(pe, jump, stub)

        def fallback(site, length, stock):
            original = read(site, length)
            if original[:1] == b"\xe9":
                return original, f"jmp {site + 5 + unpack_from('<i', original, 1)[0]}"
            return original, stock

        def option(site, length, alternatives, finish, stock, frame=False, refs=None, setup=""):
            original, old = fallback(site, length, stock)
            cases = []
            for index, (test, action) in enumerate(alternatives):
                cases.append(f"{test}\njne body_next_{index}\n{action}\n{finish}\nbody_next_{index}:")
            jump(site, original, stub_with_refs(setup + "\n".join(cases) + "\n" + old, refs or {},
                                                site if frame else None))

        body_names = {f"body_title_{i}": append(name) for i, (_, _, name, _, _) in enumerate(bodies)}
        truck_name = b"MAN TGS Hooklift"
        title_refs = body_names | {"truck_title": append(truck_name)}
        title_cases = "\n".join(f"""
            cmp dl, {kind}
            jne title_next_{i}
            lea rax, [rip + body_title_{i}]
            mov edx, {len(name)}
            ret
        title_next_{i}:
        """ for i, (_, kind, name, _, _) in enumerate(bodies))
        for title in (0x144C3EA80, 0x144C3E930):
            original, previous = fallback(title, 7, f"mov eax, edx; mov edx, 10; jmp {title + 7}")
            jump(title, original, stub_with_refs(f"""
                test cl, cl
                jne trailer_title
                cmp dl, {MAN_DEALER_ID}
                jne original_title
                lea rax, [rip + truck_title]
                mov edx, {len(truck_name)}
                ret
            trailer_title:
                cmp cl, 2
                jne original_title
                {title_cases}
            original_title:
                {previous}
            """, title_refs))

        # The lookup and title ABI takes the category in CL and the card kind in DL.
        for site, payloads, stock_code in (
            (0x144C3EE80, [(i, kind, catalogue + (row_count + index) * ROW_SIZE)
                           for i, (index, kind, _, _, _) in enumerate(bodies)],
             "cmp cl, 0x15; ja 0x144c3eeac; jmp 0x144c3ee85"),
        ):
            original, previous = fallback(site, 5, stock_code)
            refs = {f"body_row_{i}": address for i, _, address in payloads}
            cases = "\n".join(f"""
                cmp dl, {kind}
                jne row_next_{i}
                lea rax, [rip + body_row_{i}]
                ret
            row_next_{i}:
            """ for i, kind, _ in payloads)
            jump(site, original, stub_with_refs(f"cmp cl, 2; jne stock\n{cases}\nstock:\n{previous}", refs))

        # Patch only the trailer routes. Machine and UK trailer selections
        # still pass through their original handlers.
        trailer_routes = (
            (0x144B1BBB0, 12, "bl", "rax", "edx", 0x144B1BCBF, 0x14A0DDCC2),
            (0x144C16FE1, 12, "bl", "rax", "edx", 0x144C170DB, 0x14A0DCC62),
            (0x144C17F31, 12, "cl", "rdi", "esi", 0x144C1801E, 0x14A0DDCC2),
            (0x144C4DF90, 13, "byte ptr [rbp + 0x798]", "r8", "r9d", 0x144C4DF9D, 0x14A0DDCC2),
        )
        for site, size, selector, ptr, length, resume, stock_name in trailer_routes:
            if read(site, 1) != b"\xe9":
                stock_name = site + size + unpack_from("<i", read(site, size), size - 4)[0]
            option(site, size, [
                (f"cmp {selector}, {kind}", f"lea {ptr}, [rip + body_title_{i}]; mov {length}, {len(name)}")
                for i, (_, kind, name, _, _) in enumerate(bodies)
            ], f"jmp {resume}", f"lea {ptr}, [rip + stock_title]; mov {length}, 8; jmp {resume}",
                frame=True, refs=body_names | ({"stock_title": stock_name} if read(site, 1) != b"\xe9" else {}))

        # The immediate cards and both late texture paths must agree on the row.
        for site, length, selector, reg, resume, setup in (
            (0x144C16D47, 5, "bl", "eax", 0x144C16D6C, ""),
            (0x144C5016B, 5, "byte ptr [rbp + 0x798]", "edx", 0x144C50190, ""),
            (0x143B55510, 6, "byte ptr [r9 + 1]", "r9d", 0x143B55563, ""),
            (0x143B5552B, 6, "byte ptr [r9 + 0x227]", "r9d", 0x143B555B1,
             "mov r9, qword ptr [rbp + 0x38]\n"),
        ):
            option(site, length, [(f"cmp {selector}, {kind}", f"mov {reg}, {row_count + index}")
                                  for index, kind, _, _, _ in bodies], f"jmp {resume}",
                   f"mov {reg}, 22; jmp {resume}", frame=True, setup=setup)

        for submit, expected, category, selection, order, stock_value in (
            (0x144C3750F, "888ff0110000", "byte ptr [rbp + 0x19d6]",
             "byte ptr [rbp + 0x19d7]", "rdi", "cl"),
            (0x144C37FA0, "8881f0110000", "r12b", "bl", "rcx", "al"),
        ):
            resume = submit + 6
            original, previous = fallback(
                submit, 6, f"mov byte ptr [{order} + 0x11f0], {stock_value}; jmp {resume}")
            if original[0] != 0xe9:
                need(submit, bytes.fromhex(expected))
            trailer_tokens = [(kind, token) for _, kind, _, _, token in bodies]
            if tipper:
                trailer_tokens.append((TIPPER_DEALER_ID, UK_TIPPER_TOKEN))
            selections = "\n".join(f"""
                cmp {selection}, {kind}
                jne selection_next_{i}
                mov byte ptr [{order} + 0x11f0], {token}
                jmp {resume}
            selection_next_{i}:
            """ for i, (kind, token) in enumerate(trailer_tokens))
            jump(submit, original, stub(f"""
                cmp {category}, 2
                jne stock
                {selections}
            stock:
                {previous}
            """, submit))

        pe.parse_data_directories(directories=[1])
        heap_imports = {symbol.name: symbol.address for library in pe.DIRECTORY_ENTRY_IMPORT
                        for symbol in library.imports}

        def register_checkout_frame(address, allocation):
            prologue = bytes((0x48, 0x83, 0xec, allocation))
            if body[address - origin:address - origin + len(prologue)] != prologue:
                raise ValueError("Unexpected MAN checkout preflight prologue")
            end = origin + len(body)
            alloc_small = (((allocation - 8) // 8) << 4) | 2
            unwind = append(bytes((1, 4, 1, 0, 4, alloc_small, 0, 0)), 4)
            functions.append((address - base, end - base, unwind - base))

        install_man_body_orders(append=append, stub=stub, stub_with_refs=stub_with_refs, compare=compare,
                                jump=jump, redirect_call=redirect_call, register_frame=register_checkout_frame,
                                get_process_heap=heap_imports[b"GetProcessHeap"], heap_free=heap_imports[b"HeapFree"],
                                uk_tipper=tipper, drawbar=man_drawbar)

        pose = 0x147503A98
        stock_specs = 0x14B353078
        original, previous = fallback(pose, 7, "jmp custom_specs")
        tests = "\n".join(f"cmp bl, {token}\nje hooklift_body"
                          for _, _, _, _, token in bodies if token != DRAWBAR_TOKEN)
        drawbar_pose = ""
        if man_drawbar:
            tests += f"\ncmp bl, {DRAWBAR_TOKEN}\nje drawbar"
            drawbar_pose = "jmp custom_specs\ndrawbar:\nmov ebx, 1"
        jump(pose, original, stub_with_refs(f"""
            {tests}
            {previous}
        hooklift_body:
            xor ebx, ebx
            {drawbar_pose}
        custom_specs:
            lea rax, [rip + specs]
            jmp 0x147503a9f
        """, {"specs": stock_specs}, pose))

    if tipper and not man_seed:
        patch_pending_trailer_ids(jump, stub_with_refs, uk_tipper=True)
        hire = 0x144C37FA0
        jump(hire, bytes.fromhex("8881f0110000"), stub(f"""
            cmp r12b, 2
            jne stock
            cmp bl, {TIPPER_DEALER_ID}
            jne stock
            mov byte ptr [rcx + 0x11f0], {UK_TIPPER_TOKEN}
            jmp {hire + 6}
        stock:
            mov byte ptr [rcx + 0x11f0], al
            jmp {hire + 6}
        """, hire))

    if man_seed or tipper:
        patch_trailer_fleet(jump, stub, compare, man=bool(man_seed), tipper=tipper, drawbar=man_drawbar)
    if man_seed:
        patch_man_machine_fleet(jump, stub, compare, spawn_id=MAN_SPAWN,
                               dealer_kind=MAN_DEALER_ID, native_kind=MAN_BASE_KIND)
        patch_man_pickup(jump, stub_with_refs, compare, spawn_id=MAN_SPAWN, native_kind=MAN_BASE_KIND)

    # The UI clears a pending delivery when its expected spawn ID appears
    # in the fleet. Both native formatters use the same fleet index and
    # format string, so supply the mod slug to the UI formatter as well.
    pending = 0x144B89A4B
    tags, literals = [], []
    for index, (kind, mod) in enumerate(entries):
        if man_seed and (kind == MAN_DEALER_ID or kind in trailer_offers):
            continue
        slug = mod.mod_id.encode("ascii")
        tags.append(f"""
            cmp r9b, {kind}
            jne pending_next_{index}
            lea rax, [rip + pending_tag_{index}]
            mov edx, {len(slug)}
            jmp store
        pending_next_{index}:
        """)
        literals.append(literal(f"pending_tag_{index}", slug))
    man_format = append(bytes([len(MAN_SPAWN)]) + MAN_SPAWN + b"\0") if man_seed else None
    man_pending = f"""
        cmp r9b, {MAN_DEALER_ID}
        jne normal_pending
        lea rdx, [rip + man_format]
        xor r8d, r8d
        jmp 0x144b89a8d
    normal_pending:
    """ if man_seed else ""
    jump(pending, bytes.fromhex("48894424284889542430"), stub_with_refs(man_pending + "".join(tags) + """
    store:
        mov qword ptr [rsp + 0x28], rax
        mov qword ptr [rsp + 0x30], rdx
        jmp 0x144b89a55
    """ + "\n".join(literals), {"man_format": man_format} if man_seed else {}, pending))

    deliver = 0x147507798
    active_tests = "\n".join(f"cmp bl, {kind}\nje registered" for kind in dealer_ids.values())
    man_delivery = f"""
        cmp bl, {MAN_DEALER_ID}
        jne normal_delivery
        mov r10, qword ptr [rbp + 0x3290]
        mov r8, qword ptr [r10 + 0x2e50]
        mov r10, qword ptr [r10 + 0x2e48]
    fleet:
        test r8, r8
        jz new_man
        cmp byte ptr [r10 + 0x616], {MAN_BASE_KIND}
        jne next_machine
        cmp qword ptr [r10 + 0x10], {len(MAN_SPAWN)}
        jne next_machine
        mov r9, qword ptr [r10 + 8]
        {compare("r9", MAN_SPAWN, "next_machine")}
        mov byte ptr [r11], 0xff
        jmp 0x14750845a
    next_machine:
        add r10, 0x620
        dec r8
        jmp fleet
    new_man:
        mov byte ptr [r11], bl
        mov bl, {MAN_BASE_KIND}
        jmp stock
    normal_delivery:
    """ if man_seed else ""
    jump(deliver, bytes.fromhex("8a98c8110000"), stub_with_refs(f"""
        mov bl, byte ptr [rax + 0x11c8]
        lea r11, [rip + delivery_tag]
        mov byte ptr [r11], 0
        {man_delivery}
        {active_tests}
        jmp stock
    registered:
        mov byte ptr [r11], bl
        mov bl, {STOCK_KIND}
    stock:
        jmp 0x14750779e
    """, {"delivery_tag": flag}, deliver))

    if man_seed:
        duplicate = b"YOU ALREADY OWN A MAN TGS HOOKLIFT"
        failure = append(bytes([len(duplicate)]) + duplicate + b"\0")
        duplicate_notice = 0x14750847d
        jump(duplicate_notice, bytes.fromhex("488d15d225d703"), stub_with_refs("""
            lea r11, [rip + delivery_tag]
            cmp byte ptr [r11], 0xff
            jne fleet_limit
            mov byte ptr [r11], 0
            lea rdx, [rip + failure]
            jmp 0x147508484
        fleet_limit:
            lea rdx, [rip + stock_error]
            jmp 0x147508484
        """, {"delivery_tag": flag, "failure": failure, "stock_error": 0x14b27aa56}, duplicate_notice))

    constructor = 0x147331640
    tags, literals = [], []
    for index, (kind, mod) in enumerate(entries):
        if man_seed and (kind == MAN_DEALER_ID or kind in trailer_offers):
            continue
        slug = mod.mod_id.encode("ascii")
        tags.append(f"""
            cmp edx, {kind}
            jne tag_next_{index}
            lea rcx, [rip + tag_{index}]
            mov eax, {len(slug)}
            jmp store
        tag_next_{index}:
        """)
        literals.append(literal(f"tag_{index}", slug))
    man_constructor = f"""
        cmp edx, {MAN_DEALER_ID}
        jne normal_constructor
        lea rdx, [rip + man_format]
        lea rcx, [rbp + 0x6a0]
        xor r8d, r8d
        jmp 0x14733168c
    normal_constructor:
    """ if man_seed else ""
    constructor_refs = {"delivery_tag": flag} | ({"man_format": man_format} if man_seed else {})
    jump(constructor, bytes.fromhex("48898d0808000048898510080000"), stub_with_refs("""
        lea r11, [rip + delivery_tag]
        movzx edx, byte ptr [r11]
        mov byte ptr [r11], 0
    """ + man_constructor + "".join(tags) + """
    store:
        mov qword ptr [rbp + 0x808], rcx
        mov qword ptr [rbp + 0x810], rax
        jmp 0x14733164e
    """ + "\n".join(literals), constructor_refs, constructor))

    model_keys = [f"models/m{index:04d}.glb".encode("ascii") for index in range(len(mods))]
    prefix = b"runtime-spawn-"
    matches, literals = [], []
    for index, mod in enumerate(mods):
        suffix = b"-" + mod.mod_id.encode("ascii")
        following = f"model_next_{index}"
        matches.append(f"""
            cmp rax, {len(prefix) + 1 + len(suffix)}
            jb {following}
            cmp rax, {len(prefix) + 20 + len(suffix)}
            ja {following}
            lea r11, [r10 + rax - {len(suffix)}]
            {compare("r11", suffix, following)}
            lea r9, [r10 + {len(prefix)}]
        digit_{index}:
            cmp byte ptr [r9], 48
            jb {following}
            cmp byte ptr [r9], 57
            ja {following}
            inc r9
            cmp r9, r11
            jb digit_{index}
            jmp model_{index}
        {following}:
        """)
        literals.append(f"""
        model_{index}:
            lea rax, [rip + key_{index}]
            mov qword ptr [rcx], rax
            mov qword ptr [rcx + 8], {len(model_keys[index])}
            mov dword ptr [rcx + 16], 0x3f800000
            ret
        {literal(f"key_{index}", model_keys[index])}
        """)
    resolver = 0x144A82DB0
    previous = read(resolver, 8)
    if from_stock or (tipper and man_seed is None):
        if previous != bytes.fromhex("4157415641554154"):
            raise ValueError("Expected the stock model resolver")
        stock_resolver = stub(f"push r15; push r14; push r13; push r12; jmp {resolver + len(previous)}")
    elif man_seed is not None:
        if previous[:1] != b"\xe9" or previous[5:] != b"\x90" * 3:
            raise ValueError("Expected the MAN model selector")
        stock_resolver = resolver + 5 + unpack_from("<i", previous, 1)[0]
        if pe.get_section_by_rva(stock_resolver - base).Name.rstrip(b"\0") != b".volvo":
            raise ValueError("The MAN model selector must stay in its original section")
    else:
        if previous[:1] != b"\xe9" or previous[5:] != b"\x90" * 3:
            raise ValueError("Expected the per-machine model selector")
        stock_resolver = resolver + 5 + unpack_from("<i", previous, 1)[0] + 0x400
        need(stock_resolver, bytes.fromhex("4157415641554154"))
    man_model = MAN_MODEL_ALIASES[0][0]
    man_selector = f"""
        cmp byte ptr [r9 + 0x616], {MAN_BASE_KIND}
        jne wheel_loader
        cmp qword ptr [r9 + 0x10], {len(MAN_SPAWN)}
        jne stock
        mov r10, qword ptr [r9 + 8]
        test r10, r10
        jz stock
        {compare("r10", MAN_SPAWN, "stock")}
        lea rax, [rip + man_model]
        mov qword ptr [rcx], rax
        mov qword ptr [rcx + 8], {len(man_model)}
        mov dword ptr [rcx + 16], 0x3f800000
        ret
    wheel_loader:
    """ if man_seed else ""
    jump(resolver, previous, stub(f"""
        cmp r8, qword ptr [rdx + 0x2e50]
        jae stock
        imul r9, r8, 0x620
        add r9, qword ptr [rdx + 0x2e48]
        {man_selector}
        cmp byte ptr [r9 + 0x616], {STOCK_KIND}
        jne stock
        mov rax, qword ptr [r9 + 0x10]
        cmp rax, {len(prefix) + 3}
        jb stock
        mov r10, qword ptr [r9 + 8]
        test r10, r10
        jz stock
        {compare("r10", prefix, "stock")}
        {"".join(matches)}
    stock:
        jmp {stock_resolver}
        {literal("man_model", man_model) if man_seed else ""}
        {"".join(literals)}
    """))

    if man_lights:
        if man_seed is None:
            raise ValueError("The MAN lamp layout requires the MAN carrier.")
        from runtime.man_light_routing import patch_man_lights

        patch_man_lights(append=append, jump=jump, stub=stub, stub_with_refs=stub_with_refs,
                         redirect_call=redirect_call, compare=compare, fixtures=man_lights,
                         models=tuple(model for model, _ in MAN_MODEL_ALIASES),
                         spawn_id=MAN_SPAWN, native_kind=MAN_BASE_KIND)

    if man_seed is None:
        for site in (0x144DAA2B5, 0x144DAA2CC):
            old = read(site, 7)
            if old[:3] != b"\x48\x8d\x15":
                raise ValueError("Unexpected project profile reference")
            old_profile = site + 7 + unpack_from("<i", old, 3)[0]
            expected = STOCK_PROFILE if from_stock else b"groundwork-tipper-v1" if tipper else b"groundwork-vlv-probe"
            need(old_profile, expected)
            rip_ref(site, old[:3], old_profile, profile)
    if from_stock:
        # A staged runtime must use its isolated local profile without Steam Cloud.
        need(base + CLOUD_APP_ENABLED, b"\xff\x25" + pack("<i", CLOUD_APP_IAT - CLOUD_APP_ENABLED - 6))
        write(base + CLOUD_APP_ENABLED, bytes.fromhex("31c0c3909090"))

    def call_target(site):
        instruction = read(site, 5)
        if instruction[:1] != b"\xe8":
            raise ValueError(f"Expected an asset call at {site:#x}")
        return site + 5 + unpack_from("<i", instruction, 1)[0]

    def replace_call(site, target):
        call_target(site)
        write(site, b"\xe8" + pack("<i", target - site - 5))

    old_index, = {call_target(base + site) for site in STEAM_0148_INDEX_CALLS}
    assets = [(key, b"models/wl-19.glb", mod.model)
              for key, mod in zip(model_keys, mods, strict=True)]
    assets.extend((b"ui/store-cards/" + slug + b".png",
                   b"ui/store-cards/wl-19.png", image)
                  for _, _, slug, image in thumbnails)
    if drawbar_assets is not None:
        from runtime.man_drag_model import DRAG_MODEL_KEY

        assets.append((DRAG_MODEL_KEY, b"models/platform-trailer.glb", drawbar_assets.model))
    index_aliases = [(key, stock_key) for key, stock_key, _ in assets]
    if man_seed:
        index_aliases.extend(MAN_MODEL_ALIASES)
    dispatch, stock_keys = [], []
    for index, (key, stock_key) in enumerate(index_aliases):
        if len(key) != len(stock_key):
            raise ValueError("Shared asset alias changed the native key length")
        label = f"stock_key_{index}"
        dispatch.append(f"""
            cmp r8, {len(key)}
            jne index_next_{index}
            {compare("rdx", key, f"index_next_{index}")}
            lea rdx, [rip + {label}]
            jmp {old_index}
        index_next_{index}:
        """)
        stock_keys.append(literal(label, stock_key))
    index_stub = stub("".join(dispatch) + f"""
        jmp {old_index}
        {"\n".join(stock_keys)}
    """)
    for site in STEAM_0148_INDEX_CALLS:
        replace_call(base + site, index_stub)

    decoder = 0x143143BA2
    original_decoder = call_target(decoder)
    man_decode, man_keys = [], []
    if man_seed:
        # The legacy MAN seed replaced DT-88 assets globally. Only the
        # explicit MAN alias may reach that override in the shared runtime.
        stock_decoder = 0x14646FEE0
        need(stock_decoder, bytes.fromhex("5541574156415541545657534881ec68"))
        for index, (key, stock_key) in enumerate(MAN_MODEL_ALIASES):
            man_decode.append(f"""
                cmp r9, {len(key)}
                jne man_skip_{index}
                {compare("r8", key, f"man_check_stock_{index}")}
                lea r8, [rip + man_decode_key_{index}]
                jmp {original_decoder}
            man_check_stock_{index}:
                {compare("r8", stock_key, f"man_skip_{index}")}
                jmp {stock_decoder}
            man_skip_{index}:
            """)
            man_keys.append(literal(f"man_decode_key_{index}", stock_key))
    pe.parse_data_directories(directories=[1])
    imports = {entry.name.decode("ascii"): entry.address for dll in pe.DIRECTORY_ENTRY_IMPORT
               for entry in dll.imports if entry.name}
    loaders = []
    decoder_refs = {name: imports[name] for name in ("GetProcessHeap", "HeapAlloc")}
    for index, (key, _, payload) in enumerate(assets):
        label = f"payload_{index}"
        decoder_refs[label] = append(payload, 16)
        loaders.append(f"""
            cmp r9, {len(key)}
            jne decode_next_{index}
            {compare("r8", key, f"decode_next_{index}")}
            lea r10, [rip + {label}]
            mov r11d, {len(payload)}
            jmp materialise
        decode_next_{index}:
        """)
    begin = stub_with_refs("".join(man_decode + loaders) + f"""
        jmp {original_decoder}
        {"\n".join(man_keys)}
    materialise:
        sub rsp, 0x68
        mov [rsp + 0x28], rcx
        mov [rsp + 0x30], rdx
        mov [rsp + 0x38], r8
        mov [rsp + 0x40], r9
        mov [rsp + 0x48], r10
        mov [rsp + 0x50], r11
        lea rax, [rip + GetProcessHeap]
        call qword ptr [rax]
        mov rcx, rax
        xor edx, edx
        mov r8, [rsp + 0x50]
        lea rax, [rip + HeapAlloc]
        call qword ptr [rax]
        test rax, rax
        jz failed
        mov [rsp + 0x58], rax
        mov rcx, rax
        mov rdx, [rsp + 0x48]
        mov r8, [rsp + 0x50]
        call 0x1493f7900
        mov rax, [rsp + 0x28]
        mov rdx, [rsp + 0x58]
        mov rcx, [rsp + 0x50]
        mov [rax], rcx
        mov [rax + 8], rdx
        mov [rax + 16], rcx
        add rsp, 0x68
        ret
    failed:
        mov rcx, [rsp + 0x28]
        mov rdx, [rsp + 0x30]
        mov r8, [rsp + 0x38]
        mov r9, [rsp + 0x40]
        add rsp, 0x68
        jmp {original_decoder}
    """, decoder_refs)
    stack = body.index(bytes.fromhex("4883ec68"), begin - origin)
    unwind = append(bytes.fromhex("0104010004c20000"), 4)
    functions.append((origin + stack - base, unwind - base, unwind - base))
    replace_call(decoder, begin)

    volvo_offer = next((kind for kind, mod in entries if mod.mod_id == "volvo-l120h"), None)
    if volvo_offer is not None:
        # Both machines use native kind 15 in the simulation. Select the
        # larger bucket by the saved Volvo ID at each capacity consumer.
        capacity = 9.0
        full_bucket = append(pack("<f", capacity), 4)
        prefix = b"runtime-spawn-"
        suffix = b"-volvo-l120h"

        def volvo_identity(record, scratch, stock):
            return f"""
                cmp byte ptr [{record} + 0x616], {STOCK_KIND}
                jne {stock}
                mov {scratch}, qword ptr [{record} + 8]
                test {scratch}, {scratch}
                jz {stock}
                cmp qword ptr [{record} + 0x10], {len(prefix) + len(suffix) + 1}
                jb {stock}
                cmp qword ptr [{record} + 0x10], {len(prefix) + len(suffix) + 20}
                ja {stock}
                {compare(scratch, prefix, stock)}
                add {scratch}, qword ptr [{record} + 0x10]
                sub {scratch}, {len(suffix)}
                {compare(scratch, suffix, stock)}
            capacity_digit:
                dec {scratch}
                cmp byte ptr [{scratch}], 45
                je capacity_digits_done
                cmp byte ptr [{scratch}], 48
                jb {stock}
                cmp byte ptr [{scratch}], 57
                ja {stock}
                jmp capacity_digit
            capacity_digits_done:
                sub {scratch}, {len(prefix) - 1}
                cmp {scratch}, qword ptr [{record} + 8]
                jne {stock}
            """

        capacity_tables = {}

        def larger_table(stock_table):
            if stock_table not in capacity_tables:
                table = bytearray(read(stock_table, 31 * 4))
                if unpack_from("<f", table, STOCK_KIND * 4)[0] != unpack_from("<f", pack("<f", 2.7))[0]:
                    raise ValueError(f"Unexpected WL-19 bucket capacity table at {stock_table:#x}")
                pack_into("<f", table, STOCK_KIND * 4, capacity)
                capacity_tables[stock_table] = append(table, 4)
            return capacity_tables[stock_table]

        def capacity_table(site, original_hex, destination, record, setup="", tail_code=""):
            original = bytes.fromhex(original_hex)
            stock_table = site + len(original) + unpack_from("<i", original, len(original) - 4)[0]
            code = stub_with_refs(f"""
                {setup}
                {volvo_identity(record, destination, "stock")}
                lea {destination}, [rip + volvo_table]
                jmp done
            stock:
                lea {destination}, [rip + stock_table]
            done:
                {tail_code}
                jmp {site + len(original)}
            """, {"volvo_table": larger_table(stock_table), "stock_table": stock_table}, site)
            jump(site, original, code)

        for site, original, destination, record in (
            (0x14484E006, "488d0df34d9605", "rcx", "rdx"),  # visible material level
            (0x1447B11FF, "488d0df618a005", "rcx", "rax"),  # bucket payload shading
            (0x144B7433B, "488d0d1e166405", "rcx", "r12"),  # HUD fill ratio
            (0x14741CE5D, "488d0dbc54f303", "rcx", "rsi"),  # material transfer allocation
            (0x14741F5D4, "488d0dfdfdf203", "rcx", "rsi"),  # limit incoming material
            (0x1474822A8, "488d0d31d8ec03", "rcx", "rdi"),  # full-bucket behaviour
            (0x1473305C8, "488d0d81330204", "rcx", "r14"),  # payload transfer
            (0x147330CE9, "488d05602c0204", "rax", "r15"),  # clamp collected volume
        ):
            capacity_table(site, original, destination, record)
        capacity_table(0x143DA1F3D, "488d0584f24006", "rax", "rdx",
                       "mov rdx, qword ptr [rsp + 0xb0]")
        capacity_table(0x1474E6992, "488d054791e603", "rax", "r11",
                       "mov r11, qword ptr [rbp + 0x2b8]")
        capacity_table(0x147C595B0, "0fb68016060000488d1592a36f03", "rdx", "rax",
                       tail_code="movzx eax, byte ptr [rax + 0x616]")

        def redirect_capacity_call(site, original_target, destination):
            need(site, b"\xe8" + pack("<i", original_target - site - 5))
            write(site, b"\xe8" + pack("<i", destination - site - 5))

        # Display the current machine's capacity and feed the same value to
        # the existing cab telemetry. The dealer has the offer ID directly.
        hud_getter = stub_with_refs(f"""
            mov rax, qword ptr [rbp + 0x1e60]
            {volvo_identity("rax", "rcx", "stock")}
            lea rcx, [rip + cap]
            movss xmm0, dword ptr [rcx]
            mov eax, {STOCK_KIND}
            ret
        stock:
            movzx ecx, byte ptr [rax + 0x616]
            jmp 0x147874f60
        """, {"cap": full_bucket})
        for site in (0x144B76D1D, 0x144B79A4D, 0x144B7C15F):
            redirect_capacity_call(site, 0x147874F60, hud_getter)
        for site, getter in ((0x144C445B8, 0x147874F50), (0x144C4469C, 0x147874F60)):
            dealer_getter = stub_with_refs(f"""
                cmp cl, {volvo_offer}
                jne stock
                movzx eax, cl
                lea rcx, [rip + cap]
                movss xmm0, dword ptr [rcx]
                ret
            stock:
                jmp {getter}
            """, {"cap": full_bucket})
            redirect_capacity_call(site, getter, dealer_getter)

        # The soil sampler's single native caller has the machine record.
        # Pass the override through the existing outbound stack area so it
        # is local to the call, including when separate machines scoop.
        sampler_entry = stub(f"""
            mov dword ptr [rsp + 0x48], 0
            lea r10, [rbp + 0xe88]
            {volvo_identity("r10", "r11", "stock")}
            mov dword ptr [rsp + 0x48], {unpack_from("<I", pack("<f", capacity))[0]}
        stock:
            jmp 0x1474bed70
        """)
        redirect_capacity_call(0x14759064D, 0x1474BED70, sampler_entry)
        sampler_capacity = 0x1474BF9A8
        jump(sampler_capacity, bytes.fromhex("f3440f103488"), stub(f"""
            movss xmm14, dword ptr [rax + rcx*4]
            cmp dword ptr [rbp + 0x380], 0
            je done
            movss xmm14, dword ptr [rbp + 0x380]
        done:
            jmp {sampler_capacity + 6}
        """, sampler_capacity))

    if drawbar_assets is not None:
        from runtime.man_drag_calibration import patch_man_drag_calibration
        from runtime.man_drag_lamps import patch_drag_lamps
        from runtime.man_drag_model import patch_man_drag_model
        from runtime.man_drag_runtime import DRAWBAR_CALIBRATION, install_drag_controls, reserve_drag_control_state
        from runtime.man_wagon_drag import DRAWBAR_ID
        from runtime.pto_gameplay_gate import SITES, gameplay_publish, reserve_gameplay_view

        control_state = base + reserve_drag_control_state(pe, image)
        gameplay_view = base + reserve_gameplay_view(pe, image, size=32)
        for site_rva, expected, active in SITES:
            site = base + site_rva
            address = origin + aligned(len(body), 16)
            code = gameplay_publish(address, gameplay_view, active) + expected
            instructions = ",".join(map(str, code))
            jump(site, expected, stub(f".byte {instructions}\njmp {site + len(expected)}", site))

        def embed_drawbar(contents):
            return append(contents, 16)

        patch_man_drag_model(pe, jump, stub_with_refs, compare, drawbar_id=DRAWBAR_ID)
        patch_man_drag_calibration(pe, jump, stub_with_refs, compare, embed_drawbar,
                                   values=DRAWBAR_CALIBRATION, drawbar_id=DRAWBAR_ID)
        patch_drag_lamps(pe, jump, stub_with_refs, compare, embed_drawbar, drawbar_id=DRAWBAR_ID)
        install_drag_controls(jump, stub_with_refs, compare, embed_drawbar, read,
                              drawbar_id=DRAWBAR_ID, track=drawbar_assets.track,
                              control_state=control_state, gameplay_view=gameplay_view, iat=imports)

    for address, length, parent, extra_stack in aliases:
        if extra_stack:
            prologue, allocation = extra_stack
            if allocation % 8 or not 0 < allocation <= 0x7fff8 or not 0 < prologue < 256:
                raise ValueError("Invalid chained unwind stack allocation")
            info = bytes((0x21, prologue, 2, 0, prologue, 1)) + pack("<H", allocation // 8)
        else:
            info = b"\x21\0\0\0"
        unwind = append(info + pack("<III", *parent), 4)
        functions.append((address - base, address + length - base, unwind - base))
    functions.sort()
    unwind_data = b"".join(pack("<III", *entry) for entry in functions)
    unwind_table = append(unwind_data, 4)

    original_relocations = pe.get_data(relocation_directory.VirtualAddress, relocation_directory.Size)
    pages = {}
    for index in range(count):
        for offset in (0, 16):
            rva = catalogue - base + index * ROW_SIZE + offset
            page = rva & ~0xFFF
            pages.setdefault(page, []).append(0xA000 | (rva - page))
    appended_relocations = bytearray()
    for page, entries in sorted(pages.items()):
        if len(entries) % 2:
            entries.append(0)
        block = pack(f"<{len(entries)}H", *entries)
        appended_relocations += pack("<II", page, 8 + len(block)) + block
    relocation_data = original_relocations + appended_relocations
    reloc_table = append(relocation_data, 4)

    if from_stock:
        code_size = aligned(len(body), optional.FileAlignment)
        for header, name, virtual_size, rva, size, offset, mode in (
            (section_header, b".gwdata", 1, data_rva, optional.FileAlignment, data_offset, 0xC0000040),
            (section_header + 40, b".gwmods", len(body), code_rva, code_size, code_offset, 0x60000020),
        ):
            pack_into("<8sIIIIIIHHI", image, header, name, virtual_size, rva, size, offset, 0, 0, 0, 0, mode)
        pack_into("<H", image, pe.FILE_HEADER.get_field_absolute_offset("NumberOfSections"), len(pe.sections) + 2)
        pack_into("<I", image, optional.get_field_absolute_offset("SizeOfImage"),
                  aligned(code_rva + len(body), optional.SectionAlignment))
        pack_into("<I", image, optional.get_field_absolute_offset("SizeOfCode"), optional.SizeOfCode + code_size)
        pack_into("<I", image, optional.get_field_absolute_offset("SizeOfInitializedData"),
                  optional.SizeOfInitializedData + optional.FileAlignment)
        pack_into("<I", image, optional.get_field_absolute_offset("CheckSum"), 0)
        pack_into("<II", image, optional.DATA_DIRECTORY[4].get_file_offset(), 0, 0)
        image.extend(bytes(code_offset - len(image)))
        image.extend(body.ljust(code_size, b"\0"))
    else:
        used_size = tail.SizeOfRawData + len(body)
        raw_size = aligned(used_size, optional.FileAlignment)
        pack_into("<I", image, tail.get_field_absolute_offset("Misc_VirtualSize"), used_size)
        pack_into("<I", image, tail.get_field_absolute_offset("SizeOfRawData"), raw_size)
        pack_into("<I", image, optional.get_field_absolute_offset("SizeOfImage"),
                  aligned(tail.VirtualAddress + used_size, optional.SectionAlignment))
        pack_into("<I", image, optional.get_field_absolute_offset("SizeOfCode"),
                  optional.SizeOfCode + raw_size - tail.SizeOfRawData)
        image.extend(body.ljust(raw_size - tail.SizeOfRawData, b"\0"))
    pack_into("<II", image, unwind_directory.get_file_offset(), unwind_table - base, len(unwind_data))
    pack_into("<II", image, relocation_directory.get_file_offset(), reloc_table - base, len(relocation_data))
    with target.open("xb") as stream:
        stream.write(image)
