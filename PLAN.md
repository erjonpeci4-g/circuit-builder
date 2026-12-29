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
2. **The model's text never reaches a simulator.** It is read line by line, only R, C, D, Q and U lines survive, and the project's own code writes the simulator files. Simulations run in a container without network, with limits on memory, processors and processes.
3. **Op-amp.** A model written for this project, with the headline numbers of the TLV9101 datasheet: 1.1 MHz, 4.5 V/us, offset up to 1.5 mV. Output resistance (100 ohm) and gain (1,000,000) are simplifications. No noise, no temperature.
4. **Grader, five steps:** readable, target, wakes up, agrees, real parts. Two simulators agree when they differ by at most 0.1 dB, 1 degree, 0.5% (steady), 1% (over time, frequency). Resistors 1%, capacitors 5%, op-amp speed 30%, transistor gain 100 to 300; 95 of 100 copies must work.
5. **Requests.** 36 written for this project with reference solutions: 18 for practice, 18 sealed (9 of a kind seen in practice, 9 of a new kind). Choices were made on practice only. The same author wrote the requests and the search, so the sealed set is unseen by the model and the settings, not by the author.
6. **Method.** 4 answers of the model, each with the 2 most similar practice requests as examples -> evolution strategy (CMA-ES) on the values, then a walk over E24/E12 values judged on inexact copies -> repair: every single change of wiring is tried, up to twice -> if still wrong, the model hears what was measured and answers again (3 rounds at most).
7. **Tuning and repair only see ngspice.** Xyce is used for the final grade only, so it stays a second opinion.
8. **The graphics card is held only while the model writes.** Answers are stored, simulation happens afterwards.
9. **Board.** Own placement (simulated annealing) and own two-layer router; KiCad is the judge. Up to 16 parts plus supply capacitors, one connector, no mounting holes.
10. **Low voltage only.** Nothing was built or measured in hardware.

## Settings, fixed on 29 December 2026 before the sealed test
(Counts from the first scoring, on which the choice was made. Corrected: 13 of 18 and 10 of 18.)

Two open models were compared on the 18 practice requests, one run each.

| Model | Full loop | Picked |
|---|---|---|
| Qwen3.5 4B, 4-bit | 15 of 18 | yes |
| Qwen2.5-Coder 7B, 4-bit | 12 of 18 (decided when 15 were done, 11 of them right, so 14 at the very best) | no |

One run on 18 requests does not prove that the smaller model is better. It was picked because it was not worse, answers about twice as fast and leaves room on a 6 GB card.

- Full loop: 4 answers, temperature 0.7, 2 examples, up to 2 wiring changes, at most 3 rounds.
- Sealed test: 3 runs of every request, once. Nothing is changed afterwards.
- SHA-256 of `tasks/sealed.json` at that time: `b47f30bcc7859e1e13cfb18f1c4927b930118cdd927d163eb2a508c17c53145a` (with Windows line ends; as stored in Git, tag `first-scoring`: `aa2d8ab5089f85ef451020fbce996521de3c948f619d53e93d0a4b07f89770b8`). After the correction below: `9dbe7af71218a9404cbe3584b18bdb20bef9e8bccb0348ade6bac1d593805454`

## Correction after the sealed test, 29 December 2026
**The first scoring said 52% for the full loop. The corrected score is 41%.** A review of the saved designs found that the grader accepted circuits that do not do what was asked.

Found by the review:
- Requests without a supply (s02, s09) accepted an op-amp. Its power pins hung on a point connected to nothing.
- s13 did not check that the output falls while the input *rises*, nor that it works at another speed. Two designs switched the wrong way round, and one faked the memory with a capacitor.

Found when every sentence of all 36 requests and of the ready-made ones was then compared with its checks:
- s06: "the pin can only give 0.5 mA" was checked in one direction. Two designs pushed 24 and 51 mA into the pin.
- Filters were checked at three frequencies only. Some let unwanted signals back in further out (s05, s17, p06, two filters of the app).
- p16 "make high notes 10 times stronger" gave 28 times a little further up; p09 "copy exactly" came out upside down.
- Also added, without any design failing on it: both signals of the mixers, more frequencies for what two wires share, inputs further from the switching point, a third load, "never" as never, both halves of a limiter, the moments of the rectifier.

What was done:
- `cb/promises.py` adds the missing checks. Rules: measure what the words promise literally; a filter's outer limits must hold everywhere up to ten times further out, and with an op-amp unwanted signals must stay out up to 100 kHz; the 36 reference solutions must pass unchanged. They do. Two rules came after the first new grading, from looking at designs that still passed: the pin limit of s06, and "everywhere" instead of one point further out, because a 1 kHz filter of the app was right at that point and had a peak behind it. Everything was then graded once more. The second rule changed no sealed score.
- An op-amp is refused where there is no supply (`cb/parts.py`), and the switching direction counts (`cb/measure.py`).
- `cb/regrade.py` graded all saved designs again (603 different ones; 608 with the second try of the sharp filters). Nothing was generated, tuned or designed again. Files: `results/regraded/`; `changed.json` lists every design that lost its pass. None gained one.
- Those 20 designs (and later the 3 kHz one below) are now in `cb/grader_test.py` with the reason.
- Two extra looks at the designs that still pass found nothing: no point without a path for direct current, and a real 0.5 V wave comes out like the small-signal value in all 47 circuits with a chip or transistor that were tried, reference solutions included (`cb/real_wave.py`).

What this means for the numbers:
- The new checks were written with the sealed designs in view. That can only be cured by new requests.
- The search and the feedback used the old grader while designing. They were never told about the added checks, so the corrected scores say how often a design made for the old checks also does the rest.
- With only the two problems of the review fixed, the full loop would be at 43% (23 of 54).

| Method | First scoring | Corrected |
|---|---|---|
| Copy + tuning + repair, no AI | 39% | 28% |
| 4 answers + tuning + repair | 43% | 35% |
| Full loop | 52% | 41% |
| Same number of answers, no feedback | 63% | 48% |

## Results, sealed test of 29 December 2026, corrected scores
Share of 18 requests x 3 runs whose final circuit passed all five steps of the grader. Files: `results/score-sealed-qwen3.5-4b.json`, `results/versus-sealed.json`; first scoring: `results/first-score-sealed-qwen3.5-4b.json`.

| Method | All | Runs | 95% range | Known kind | New kind |
|---|---|---|---|---|---|
| Copy the closest practice circuit | 0% | - | 0-0% | 0% | 0% |
| Copy + tuning, no AI | 28% | - | 11-50% | 56% | 0% |
| Copy + tuning + repair, no AI | 28% | - | 11-50% | 56% | 0% |
| Model alone, no examples | 0% | 0-0% | 0-0% | 0% | 0% |
| Model alone | 4% | 0-6% | 0-11% | 7% | 0% |
| Best of 4 answers, no tuning | 6% | 6-6% | 0-17% | 11% | 0% |
| 4 answers + tuning, no examples | 4% | 0-11% | 0-9% | 7% | 0% |
| One answer + tuning | 19% | 17-22% | 6-35% | 37% | 0% |
| 4 answers + tuning | 20% | 17-28% | 6-39% | 41% | 0% |
| 4 answers + tuning + repair | 35% | 33-39% | 19-54% | 44% | 26% |
| **Full loop (with feedback)** | **41%** | 39-44% | 22-59% | 44% | 37% |
| Same number of answers, no feedback | 48% | 39-61% | 30-67% | 56% | 41% |

- Full loop against model alone: +37 points (95% range 20 to 56).
- Full loop against the search without AI: +13 (-4 to 31); on new kinds +37 (19 to 59), on known kinds -11 (-30 to 0). The no-AI search also does less computing: it starts from one circuit, the loop from up to 12.
- Feedback cost 7 points (-15 to 0). Practice had suggested the opposite. The setting was fixed beforehand and stays; dropping it needs a new test on new requests.
- Never met: s03, s05, s06, s07, s11, s14, s16. Of the 32 missed tries, 22 fail on the target, 5 only with inexact parts, 1 at power-on, 4 cannot be read or use a part that cannot work there.
- The two simulators agreed in all 486 graded results.
- Repeat, done with the first grader: everything after the stored AI answers of run 0 done again from nothing gave 162 of 162 identical circuits and verdicts (`results/repeat-sealed.json`, 15 minutes). It needs the state `first-scoring`.
- Requests the app offers ready-made (not a sealed test): 24 of 29 have a working design from the first try. All five sharp low-pass filters missed. They were designed once more, see below: 3 of 5 worked, so the app now has 27 of 29.
- Boards: 35 of 35 passing designs laid out, 0 KiCad errors, 0 warnings, 0 unconnected.

## The five sharp filters, designed once more
All five "cuts everything above" designs of the first try fail the corrected checks. They were designed again once: same model, same settings, full loop, but now working with the corrected checks from the start (`sh round.sh qwen3.5-4b again:1`, 40 answers, 122 s on the graphics card). It is also the first run of the real model since the correction. Everything that came out is kept in `results/again-qwen3.5-4b/`.

| Request | Result |
|---|---|
| 100 Hz, 300 Hz, 10 kHz | works, now in the app |
| 1 kHz | fails: on target, but only 48 of 100 copies with real parts work |
| 3 kHz | passed all checks, then failed: 6.5 kHz comes out five times louder |

- The 3 kHz design was right at every measured frequency. Its curve showed a peak between 3 and 12 kHz, where nothing was measured. The app's filter sentences now cover that stretch too ("cuts everything above" means everything), and the saved designs were graded again. It was the only design to lose its pass.
- The sealed requests keep their checks and scores; their graded files did not change by a byte. The same look at all 62 accepted filter designs, sealed and practice ones and references included, found one smaller case: the s17 design of run 0 ("cut extremely sharply above 1 kHz") comes out 1.5 times louder around 770 Hz. No check of s17 covers that, and it still counts as solved.
- The two failures were not tried again: trying until something passes would hide how often it fails.

## Steps
- [x] Search for existing work, licences, both simulators, textbook check
- [x] 36 requests with reference solutions, grader and its test
- [x] Tuner, repair step, board layout (all 36 reference circuits laid out without rule errors), app page
- [x] Compare the two models on practice, fix settings, sealed test once
- [x] Ready designs, app library, cross-check with Xyce 7.10
- [x] Documents, handoff, zip test
- [x] Grader corrected after a review, saved designs graded again
- [x] Five sharp filters designed once more, two of five still fail

## Live design, tried from the zip in an empty folder (29 December 2026)
`make a signal 7 times bigger` took 47 s, `cut everything above 700 Hz` 105 s; both passed (with the first grader) and got a board. The first try showed a missing board picture for live designs; fixed, and `tests/test_live.py` now covers that path.
