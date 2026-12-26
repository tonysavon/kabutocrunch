# KabutoCrunch

KabutoCrunch is a Commodore 64 cruncher built around small, fast 6502
decrunchers. It draws on ZX0's LZ coding ideas and TSCrunch's explicit RLE
support, with a dedicated fast path for repeated bytes. Its proprietary
bitstream and decoder modifications make decrunching faster than Dali.

*Across six C64 games, KabutoCrunch with `--speed 0` packed within **1.8%**
of Exomizer 3.1.2’s size and decoded **2.14× as fast**. At the default
setting, it decoded **2.37× as fast** overall and up to **3× as fast** on Abbey.*

[Download KabutoCrunch 1.02](https://github.com/tonysavon/kabutocrunch/releases/tag/v1.02)

![C64 crunchers compared by decoding speed and space saved across six games](benchmarks/scatterplot.png)

The chart compares Chopper Command, Keystone Kapers, Crackpots, Frostbite,
Abbey and Mappy. Exomizer’s default decoder took 22,878,822 cycles for
125,712 packed bytes. KabutoCrunch used 127,950 bytes at `--speed 0` and
129,739 bytes at the default `--speed 2`. The decoder optimisation results
in [performance.md](docs/performance.md) use a different game selection.

Dali compatibility is supported through the `--dali` switch, and a faster
Dali-compatible decoder is provided.

To make the transition easy, KabutoCrunch preserves Dali's command-line
conventions while adding its own commands and options. This makes it easier
to adopt KabutoCrunch in existing projects and build scripts. Use `--dali`
when your project requires Dali-compatible packed data.

The C99 compressor builds on Salvador's match finder and parser; upstream
credits and license notices are retained.

## Build

The Windows release ZIP already includes `kcrunch.exe`, the plugin JAR, assembly
decoders, documentation, examples and tests. Extract it to a folder and use the
executable directly; no compiler is needed. The commands below are for building
from the GitHub source checkout, which is not included in the binary ZIP.

```sh
make
```

Requires GCC (or a compatible C99 compiler) and GNU Make. The build creates
`kcrunch` on Unix or `kcrunch.exe` on Windows (MSYS2/MinGW).
The normal build uses `-Wall -Wextra -Werror`. No assembler is needed to build
the cruncher: the SFX byte arrays are checked in.

## Optional documented-opcode build

Normal `make` and the binary release continue to use the smaller, faster NMOS
6510 decoders, including undocumented instructions. To build an additional
executable whose SFX loader uses only documented 6502 instructions:

```sh
make legal
./kcrunch-legal --sfx 4096 -o game-sfx.prg game.prg
```

Windows builds produce `kcrunch-legal.exe`. This target does not replace
`kcrunch`/`kcrunch.exe`, and release packaging still includes only the normal
executable. Both sets of SFX arrays are checked in; ACME is not needed to build
or use either cruncher. The alternate executable supports the same SFX options,
including `--small`, `--effect`, and `--relocate-sfx`.

For standalone decoding, define the symbol **before** importing either decoder:

```asm
#define KCRUNCH_LEGAL_OPCODES
#define KABUTORAW
#import "src/asm/dcrunch.asm"
```

The same symbol works with `dcrunch_dali.asm` and `ZX0RAW`, with either the raw
or header-reading entry point, and with `INPLACE`. The compressor's non-SFX
output is identical between builds; choosing the standalone decoder is an
assembly-time decision, independent of which executable compressed the data.
The KickAssembler plugin needs no change: define the symbol in the application
that imports its decoder.

With default fast literals, raw Kabuto/Dali decoders grow from 376/395 bytes to
377/396 bytes. Legal SFX zero-page footprints are 238 bytes (fast), 245 (fast
with effect), 187 (small), and 194 (small with effect), all below 255 bytes.
The replacements add a few cycles at offset setup and SFX setup/length handling;
the compressed formats and compression ratios are unchanged.

This option is intended for SuperCPU and other processors without NMOS illegal
opcodes. It supplies documented 6502 instructions, not a native 16-bit or
machine-independent loader. For a 65816, use emulation mode with direct page
and program/data banks zero, decimal mode clear, and the usual C64 memory
mapping. Decoder code must be writable and buffers must obey the existing
64 KiB layout restrictions. Real SuperCPU hardware has not yet been verified.

```sh
make test-legal KICKASS=/path/to/KickAss.jar
python tools/build_sfx.py --legal-opcodes --acme path/to/acme --check
```

`make sfx-legal ACME=path/to/acme` regenerates only `src/sfx_legal.h`.
Legal execution tests reject undocumented instructions without installing their
emulation handlers; default tests continue to exercise the NMOS decoder.

## Encode and Verify

```sh
# C64 PRG input, preserving its load address in the packed file
./kcrunch game.prg

# Raw binary input, suitable for the raw ASM decruncher
./kcrunch --binfile --no-inplace -o game.lz game.bin

# Compress and byte-verify with the matching C decoder
./kcrunch --verify game.prg

# Emit and verify a standard Dali stream
./kcrunch -dali --verify game.prg
```

Payloads must contain 1..65,535 bytes (excluding a PRG load address and any
prefix dictionary). `--from`/`--to` can select a smaller range from a 64 KiB
input. Literal runs have the same 65,535-byte format limit. `--short` limits
match runs to 256 bytes; it does not limit literal runs because the command
grammar does not permit consecutive literal runs.

`--speed N` biases the parser toward fewer commands without changing the
bitstream grammar or decoder. The default is `--speed 2`; use `--speed 0` for
the smallest output, or a higher value when decrunch time matters more than
packed size.

`--dali` (also `-dali`) selects Dali-compatible streams for
compression, decompression, and verification. It does not alter the parser:
`-dali --speed 0` gives the size-first Dali parse, while plain `-dali` uses the
faster default parse.

## PRG relocation

Select bytes by their original PRG addresses, then set the destination with
`--relocate-origin`. The following example selects 256 bytes starting at
`$2100`, decompresses to `$1000`, and places the last packed byte at `$8fff`.

```sh
./kcrunch --from 0x2100 --to 0x2200 --relocate-origin 0x1000 --relocate-end 0x9000 -o slice.prg game.prg
```

Both `--to` and `--relocate-end` are exclusive. Use 65536 to end at the
top of RAM. The packed load address accounts for the two-byte destination
word. Choose either `--relocate-end` or `--relocate-packed` for a fixed
end or start. The end option requires non-inplace PRG output and cannot
be combined with SFX. For raw input, supply `--relocate-origin` to emit a PRG.

Use `--exit-on-warn` (also `--exit_on_warn`) to fail before writing if the
packed PRG overlaps C64 I/O at `$d000` through `$dfff`.

## 6502 Decruncher

[`src/asm/dcrunch.asm`](src/asm/dcrunch.asm) provides the native KabutoCrunch
decruncher. Its default raw build is 376 bytes and averages 25.449 cycles
per output byte. For the 292-byte version, define `KCRUNCH_COMPACT` before
importing the decoder. It averages 26.734 cycles per output byte. Both
builds read the same packed data.

[`src/asm/dcrunch_dali.asm`](src/asm/dcrunch_dali.asm) provides KabutoCrunch's
optimized Dali-compatible decoder. It is 395 bytes and measures 28.046
cycles/output byte with the default parse: **18.92% fewer cycles than original
Dali**, while retaining Dali bitstream compatibility. With `--speed 0`, it
measures 31.407 cycles/output byte, a **9.20% cycle reduction**.

These measurements cover the same six-game corpus. Default native output is
2.73% larger than the size-first Dali baseline; default Dali-compatible output
is 1.22% larger. See [performance details](docs/performance.md).

## Calling the decoder from your code

Complete KickAssembler examples are in [examples](examples/README.md), covering
regular decompression into a separate buffer and in-place decompression.

```asm
// Regular: compress with --binfile --no-inplace.
#define KABUTORAW
* = $0801
BasicUpstart2(start)
start:
    sei
    cld
    lda #$34
    sta $01                 // RAM visible; interrupts remain disabled
    :KABUTO_RAWDECRUNCH(packed, $4000)
done:
    jmp done                // decoded data is now at $4000
#import "src/asm/dcrunch.asm"
* = $8000
packed:
    .import binary "data.lz"
```

For **in-place** decompression, also define `INPLACE`, compress a PRG with
`--inplace`, and keep the packed stream at its calculated address. The PRG's
first two bytes specify its load address; the next two specify the original
destination. The example below skips both headers and calls the raw entry:

```asm
#define KABUTORAW
#define INPLACE
.var packedFile = LoadBinary("data-inplace.prg")
.const packedAddress = (packedFile.get(0) & $ff) + 256 * (packedFile.get(1) & $ff) + 2
.const destination = (packedFile.get(2) & $ff) + 256 * (packedFile.get(3) & $ff)
* = $0801
BasicUpstart2(start)
start:
    sei
    cld
    lda #$34
    sta $01
    :KABUTO_RAWDECRUNCH(packedAddress, destination)
done:
    jmp done
#import "src/asm/dcrunch.asm"
* = packedAddress
    .import binary "data-inplace.prg", 4
```

These examples leave interrupts disabled and `$01=$34`. Restore the memory
mapping and interrupt state required by your program after the call. The
raw entry clobbers A/X/Y, flags, and zero page `$f8..$ff`; decoder code must
be writable RAM. Keep the decoder, stack, and caller outside the output area.
For regular decompression, keep packed input outside the output area too.
In-place streams require `INPLACE`; regular streams use the default build.

### Dali-compatible calls

The Dali decoder retains its `ZX0` names. Native KabutoCrunch uses `KABUTO`
names; choose the interface that matches the compressed stream.

| Interface | Native KabutoCrunch | Dali-compatible |
|---|---|---|
| Raw define | `KABUTORAW` | `ZX0RAW` |
| Raw macro | `KABUTO_RAWDECRUNCH(src, dst)` | `ZX0_RAWDECRUNCH(src, dst)` |
| Raw entry | `kabuto.rawdecrunch` | `zx0.rawdecrunch` |
| Header-based macro | `KABUTO_DECRUNCH(addr)` | `ZX0_DECRUNCH(addr)` |
| Header-based entry | `kabuto.decrunch` | `zx0.decrunch` |

Compress with `--dali` and use the Dali decoder like this:

```asm
#define ZX0RAW
// Add #define INPLACE for a --dali --inplace stream.
// Inside your routine, after setting banking/interrupts as shown above:
    :ZX0_RAWDECRUNCH(packed, $4000)
// Place the decoder in writable RAM, outside the output region:
#import "src/asm/dcrunch_dali.asm"
```

Complete Dali examples: [regular](examples/regular_dali.asm) and
[in-place](examples/inplace_dali.asm). The same `INPLACE` define applies to
both decoder families. For direct raw calls, Y/X contain the source low/high
bytes and `lz_dst` contains the destination address.

## KickAssembler plugin

The release includes a self-contained Java plugin using the same encoder.
It needs Java 11 or newer; no native executable is called during assembly.

```asm
.plugin "kabutocrunch.KABUTO"
* = $8000
packed:
.modify KABUTO() {                // raw=true, dali=false, speed=2
    .pc = $1000 "code"
    lda #$06
    sta $d020
    rts
    .pc = $4000 "data"
    .fill 512, i & $ff
}
```

Arguments are positional: `KABUTO(raw, dali, speed)`. For example,
`KABUTO(false, true, 2)` emits a Dali Mem stream. Both raw and Mem accept
multiple memory regions, sorted by address and merged with zero-filled gaps.
Decompression also writes zeros into those gaps. Mem includes the destination
address; raw requires the destination in the decoder call. Neither mode
automatically arranges in-place decompression.

See [plugin setup and options](plugin/README.md) and the runnable
[native raw](examples/plugin/raw.asm), [native Mem](examples/plugin/mem.asm),
[Dali raw](examples/plugin/raw_dali.asm), and [Dali Mem](examples/plugin/mem_dali.asm)
examples. All four are assembled and executed by the plugin tests.

## Cycle Harness

The Python harness assembles the same raw fast decruncher, compresses the
usual local PRG corpus, simulates 6502 execution with `py65`, and validates
the bytes written during every run:

```sh
python -m pip install py65
make cycles KICKASS=/path/to/KickAss.jar
```

The report includes assembled decoder size as well as cycles and cycles/byte.
It automatically includes sibling C64 projects when they are present. Pass
explicit PRGs to benchmark another set:

```sh
python tools/benchmark_cycles.py path/to/game.prg

# Benchmark the compact KabutoCrunch decoder
python tools/benchmark_cycles.py --compact path/to/game.prg

# Benchmark standard Dali with its matching decoder
python tools/benchmark_cycles.py --dali --speed 0
```

See [`docs/performance.md`](docs/performance.md) for the measured baseline,
current results, and the decoder changes.

## Self-extracting PRGs

```sh
./kcrunch --sfx 4096 -o game-sfx.prg game.prg
./kcrunch --sfx 4096 --effect --01 55 --cli -o game-sfx.prg game.prg
```

`--sfx` automatically selects plain Dali coding, retaining the requested
`--speed` setting. The original Dali SFX source is copied and attributed in
[`src/asm/sfx`](src/asm/sfx/README.md); it is assembled into the checked-in
`src/sfx.h`. The 328-byte previous compact Dali decoder exceeds the loader's
255-byte zero-page budget, so SFX uses the original specialized Dali decoder.

| SFX variant | Zero-page bytes | PRG overhead, including load address |
|---|---:|---:|
| Default | 236 | 270 |
| `--effect` | 243 | 277 |
| `--small` | 183 | 211 |
| `--small --effect` | 190 | 218 |

The default restores used zero page, sets `$01` to `$37` (or `--01`), and
leaves interrupts disabled unless `--cli` is given. `--small` leaves zero
page overwritten and `$01=$34`; it ignores `--01` and `--cli`.
With `--cli`, the selected memory mapping must expose a valid IRQ handler;
use `$37` for the normal KERNAL handler.
`--relocate-sfx ADDRESS` omits the 12-byte BASIC header; enter at that address.
Output must avoid zero page/stack and must not overwrite unread packed data
at the top of RAM. Invalid layouts are rejected before opening the output file.
Prefix dictionaries and C verify/decode modes cannot be combined with SFX.

### Custom BASIC stub

`--stub` replaces the default BASIC header with hexadecimal byte pairs.
Omit the load address. The loader starts at `$0801` plus the stub length.
The example below encodes BASIC line 0 with `SYS 2062` and a 13-byte stub.

```sh
./kcrunch --sfx 4096 --stub 0c0800009e2032303632000000 -o custom.prg game.prg
```

KabutoCrunch adjusts the loader pointers. You supply the correct BASIC line
link and SYS address. The tool checks hex syntax and layout, without parsing
BASIC. Use `--stub` with `--sfx` only, without `--relocate-sfx`.

## Release tests

To test the extracted Windows ZIP, install Python 3.10+, the requirements below,
Java 11+ and your own KickAssembler JAR, then run from the extracted folder:

```sh
python -m pip install -r requirements-test.txt
python tools/test_release.py --kickass-jar /path/to/KickAss.jar
python tools/test_examples.py --kickass-jar /path/to/KickAss.jar
python tools/test_plugin.py --kickass-jar /path/to/KickAss.jar
```

These commands use the packaged executable and plugin without compiling either.
Plugin tests assemble and execute raw/Mem examples, check multiple calls against
the executable, and reject invalid input. Java source-level tests run only in a
source checkout. VICE is optional for `tools/smoke_vice.py`.

For the source checkout, with GCC, Python 3.10+, py65, a JDK and KickAssembler available (set
`KICKASS_JAR` or pass `--kickass-jar` for direct Python invocations):

```sh
python -m pip install -r requirements-test.txt
make test KICKASS=/path/to/KickAss.jar
python tools/test_release.py --kickass-jar /path/to/KickAss.jar --corpus
python tools/build_sfx.py --acme path/to/acme --check
python tools/smoke_vice.py --vice path/to/x64sc
```

The self-contained suite checks both raw formats in C and emulated 6502 code,
length/page boundaries, long offsets, repeated decoder calls, speed profiles,
short matches, all SFX variants, relocation, RAM under ROM/I/O, CPU state,
and invalid SFX layouts. `--corpus` adds the available sibling game projects.
SFX tests execute the actual generated PRG from its machine-code entry through
the final jump. These are instruction-level tests with memory banking, not a
replacement for a final VICE or real-C64 smoke test with VIC/CIA timing.
The VICE smoke test checks all eight variant/relocation combinations, with
output extending under BASIC ROM, I/O and KERNAL ROM.
`make test` also builds the plugin, compares Java/C streams, and executes the
raw/Mem plugin examples. Run `make test-plugin` to check only the plugin.

## Credits

- TSCrunch by Antonio Savona
- ZX0 by Einar Saukas
- Salvador by Emmanuel Marty
- Dali / Bitfire by Tobias Bindhammer

## Distribution

See [RELEASE.md](RELEASE.md) for the file manifest and validation record.
The Windows package includes the executable and cross-platform plugin JAR.
The JAR inside the ZIP is cross-platform; its source is in the repository's `plugin/` directory.
Original upstream notices are retained in [licenses](licenses); see
[LICENSE](LICENSE) for the license applying to KabutoCrunch additions.
