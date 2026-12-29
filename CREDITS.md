# What Circuit Builder uses from others

| What | Where | Licence |
|---|---|---|
| ngspice (first simulator) | https://ngspice.sourceforge.io, from Debian trixie | mostly BSD-3-Clause |
| Xyce (second simulator), Sandia National Laboratories | https://xyce.sandia.gov, build by HDL Containers (`hdlc/xyce`, pinned by digest) | GPL-3.0 |
| KiCad 10.0.9 (board rule check, export, picture) and its footprints | https://www.kicad.org, official container `kicad/kicad:10.0.9` | GPL-3.0; libraries CC-BY-SA 4.0 with the KiCad exception |
| Part shapes in `docker/models3d` | KiCad packages3D, tag 10.0.9 | CC-BY-SA 4.0 with the KiCad exception |
| Qwen3.5 4B, 4-bit (draws the circuits) | https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF in the tests, https://ollama.com/library/qwen3.5 in the full set-up | Apache-2.0 |
| elkjs 0.12.2 (places the symbols in the circuit diagram), `app/elk.bundled.js` | https://github.com/kieler/elkjs | EPL-2.0 or GPL-3.0-or-later |
| Instrument Sans, `app/InstrumentSans.ttf` | https://github.com/Instrument/instrument-sans | OFL 1.1, text in `app/OFL.txt` |

The simulators and KiCad are not in the zip. They are fetched from the addresses above when the full set-up is chosen.
The op-amp is a simple model written for this project with the headline numbers of the Texas Instruments TLV9101 datasheet (SBOS943); no maker's model file is used.
