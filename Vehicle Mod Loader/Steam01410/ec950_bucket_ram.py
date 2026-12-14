"""Keep the EC950 bucket cylinder on the same four-bar as its rendered links."""
from ec950_rig_01410 import hook, load_pair, machine_routes


def install(base, thunk, patch, rel, rigs):
    # The pose update independently reloads EX-76 pins by machine type.
    # The constructor already uses the authored triple for the two links.
    # Override only the seven live scalar components just before the stores.
    site = 0x47b5bbf
    stock = bytes.fromhex("f30f1154246c")
    def pins(key, rig):
        links = rig["bucket_linkage"]
        pivot, dogbone, joint = (links[key] for key in
                                 ("rocker_pivot", "dogbone_bucket_pivot", "rocker_rod_pivot"))
        values = (joint[2], joint[1], pivot[0], dogbone[2], dogbone[1], pivot[2], pivot[1])
        return "\n".join(load_pair(f"xmm{i}", value, 0) for i, value in enumerate(values))
    return hook(thunk, patch, rel, site, stock, f"""
        cmp byte ptr [rdi+0x616],25
        jne stock
        {machine_routes("rdi", rigs, pins)}
    stock:
        movss dword ptr [rsp+0x6c],xmm2
        jmp {base + site + len(stock):#x}
    """)
