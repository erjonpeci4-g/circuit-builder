# Circuit Builder: plan, decisions, results

**Goal.** Say what a small analog circuit should do. A small AI model on a laptop draws it, a computer search finds values you can buy and mends the wiring, two independent simulators must agree that it works, and it becomes a finished board layout.

**Niche.** Small low-voltage analog circuits (9 V or less) of up to 10 parts: filters, amplifiers, references, drivers, oscillators, rectifiers.

**What a chatbot does not do:** it writes a circuit that looks right. Here nothing is shown as working before ngspice and Xyce both say so, 100 copies with inexact parts have been tried, and KiCad finds no error on the board.

## Work that existed before (searched 28 December 2026)
Drawing circuits with language models is a busy field. This project is not the first and does not claim to be.
- [AnalogCoder](https://github.com/laiyao1/AnalogCoder) (AAAI 2025): language model writes analog circuits, a simulator gives feedback, a tool library grows.
- [Masala-CHAI](https://arxiv.org/abs/2411.14299): large set of SPICE netlists made from textbook pictures. SPICEPilot: helps models write simulation code.
- [NetlistBench](https://arxiv.org/abs/2608.12197), [HWE-Bench](https://arxiv.org/abs/2603.18102): test sets for circuits and hardware work.
- [PCBSchemaGen](https://arxiv.org/abs/2602.00510), pcbGPT, SchGen, [PCB-QA](https://arxiv.org/abs/2606.23704): schematics and board questions.

**What is different here:** ordinary parts in values shops sell, two simulators with separate code that must agree, copies with real part tolerances, a power-on check that catches amplifiers wired backwards, a no-AI search as the baseline to beat, and a finished board without rule errors, all on one laptop with a small open model.

## Decisions
1. **Simulators.** ngspice from Debian and Xyce (GPLv3, Sandia, no account needed). Everyday Xyce is a third-party container build pinned by digest; the official 7.10.0 release was built from source to cross-check it (see Results).
2. **The model's text never reaches a simulator.** It is read line by line, only R, C, D, Q and U lines survive, and our own code writes the simulator files. Simulations run in a container without network, with limits on memory, processors and processes.
3. **Op-amp.** Our own model with the headline numbers of the TLV9101 datasheet: 1.1 MHz, 4.5 V/us, offset up to 1.5 mV. Output resistance (100 ohm) and gain (1,000,000) are our simplifications. No noise, no temperature.
4. **Grader, five steps:** readable, target, wakes up, agrees, real parts. Two simulators agree when they differ by at most 0.1 dB, 1 degree, 0.5% (steady), 1% (over time, frequency). Resistors 1%, capacitors 5%, op-amp speed 30%, transistor gain 100 to 300; 95 of 100 copies must work.
5. **Requests.** 36 written by us with reference solutions: 18 for practice, 18 sealed (9 of a kind seen in practice, 9 of a new kind). Choices were made on practice only. We wrote both the requests and the search, so the sealed set is unseen by the model and the settings, not by us.
6. **Method.** 4 answers of the model, each with the 2 most similar practice requests as examples -> evolution strategy (CMA-ES) on the values, then a walk over E24/E12 values judged on inexact copies -> repair: every single change of wiring is tried, up to twice -> if still wrong, the model hears what was measured and answers again (3 rounds at most).
7. **Tuning and repair only see ngspice.** Xyce is used for the final grade only, so it stays a second opinion.
8. **The graphics card is held only while the model writes.** Answers are stored, simulation happens afterwards.
9. **Board.** Own placement (simulated annealing) and own two-layer router; KiCad is the judge. Up to 16 parts plus supply capacitors, one connector, no mounting holes.
10. **Low voltage only.** Nothing was built or measured in hardware.

## Settings, fixed on 29 December 2026 before the sealed test
Two open models were compared on the 18 practice requests, one run each.

| Model | Full loop | Picked |
|---|---|---|
| Qwen3.5 4B, 4-bit | 15 of 18 | yes |
| Qwen2.5-Coder 7B, 4-bit | 12 of 18 (decided when 15 were done, 11 of them right, so 14 at the very best) | no |

One run on 18 requests does not prove that the smaller model is better. It was picked because it was not worse, answers about twice as fast and leaves room on a 6 GB card.

- Full loop: 4 answers, temperature 0.7, 2 examples, up to 2 wiring changes, at most 3 rounds.
- Sealed test: 3 runs of every request, once. Nothing is changed afterwards.
- SHA-256 of `tasks/sealed.json`: `b47f30bcc7859e1e13cfb18f1c4927b930118cdd927d163eb2a508c17c53145a`

## Results, sealed test scored once on 29 December 2026
Share of 18 requests x 3 runs whose final circuit passed all five steps of the grader. Files: `results/score-sealed-qwen3.5-4b.json`, `results/versus-sealed.json`.

| Method | All | Runs | 95% range | Known kind | New kind |
|---|---|---|---|---|---|
| Copy the closest practice circuit | 0% | - | 0-0% | 0% | 0% |
| Copy + tuning, no AI | 28% | - | 11-50% | 56% | 0% |
| Copy + tuning + repair, no AI | 39% | - | 17-61% | 67% | 11% |
| Model alone, no examples | 0% | 0-0% | 0-0% | 0% | 0% |
| Model alone | 4% | 0-6% | 0-11% | 7% | 0% |
| Best of 4 answers, no tuning | 6% | 6-6% | 0-17% | 11% | 0% |
| 4 answers + tuning, no examples | 4% | 0-11% | 0-9% | 7% | 0% |
| One answer + tuning | 20% | 17-22% | 6-37% | 41% | 0% |
| 4 answers + tuning | 24% | 17-28% | 7-43% | 48% | 0% |
| 4 answers + tuning + repair | 43% | 39-50% | 24-63% | 52% | 33% |
| **Full loop (with feedback)** | **52%** | 44-56% | 31-74% | 56% | 48% |
| Same number of answers, no feedback | 63% | 56-67% | 43-83% | 74% | 52% |

- Full loop against model alone: +48 points (95% range 28 to 69).
- Full loop against the search without AI: +13 (-7 to 33); on new kinds +37 (11 to 63), on known kinds -11 (-33 to 0). The no-AI search also does less computing: it starts from one circuit, the loop from up to 12.
- Feedback cost 11 points (-22 to 0). Practice had suggested the opposite. The setting was fixed beforehand and stays; dropping it needs a new test on new requests.
- Never met: s03, s05, s06, s07, s11, s14, s16. Of the 26 missed tries, 18 fail on the target, 6 only with inexact parts, 1 at power-on, 1 cannot be read.
- The two simulators agreed in all 486 graded results.
- Repeat: everything after the stored AI answers of run 0 done again from nothing gave 162 of 162 identical circuits and verdicts (`results/repeat-sealed.json`, 15 minutes).
- Requests the app offers ready-made: 26 of 29 solved in one run. The misses are sharp low-pass filters at 100 Hz, 3 kHz and 10 kHz; the app does not offer them ready.
- Boards: 34 of 34 passing designs laid out, 0 KiCad errors, 0 warnings, 0 unconnected.

## Steps
- [x] Search for existing work, licences, both simulators, textbook check
- [x] 36 requests with reference solutions, grader and its test
- [x] Tuner, repair step, board layout (all 36 reference circuits laid out without rule errors), app page
- [x] Compare the two models on practice, fix settings, sealed test once
- [x] Ready designs, app library, cross-check with Xyce 7.10
- [x] Documents, handoff, zip test

## Live design, tried from the zip in an empty folder (29 December 2026)
`make a signal 7 times bigger` took 47 s, `cut everything above 700 Hz` 105 s; both passed and got a board. The first try showed a missing board picture for live designs; fixed, and `tests/test_live.py` now covers that path.
