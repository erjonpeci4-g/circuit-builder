# Circuit Builder, explained for Erjon

## The idea
An analog circuit is a handful of parts wired together so that electricity does something useful: remove a hum, make a sound louder, wait before switching. Designing one means choosing the **wiring** (what connects to what) and the **values** (how big each part is).

Language models write circuits that look right and usually are not. So here the AI only makes a first drawing. Ordinary computer search fixes it, and two physics programs decide whether it works.

## The words you need
- **Netlist:** a circuit as text. `R1 in out 10k` means a 10 kilohm resistor between the points "in" and "out".
- **ngspice and Xyce:** programs that calculate every voltage in a circuit. ngspice is the classic free one. Xyce comes from Sandia National Laboratories. Different code, same physics, so a mistake in one is unlikely to be repeated in the other.
- **Op-amp:** a small chip that amplifies. Most circuits here use one or two.
- **Decibel (dB):** a way to write how much bigger or smaller a signal gets. -3 dB is about 70% of the height, -20 dB is a tenth.
- **Tolerance:** a "10k" resistor is really 9.9k to 10.1k. A good design still works.
- **CMA-ES:** a search that tries a cloud of values, moves the cloud toward the better ones, and repeats.
- **KiCad and DRC:** KiCad is a free board design program. Its design rule check (DRC) looks for copper too close together, missing connections and so on.

## What happens to a request
1. **Draw.** Qwen3.5 4B, a small open model on the laptop's graphics card, writes four circuits. It sees two similar solved examples.
2. **Tune.** CMA-ES finds good values, then a second search moves to values that shops sell.
3. **Mend.** If none works, the program tries every single change of wiring: move one leg, add one part, remove one part. The best one may be changed once more.
4. **Tell.** If it still fails, the AI hears what was measured and tries again, at most three rounds.
5. **Judge.** Five steps: can it be read, does it hit the target in ngspice, does it start properly when power arrives, does Xyce agree, and do 95 of 100 copies with inexact parts still work.
6. **Lay out.** Our own code places the parts and draws the copper on two layers. KiCad checks it and exports the factory files.

## How it was tested
- **The simulators first.** Ten small circuits with known formulas. Both matched. The official Xyce 7.10.0, built from source, gave the same 94 measurements as the everyday version.
- **The judge next.** All 47 good circuits passed and all 21 planted wrong ones failed. Then 500 circuits with one random mistake: 462 failed. The other 38 passed because they really still meet the request.
- **The method last.** 36 requests, half for practice, half sealed. All choices were made on practice, written down and committed. Then the sealed half was scored once, three runs each.

| Sealed requests met | All 18 | 9 of a known kind | 9 of a new kind |
|---|---|---|---|
| AI alone | 4% | 7% | 0% |
| Search without AI | 39% | 67% | 11% |
| Full loop | **52%** | 56% | **48%** |

In plain words: the AI alone is nearly useless, search alone is good when a similar circuit exists, and together they also manage things they have no example for.

## What went wrong, and what it taught
- **A simulator happily "proved" amplifiers wired backwards.** On paper they balance, in reality they would jam against the supply. That is why the "wakes up" step switches the power on and looks. It caught 19 of 23 such cases that the target check let through.
- **The two simulators first disagreed** on circuits that make their own wave. ngspice's default precision was too loose. Tighter settings fixed it. They also used slightly different frequency points, so we now give both the same ones.
- **The search got stuck** when starting values were far off, because "very bad" and "extremely bad" scored the same. Giving them different scores fixed it (17 to 18 of 18 on known wirings).
- **Feedback made things worse.** On practice it looked good (83% against 72%). On the sealed requests fresh answers did better (63% against 52%). The settings were fixed, so 52% is the number we report.
- **Perfect on paper, useless in a shop.** One amplifier hit its target exactly in both simulators, but only 2 of 100 copies worked. The search had found a trick: the amplifier sat almost jammed against its supply, and the strength was right only for one exact value of the chip's small built-in error. Every real chip has a different one.

## Limits
- Nothing was built or measured. Simulation is not a real-world test.
- 18 requests are few. The lead over search without AI (13 points) could be chance: the 95% range goes from 7 worse to 33 better. On new kinds alone it is 37 points (11 to 63).
- The same author wrote the requests, the solutions and the search.
- The search gives what was asked and nothing more. One filter made for "cut everything above 700 Hz" meets its three checkpoints, but lets very fast signals creep back, because no requirement forbade it. Good requirements matter as much as good search.
- Small circuits, up to 9 V, 10 parts, one kind of op-amp in a simple model. No heat, no noise.
- Among the 29 ready-made requests in the app, 26 worked and 3 did not: all three are sharp low-pass filters (100 Hz, 3 kHz, 10 kHz), so that sentence is the weakest one.
- Others did related work earlier (AnalogCoder, Masala-CHAI and more, listed in PLAN.md). This is not the first.

## Ten questions you may get
1. **What does it do?** You say what a small circuit should do, it designs it, checks it in two simulators and lays out a board.
2. **Why not just ask a chatbot?** The model alone met 4% of the sealed requests. With search and checking, 52%.
3. **Why two simulators?** One can be wrong or badly set up. They never disagreed in the final test, but the comparison exposed wrong settings while building.
4. **How do you know the grader is right?** It was tested itself: good circuits must pass, planted wrong ones must fail, and 500 random mistakes were tried.
5. **What is your baseline?** Not only the AI alone. Also a search with no AI that starts from the closest known circuit. It reached 39%.
6. **So does the AI matter?** For new kinds of circuit, yes: 48% against 11%. For familiar kinds, no: the search without it did better.
7. **How did you avoid fooling yourself?** Sealed requests, settings committed before scoring, scored once, ranges reported, and a disappointing result kept.
8. **What are the 100 copies?** Each copy gets parts slightly off, as in real life: resistors 1%, capacitors 5%, transistors much more. 95 must work.
9. **Is it safe to run what an AI writes?** Its text never reaches a simulator. Only five kinds of line are read, our code writes the real files, and it runs in a container without network and with limits.
10. **What would you do next?** Drop the feedback step, test that on new requests, then build a few boards and measure them.
