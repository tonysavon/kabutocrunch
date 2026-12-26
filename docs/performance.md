# Decompression performance

## 6502 literal copies, 2026-12-26

The baseline is the 1.01 release. The encoder and bitstream are
unchanged. KickAssembler 5.25 assembled the raw decoders at `$0210`. The
py65 harness checked each output write and the final 329,268 bytes across
the same six games.

| Decoder | Parser | Decoder bytes | Packed bytes | Cycles before → after | Fewer cycles |
|---|---|---:|---:|---:|---:|
| Default | `--speed 2` | 383 → 376 | 138,772 | 8,414,465 → 8,379,443 | 0.42% |
| Default | `--speed 0` | 383 → 376 | 137,106 | 9,456,697 → 9,417,935 | 0.41% |
| Compact | `--speed 2` | 306 → 292 | 138,772 | 9,546,923 → 8,802,505 | 7.80% |
| Compact | `--speed 0` | 306 → 292 | 137,106 | 10,296,142 → 9,851,119 | 4.32% |

The default loop copies up to four literals per branch. Indirect stores
remove the need to patch two destination addresses per run. The compact
build shares the literal and repeat length reader, indexes copies with Y
and updates both pointers once per chunk of up to 256 bytes.

At the default parser setting the default decoder improved on every game.
The compact build improved on five. Keystone took 1,731,759 cycles, up
1,537 (0.09%). Branch page crossings depend on placement. At `$04f0` the
default total fell from 8,410,412 to 8,363,270 cycles and the compact total
fell from 9,547,208 to 8,830,161.

Run `python tools/benchmark_cycles.py` with `--compact` for the smaller
build and optionally `--speed 0` for size-first compression. Use
`--kickass-jar PATH` to specify the assembler.

## KabutoCrunch decoder update, 2026-11-06

The 6502 decoder copies longer literal runs two bytes at a time, consumes
already-buffered command bits directly, and takes shorter paths through offset
and length decoding. The offset selector refills its control byte inline, and
the two-byte match path sets its copy index only when needed. Both builds
were tested on identical packed streams, with each output byte verified under
`py65`.

| Decoder / parser | Decoder bytes before → after | Packed bytes | Cycles before → after | Cycle reduction |
|---|---:|---:|---:|---:|
| Fast, default `--speed 2` | 397 → 383 | 138,772 | 8,809,705 → 8,414,465 | 4.49% |
| Fast, `--speed 0` | 397 → 383 | 137,106 | 9,876,530 → 9,456,697 | 4.25% |
| Compact, default `--speed 2` | 338 → 306 | 138,772 | 9,848,479 → 9,546,923 | 3.06% |

The fast default averaged 25.555 cycles per output byte over 329,268 bytes.
Individual games used 3.60% to 5.79% fewer cycles. These runs placed the
decoder at `$0210`. At `$04f0`, the same default streams used 4.53% fewer
cycles because branch page crossings depend on where the decoder is assembled.
The November compact build omitted `KCRUNCH_FAST_LITERALS`.

The offset and match-setup changes account for 70,108 of the cycles saved
in the fast default. They reduced the 392-byte build from the literal-loop
pass to 383 bytes.


## Previous measurements

# Decompression performance

Measured on 2026-09-03 with `tools/benchmark_cycles.py`. The harness assembles
the raw decoder with KickAssembler, runs it under `py65`, validates every
output write, and reports 6502 cycles over six C64 games (329,268 output
bytes).

## Results

| Decoder / parser | Bytes | Packed bytes | Total cycles | Cycles/output byte | Cycle reduction vs original Dali |
|---|---:|---:|---:|---:|---:|
| Original Dali | 321 | 135,086 | 11,389,604 | 34.590680 | baseline |
| Earlier compact Dali-compatible | 328 | 135,086 | 11,144,230 | 33.845469 | -2.15% |
| KabutoCrunch Dali-compatible, `--speed 0` | 395 | 135,086 | 10,341,358 | 31.407115 | -9.20% |
| KabutoCrunch Dali-compatible, default `--speed 2` | 395 | 136,738 | 9,234,789 | 28.046421 | -18.92% |
| KabutoCrunch, `--speed 0` | 397 | 137,106 | 9,876,530 | 29.995414 | -13.28% |
| KabutoCrunch compact, default parse | 339 | 138,772 | 9,864,287 | 29.958232 | -13.39% |
| KabutoCrunch, default `--speed 2` | 397 | 138,772 | 8,809,705 | 26.755424 | -22.65% |
| KabutoCrunch, `--speed 4` | 397 | 141,906 | 8,025,071 | 24.372460 | -29.54% |

All improvement percentages use the **original 321-byte Dali decoder** as
the baseline: 11,389,604 cycles, or 34.590680 cycles/output byte. The optimized
Dali-compatible decoder is a KabutoCrunch improvement, not the baseline.
Percentages describe reductions in cycle count, rather than throughput gains.

Native KabutoCrunch at its default setting uses **22.65% fewer cycles** than
original Dali, with a 397-byte decoder (76 bytes larger). Packed output is
2.73% larger than the size-first Dali baseline. At `--speed 0`, native
KabutoCrunch uses 13.28% fewer cycles with 1.50% larger packed output.
These gains include decoder changes; they are not attributed to the bitstream
alone.

`--dali` retains Dali bitstream compatibility and uses
`src/asm/dcrunch_dali.asm`. This optimized decoder uses **18.92% fewer cycles**
than original Dali with the default parse, with 1.22% larger packed output.
At `--speed 0`, it uses **9.20% fewer cycles** with the same total packed size
as the original Dali baseline.

## Parser speed profiles

`--speed N` adds a virtual token penalty during parsing. It does not change
the stream grammar or decoder, so all speed profiles within either selected
format are mutually compatible. The setting lets the encoder accept a small
size cost for longer literal/match runs and fewer command and length decodes.

| Speed | Packed bytes | Size vs Dali | Cycles/output byte | Cycle reduction vs original Dali |
|---:|---:|---:|---:|---:|
| 0 | 137,106 | +1.50% | 29.995414 | -13.28% |
| 1 | 137,433 | +1.74% | 28.706573 | -17.01% |
| **2 (default)** | **138,772** | **+2.73%** | **26.755424** | **-22.65%** |
| 3 | 140,585 | +4.07% | 25.397357 | -26.58% |
| 4 | 141,906 | +5.05% | 24.372460 | -29.54% |
| 5 | 143,545 | +6.26% | 23.479479 | -32.12% |
| 6 | 145,464 | +7.68% | 22.471877 | -35.03% |
| 7 | 146,887 | +8.74% | 21.874792 | -36.76% |

## Default build by game

Per-game native results are shown below. Original-Dali per-game counts are
not recorded here, so baseline comparisons use the corpus totals above.

| Game | Packed | Output | Native cycles | Cycles/output byte |
|---|---:|---:|---:|---:|
| kabutocrunch | 11,006 | 46,911 | 1,208,064 | 25.752254 |
| crackpots | 13,717 | 56,295 | 1,421,159 | 25.244853 |
| abbey | 45,196 | 56,832 | 1,681,732 | 29.591287 |
| fixit | 39,249 | 59,392 | 1,623,979 | 27.343396 |
| pigquest | 14,095 | 46,592 | 1,105,586 | 23.729095 |
| keystone | 15,509 | 63,246 | 1,769,185 | 27.973073 |

## KabutoCrunch format

KabutoCrunch combines its proprietary bitstream with decoder optimizations,
explicit RLE support and parser speed profiles. The measured gains reflect
these changes together. Use `--dali` for Dali-compatible output and the
provided Dali-compatible decoder.
