#!/usr/bin/env python3
"""Portable deterministic round trips and full 6510 SFX execution tests."""
import argparse
from functools import partial
import pathlib
import random
import subprocess
import tempfile

from benchmark_cycles import (ROOT, KICKASS, DEFAULT_CASES, MPU, BenchmarkError,
                              build_encoder, run, assemble_decoder, count_cycles,
                              install_undocumented, MAX_INSTRUCTIONS, check_opcode)


class C64Memory:
    """RAM under ROM/I/O, sufficient for the original Dali loader and effect."""
    def __init__(self):
        self.ram = bytearray((i * 73 + 19) & 255 for i in range(65536))
        self.ram[0:2] = bytes([0x2f, 0x37])
        self.io = bytearray(4096)
        self.effect_writes = 0

    def __getitem__(self, address):
        address &= 65535
        port = self.ram[1]
        if 0xd000 <= address < 0xe000 and port & 3:
            return self.io[address - 0xd000] if port & 4 else 0xcc
        if (0xa000 <= address < 0xc000 and port & 3 == 3) or (address >= 0xe000 and port & 2):
            return 0xcc
        return self.ram[address]

    def __setitem__(self, address, value):
        address &= 65535
        if 0xd000 <= address < 0xe000 and self.ram[1] & 3 and self.ram[1] & 4:
            self.io[address - 0xd000] = value & 255
            if address == 0xd020:
                self.effect_writes += 1
        else:
            self.ram[address] = value & 255


def execute_sfx(image, expected, destination, entry, target, small=False,
                effect=False, port=0x37, cli=False, legal_opcodes=False):
    memory = C64Memory()
    load = int.from_bytes(image[:2], 'little')
    assert load + len(image) - 2 <= 65536
    memory.ram[load:load + len(image) - 2] = image[2:]
    original_zp = bytes(memory.ram[:256])
    cpu = MPU(memory=memory, pc=entry)
    if not legal_opcodes:
        install_undocumented(cpu)

    def lax_zpy(mpu):
        mpu.a = mpu.x = mpu.ByteAt((mpu.ByteAt(mpu.pc) + mpu.y) & 255)
        mpu.pc += 1
        mpu.FlagsNZ(mpu.a)

    def dcp_zp(mpu):
        address = mpu.ByteAt(mpu.pc)
        mpu.pc += 1
        value = (mpu.ByteAt(address) - 1) & 255
        mpu.memory[address] = value
        mpu.p &= ~mpu.CARRY
        if mpu.a >= value:
            mpu.p |= mpu.CARRY
        mpu.FlagsNZ((mpu.a - value) & 255)

    if not legal_opcodes:
        for opcode, handler, cycles in ((0xb7, lax_zpy, 4), (0xc7, dcp_zp, 5)):
            cpu.instruct[opcode] = handler
            cpu.cycletime[opcode] = cycles
            cpu.extracycles[opcode] = 0
            cpu.disassemble[opcode] = ('SFX', 'zpg')
    for _ in range(MAX_INSTRUCTIONS):
        if cpu.pc == target:
            break
        check_opcode(cpu, legal_opcodes)
        if memory[cpu.pc] == 0:
            raise BenchmarkError(f'SFX invalid opcode at ${cpu.pc:04x}')
        cpu.step()
    else:
        raise BenchmarkError(f'SFX did not terminate: PC=${cpu.pc:04x}')
    actual = bytes(memory.ram[destination:destination + len(expected)])
    if actual != expected:
        index = next(i for i, (a, b) in enumerate(zip(actual, expected)) if a != b)
        raise BenchmarkError(f'SFX output mismatch at ${destination+index:04x}')
    assert memory.ram[0] == original_zp[0], 'processor DDR corrupted'
    assert memory.ram[1] == (0x34 if small else port), '$01 not restored'
    assert bool(cpu.p & cpu.INTERRUPT) == (small or not cli), 'interrupt flag'
    if not small:
        restored_end = (233 if effect else 226) + (2 if legal_opcodes else 0)
        assert memory.ram[2:restored_end] == original_zp[2:restored_end], 'zero page restoration'
        assert cpu.sp == 255, 'stack restoration'
    if effect and len(expected) > 512 and expected == expected[:1] * len(expected):
        assert memory.effect_writes, 'missing border effect'
    return cpu.processorCycles


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kickass-jar', type=pathlib.Path, default=KICKASS)
    parser.add_argument('--corpus', action='store_true', help='also test available local games')
    parser.add_argument('--legal-opcodes', action='store_true')
    args = parser.parse_args()
    measure = partial(count_cycles, legal_opcodes=args.legal_opcodes)
    execute = partial(execute_sfx, legal_opcodes=args.legal_opcodes)
    rng = random.Random(640)
    cases = [('one', b'Q'), ('two', b'QQ')]
    for size in (7, 8, 127, 128, 255, 256, 257, 511, 512, 513, 4096):
        cases += [(f'rle{size}', b'Z' * size),
                  (f'random{size}', rng.randbytes(size))]
    cases += [('pages', bytes(range(256)) * 40),
              ('mixed', rng.randbytes(600) + b'abcd' * 2000 + rng.randbytes(257)),
              ('long', b'a' * 20000 + b'b' * 17000 + b'abc' * 4000)]
    distant = rng.randbytes(32640)
    cases.append(('long-offset', distant + distant[:1024]))
    with tempfile.TemporaryDirectory(prefix='kc-release-') as directory:
        temp = pathlib.Path(directory)
        encoder = build_encoder(temp, args.legal_opcodes)
        decoders = [assemble_decoder(args.kickass_jar, temp, dali, args.legal_opcodes) for dali in (False, True)]
        compact = assemble_decoder(args.kickass_jar, temp, legal_opcodes=args.legal_opcodes,
                                   fast_literals=False)
        checks = 0
        # Select a PRG slice using source addresses, then relocate its output.
        prg, packed = temp / 'slice.prg', temp / 'result.prg'
        data = bytes(range(32)) * 8
        prg.write_bytes(b'\x00\x20' + b'A' * 256 + data + b'B' * 256)
        select = ['--from', '0x2100', '--to', '0x2200', '--relocate-origin', '0x1000']
        command = [str(encoder), '-o', str(packed)]
        for dali in (False, True):
            for end in (None, 0x9000, 65536):
                flags = ['--dali'] if dali else []
                if end:
                    flags += ['--relocate-end', str(end)]
                run([*command, *select, *flags, str(prg)])
                image = packed.read_bytes()
                assert int.from_bytes(image[:2], 'little') + len(image) - 2 == (end or 0x1100)
                assert image[2:4] == b'\x00\x10'
                measure(decoders[dali], image[4:], data, 0x1000)
                checks += 1

        # BASIC line 0, SYS 2062, with a space after the SYS token.
        stub = '0c0800009e2032303632000000'
        for small in (False, True):
            for effect in (False, True):
                flags = (['--small'] if small else []) + (['--effect'] if effect else [])
                run([*command, *select, '--sfx', '1024', '--stub', stub, *flags, str(prg)])
                image = packed.read_bytes()
                assert image.startswith(b'\x01\x08' + bytes.fromhex(stub))
                execute(image, data, 0x1000, 2062, 1024, small, effect)
                checks += 1

        for flags in (['--stub', '00'], ['--sfx', '1024', '--stub', 'abc'],
                      ['--sfx', '1024', '--stub', 'xz'],
                      ['--sfx', '1024', '--stub', stub, '--relocate-sfx', '8192'],
                      ['--relocate-end', '2'], ['--relocate-end', '65537'],
                      ['--relocate-end', '8192', '--relocate-packed', '4096'],
                      ['--relocate-end', '8192', '--inplace'],
                      ['--relocate-end', '0xd100', '--exit-on-warn'],
                      ['--relocate-end', '0xd100', '--exit_on_warn']):
            packed.write_bytes(b'untouched')
            result = subprocess.run([*command, *flags, str(prg)], capture_output=True)
            assert result.returncode and packed.read_bytes() == b'untouched', flags
            checks += 1
        print('PRG relocation, custom stubs and option checks OK', flush=True)
        # Exercise header-reading entry points and the optional compact literal path.
        for dali in (False, True):
            data = b'abc' * 150 + b'Z' * 513
            raw = temp / 'entry.bin'
            packed = temp / 'entry.lz'
            raw.write_bytes(data)
            run([str(encoder), '--binfile', '--no-inplace',
                 *(['--dali'] if dali else []), '-o', str(packed), str(raw)])
            stream = packed.read_bytes()
            for fast_literals in (False, True):
                for raw_entry in (False, True):
                    payload = assemble_decoder(args.kickass_jar, temp, dali,
                                               args.legal_opcodes, fast_literals, raw_entry)
                    measure(payload, (b'' if raw_entry else b'\x10\x00') + stream,
                            data, 0x1000)
                    checks += 1
        if args.legal_opcodes:
            # Default streams must remain interchangeable with the legal decoders.
            reference_dir = temp / 'default'
            reference_dir.mkdir()
            reference = build_encoder(reference_dir)
            for dali in (False, True):
                for speed in (0, 2, 15):
                    normal = temp / 'normal.lz'
                    legal = temp / 'legal.lz'
                    flags = ['--dali'] if dali else []
                    for executable, output in ((reference, normal), (encoder, legal)):
                        run([str(executable), '--binfile', '--no-inplace', '--speed',
                             str(speed), *flags, '-o', str(output), str(raw)])
                    assert normal.read_bytes() == legal.read_bytes(), 'stream changed'
                    checks += 1
        # Strict checks remain strict even after an NMOS CPU has been patched.
        patched = MPU(memory=bytearray([0xa7]) + bytearray(65535), pc=0)
        install_undocumented(patched)
        assert MPU.disassemble[0xa7][0] == '???', 'shared opcode tables modified'
        try:
            check_opcode(patched, legal_opcodes=True)
        except BenchmarkError:
            checks += 1
        else:
            raise AssertionError('strict checker accepted undocumented LAX')
        # Keep self-modified code between calls: loaders commonly reuse it.
        for dali in (False, True):
            reusable = bytearray(decoders[dali])
            for data in (b'abcdef' * 100, b'Z' * 256):
                raw = temp / 'reuse.bin'
                packed = temp / 'reuse.lz'
                raw.write_bytes(data)
                run([str(encoder), '--binfile', *(['-dali'] if dali else []),
                     '-o', str(packed), str(raw)])
                measure(reusable, packed.read_bytes(), data, 0x1000)
                checks += 1
        for name, data in cases:
            raw = temp / 'input.bin'
            raw.write_bytes(data)
            for dali in (False, True):
                for speed in (0, 2, 7):
                    flags = ['-dali'] if dali else []
                    packed = temp / 'raw.lz'
                    run([str(encoder), '--binfile', '--no-inplace', '--speed', str(speed),
                         *flags, '-o', str(packed), str(raw)])
                    run([str(encoder), '--binfile', *flags, '--verify-packed', str(packed), str(raw)])
                    stream = packed.read_bytes()
                    measure(decoders[dali], stream, data, 0x1000)
                    if not dali:
                        measure(compact, stream, data, 0x10fd)
                        checks += 1
                    checks += 1
            if name in ('mixed', 'long', 'pages'):
                for dali in (False, True):
                    packed = temp / 'short.lz'
                    flags = ['-dali'] if dali else []
                    run([str(encoder), '--binfile', '--short', '--speed', '15',
                         *flags, '-o', str(packed), str(raw)])
                    stream = packed.read_bytes()
                    measure(decoders[dali], stream, data, 0x1000)
                    if not dali:
                        measure(compact, stream, data, 0x10fd)
                        checks += 1
                    checks += 1
            print(f'raw OK: {name}', flush=True)
        # Host-side format limits, not full-memory 6502 execution: the decoder,
        # stack and packed source must still live somewhere on a real C64.
        boundary = random.Random(921).randbytes(65536)
        for dali in (False, True):
            flags = ['--dali'] if dali else []
            raw = temp / 'boundary.bin'
            raw.write_bytes(boundary[:-1])
            run([str(encoder), '--binfile', '--speed', '15', *flags, '--verify', str(raw)])
            checks += 1
            for cbm in (False, True):
                raw.write_bytes((b'\x00\x00' if cbm else b'') + boundary)
                for verify in (False, True):
                    packed = temp / 'boundary.lz'
                    packed.write_bytes(b'keep existing output')
                    result = subprocess.run([str(encoder), *flags, '--speed', '15',
                                             *([] if cbm else ['--binfile']),
                                             *(['--verify'] if verify else ['--no-inplace']),
                                             '-o', str(packed), str(raw)], capture_output=True)
                    assert result.returncode != 0 and b'1..65535' in result.stderr
                    assert packed.read_bytes() == b'keep existing output'
                    checks += 1
        print('payload limits OK', flush=True)
        sfx_cases = [(name, 0x1000, data) for name, data in cases]
        sfx_cases += [('under-rom-io', 0x9fff, bytes(range(256)) * 80),
                      ('near-top', 0xff00, b'T' * 240),
                      ('low-ram', 0x0200, b'L' * 256)]
        if args.corpus:
            for name, path in DEFAULT_CASES:
                if path.is_file():
                    prg = path.read_bytes()
                    sfx_cases.append((name, int.from_bytes(prg[:2], 'little'), prg[2:]))
        for name, destination, data in sfx_cases:
            prg = temp / 'input.prg'
            prg.write_bytes(destination.to_bytes(2, 'little') + data)
            for small in (False, True):
                for effect in (False, True):
                    for relocate in (False, True):
                        packed = temp / 'sfx.prg'
                        flags = (['--small'] if small else []) + (['--effect'] if effect else [])
                        if relocate:
                            flags += ['--relocate-sfx', '8192', '--01', '53', '--cli']
                        run([str(encoder), '--sfx', '1024', *flags, '-o', str(packed), str(prg)])
                        execute(packed.read_bytes(), data, destination,
                                    8192 if relocate else 2061, 1024, small, effect,
                                    53 if relocate else 55, relocate)
                        checks += 1
            print(f'SFX OK: {name}', flush=True)
        for speed in (0, 7, 15):
            data = b'xyz' * 1000 + rng.randbytes(512)
            prg = temp / 'speed.prg'
            prg.write_bytes(b'\x00\x10' + data)
            packed = temp / 'speed-sfx.prg'
            run([str(encoder), '--sfx', '1024', '--speed', str(speed),
                 '-o', str(packed), str(prg)])
            execute(packed.read_bytes(), data, 0x1000, 2061, 1024)
            checks += 1
        for name, destination, data, flags in (
            ('empty', 0x1000, b'', []),
            ('zp', 0x00f0, b'x'*300, []),
            ('stack', 0x0100, b'x'*300, []),
            ('wrap', 0xff00, b'x'*300, []),
            ('unread-eod', 0xff00, b'x'*256, []),
            ('oversize', 0x0801, b'x'*65537, []),
            ('bad-entry', 0x1000, b'x', ['--sfx', '65536']),
            ('bad-port', 0x1000, b'x', ['--01', '256']),
            ('rom-loader', 0x1000, b'x', ['--relocate-sfx', '40960']),
            ('io-loader', 0x1000, b'x', ['--relocate-sfx', '53248']),
            ('wrap-loader', 0x1000, b'x'*300, ['--relocate-sfx', '65535']),
            ('verify-mode', 0x1000, b'x', ['--verify']),
            ('dictionary', 0x1000, b'x', ['--prefix-from', '4096']),
        ):
            prg = temp / 'invalid.prg'
            packed = temp / 'invalid-sfx.prg'
            packed.write_bytes(b'keep existing output')
            prg.write_bytes(destination.to_bytes(2, 'little') + data)
            result = subprocess.run([str(encoder), '--sfx', '1024', *flags,
                                     '-o', str(packed), str(prg)], capture_output=True)
            assert result.returncode != 0, f'accepted invalid SFX: {name}'
            assert packed.read_bytes() == b'keep existing output', f'clobbered output: {name}'
            checks += 1
        print(f'PASS: {checks} round-trip/execution checks', flush=True)


if __name__ == '__main__':
    main()
