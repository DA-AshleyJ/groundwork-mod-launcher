"""Check the single-loader studio fixture on a prepared 0.1.4.10 executable.

Pass the runtime executable and its .gwsvehicle package as positional arguments.
"""
from struct import pack, unpack
import sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[i]) for i in (1,2)]
import verify_dealer_01410 as vm
from vehicle_package import read_package


def verify(package):
    kind = 28
    cpu, _ = vm.run(0x4C80DF8, [vm.returned], {vm.RDX:kind})
    record = vm.image.get_data(cpu.reg_read(vm.RAX)-vm.BASE, vm.ROW_SIZE)
    assert record[52:54] == bytes((0,kind))
    address,length = unpack("<QQ",record[16:32])
    assert vm.image.get_data(address-vm.BASE,length) == package.listing["description"].encode()
    for site, registers in [(0x78EE9A0,{vm.RCX:kind}),
                            (0x4C80890,{vm.RCX:0,vm.RDX:kind}),
                            (0x4C809E0,{vm.RCX:0,vm.RDX:kind})]:
        cpu, _ = vm.run(site,[vm.returned],registers)
        assert vm.leaf_cstring(cpu,vm.RAX,vm.RDX) == package.listing["title"].encode()
    cpu, _ = vm.run(0x757A4F8,[vm.BASE+0x757A4FE],{vm.RAX:vm.order,vm.RBP:vm.frame},[
        (vm.order+0x11c8,bytes((kind,))),(vm.frame+0x3290,pack("<Q",vm.world)),
        (vm.world+0x2e50,pack("<QQ",vm.fleet,1)),(vm.fleet+0x616,b"\x09"),
        (vm.fleet+8,pack("<QQ",vm.identifier,18)),(vm.identifier,b"runtime-spawn-k440"),
        (vm.delivery_flag,b"\xff")])
    assert cpu.reg_read(vm.RBX)&0xff == 15
    assert cpu.mem_read(vm.delivery_flag,1) == bytes((kind,))
    print("Local loader catalogue, description, three title lookups and delivery selection passed")


if __name__ == "__main__":
    verify(read_package(Path(sys.argv[2])))
