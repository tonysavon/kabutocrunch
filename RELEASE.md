# KabutoCrunch 1.02

The default raw 6502 decoder shrank from 383 to 376 bytes and used 0.42%
fewer cycles across six games. The compact decoder shrank from 306 to 292
bytes and used 7.80% fewer cycles. Define `KCRUNCH_COMPACT` before importing
`src/asm/dcrunch.asm` to select it. The stream format and encoder decisions
are unchanged from 1.01.

The command line now selects PRG ranges before applying `--relocate-origin`.
Use `--relocate-end` for a fixed packed end address and `--stub` for custom
BASIC startup bytes. Both `--exit-on-warn` and `--exit_on_warn` are accepted.
See the [usage examples](README.md#prg-relocation).

## Source repository contents

- `src/*.c`, `src/*.h`, `src/libdivsufsort/`: C99 encoder/decoder, required
  dependency sources, and generated SFX arrays.
- `src/asm/dcrunch.asm`, `dcrunch_dali.asm`: matching C64 decoders.
- `src/asm/sfx/`: original Dali SFX assembly, provenance, and size assertion.
- `Makefile`, `README.md`, `LICENSE`, `licenses/`: build, usage and licenses.
- `examples/`: runnable regular and in-place KickAssembler integration examples.
- `plugin/`: Java encoder and KickAssembler modifier, documentation, and tests.
  No Java command-line cruncher is included.
- `tools/`, `requirements-test.txt`: deterministic release tests, VICE smoke
  tests, SFX regeneration, and performance/search measurement tools.
- `docs/`, `benchmarks/search-audit.json`: performance results and audit evidence.

Game binaries, copyrighted test corpus, development history, stale SFX stubs,
IDE files, emulator/assembler binaries, and generated debug files are excluded.
Tests generate their own data. The optional local corpus is not distributed.
The original game-specific checksum harness is development-only and excluded.

## Windows binary package

`kcrunch.exe`, `build/kabutocrunch-kickass.jar`, README, plugin instructions,
LICENSE, all third-party license notices, both assembly decoders, runnable
examples, and Dali SFX source/provenance. The executable and plugin are built
from the same source snapshot. SHA-256 accompanies the archive. The plugin JAR
inside the ZIP is cross-platform and can also be used on Linux/macOS.
KickAssembler itself is not bundled.
The versioned Windows ZIP excludes all C and Java sources. It includes Python
tests that use the packaged binaries: native/SFX execution, regular/in-place
examples, plugin raw/Mem examples and optional VICE smoke checks. These tests
require Python, py65, Java and KickAssembler, but no C compiler or JDK.

## Validation

Run `make test` and `make test-legal` with `KICKASS=/path/to/KickAss.jar`
to check both opcode configurations. The tests cover raw and header-based
decoding, page boundaries, compact literals, SFX relocation, in-place
examples and plugin compatibility. See [performance results](docs/performance.md)
for the six-game measurements.

Payloads are limited to 1..65,535 bytes. A 65,536-byte payload could previously
produce an unrepresentable literal run at high speed settings. Both the C
encoder and plugin now reject that size before emitting output; this does not
increase decoder size. Host-side maximum-size tests are separate from 6502
execution tests, which reserve memory for the decoder, stack and packed source.

SFX automatically selects Dali. Use `$01=$37` with `--cli` for the standard
KERNAL IRQ handler; custom mappings require an appropriate visible handler.

## Packaging

After building and testing, `python tools/package_release.py --version 1.02`
creates `dist/kabutocrunch-1.02-windows-x64.zip` and `dist/SHA256SUMS.txt`.
The manifest includes only the executable, plugin, docs/licenses, assembly,
examples and binary-compatible Python tests. The executable and JAR must already
have been built. Source remains available in the repository; it is not included
in this ZIP.
