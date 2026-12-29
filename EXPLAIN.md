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
6. **Lay out.** The project's own code places the parts and draws the copper on two layers. KiCad checks it and exports the factory files.

## How it was tested
- **The simulators first.** Ten small circuits with known formulas. Both matched. The official Xyce 7.10.0, built from source, gave the same 94 measurements as the everyday version.
- **The judge next.** All 47 good circuits passed and all 42 wrong ones failed. Of those 42, 21 are designs that had fooled an earlier version of the judge. Then 500 circuits with one random mistake: 462 failed. The other 38 passed because they really still meet the request.
- **The method last.** 36 requests, half for practice, half sealed. All choices were made on practice, written down and committed. Then the sealed half was run once, three tries each. The scores below were corrected afterwards, see the next part.

| Sealed requests met | All 18 | 9 of a known kind | 9 of a new kind |
|---|---|---|---|
| AI alone | 4% | 7% | 0% |
| Search without AI | 28% | 56% | 0% |
| Full loop | **41%** | 44% | **37%** |

In plain words: the AI alone is nearly useless, search alone is good when a similar circuit exists, and together they also manage things they have no example for.

## The judge was too kind, and the score went down
The first scoring said 52%. A review the same day found passing circuits that do not do what was asked. So every sentence of every request was read again with one question: is this measured? Often it was not.

- **A chip without power.** Two requests have no supply, yet an op-amp was accepted there. In the simulator it "worked" on a wire connected to nothing. Now it is refused.
- **A switch that went the wrong way.** The request says: go low when the input rises past 3 V. The judge looked at the voltage but not at the direction. It also tested one speed only, and a capacitor can fake a memory at one speed. Now direction counts, and a 20 times slower input is tried too.
- **A pin pushed backwards.** A control pin may give 0.5 mA. The judge checked "not more than 0.5", and minus 24 passed. Now both directions have a limit.
- **Filters that leak further out.** They were right at three points and let signals back in beyond them. Now the limits must hold everywhere up to ten times further out, and what must be kept out stays out up to 100 kHz. The first fix looked at one point further out, and one filter was right there and had a peak behind it. That showed only by looking at the curve. Later the same thing happened between two points: a new 3 kHz filter passed everything and made 6.5 kHz five times louder. The app's filter sentences now check that stretch too.

Then the same saved designs were graded again: 52% became 41%, and the search without AI went from 39% to 28%. The two problems the review named take the full loop to 43%; the ones found after that take it to 41%.

Be open about two things. The new checks were written after the designs had been seen. And the search and the feedback had worked with the old checks, so nobody told them about the new ones. A fresh test with new requests would be the clean way to measure it again.

## What went wrong, and what it taught
- **A simulator happily "proved" amplifiers wired backwards.** On paper they balance, in reality they would jam against the supply. That is why the "wakes up" step switches the power on and looks. It caught 19 of 23 such cases that the target check let through.
- **The two simulators first disagreed** on circuits that make their own wave. ngspice's default precision was too loose. Tighter settings fixed it. They also used slightly different frequency points, so both now get the same ones.
- **The search got stuck** when starting values were far off, because "very bad" and "extremely bad" scored the same. Giving them different scores fixed it (17 to 18 of 18 on known wirings).
- **Feedback made things worse.** On practice it looked good (83% against 72% in the first scoring, 72% against 67% corrected). On the sealed requests fresh answers did better (48% against 41%). The settings were fixed, so 41% is the reported number.
- **Perfect on paper, useless in a shop.** One amplifier hit its target exactly in both simulators, but only 2 of 100 copies worked. The search had found a trick: the amplifier sat almost jammed against its supply, and the strength was right only for one exact value of the chip's small built-in error. Every real chip has a different one.

## Limits
- Nothing was built or measured. Simulation is not a real-world test.
- 18 requests are few. The lead over search without AI (13 points) could be chance: the 95% range goes from 4 worse to 31 better. On new kinds alone it is 37 points (19 to 59).
- The same author wrote the requests, the solutions and the search.
- The search gives what was asked and nothing more. Whatever a request forgets to measure, it may get wrong. The gaps that were found are closed, but there can be others.
- Small circuits, up to 9 V, 10 parts, one kind of op-amp in a simple model. No heat, no noise.
- Of the 29 ready-made requests in the app, 24 worked at the first try. The five that failed are all sharp low-pass filters. They were designed once more with the same settings: 100 Hz, 300 Hz and 10 kHz now work, 1 kHz and 3 kHz still fail, and the app says so.
- One solved test request, the very sharp filter (s17), makes tones just below its limit 1.5 times louder. No check forbids it, so it still counts.
- Others did related work earlier (AnalogCoder, Masala-CHAI and more, listed in PLAN.md). This is not the first.

## Ten questions you may get
1. **What does it do?** You say what a small circuit should do, it designs it, checks it in two simulators and lays out a board.
2. **Why not just ask a chatbot?** The model alone met 4% of the sealed requests. With search and checking, 41%.
3. **Why two simulators?** One can be wrong or badly set up. They never disagreed in the final test, but the comparison exposed wrong settings while building.
4. **How do you know the grader is right?** It was tested itself: good circuits must pass, planted wrong ones must fail, and 500 random mistakes were tried. It still had holes: a review found circuits that passed and should not have. I fixed them, added those circuits to its test, and the score fell from 52% to 41%.
5. **What is your baseline?** Not only the AI alone. Also a search with no AI that starts from the closest known circuit. It reached 28%.
6. **So does the AI matter?** For new kinds of circuit, yes: 37% against 0%. For familiar kinds, no: the search without it did better.
7. **How did you avoid fooling yourself?** Sealed requests, settings committed before the test, ranges reported, and a disappointing result kept. When the judge turned out too kind, I lowered the score and said so.
8. **What are the 100 copies?** Each copy gets parts slightly off, as in real life: resistors 1%, capacitors 5%, transistors much more. 95 must work.
9. **Is it safe to run what an AI writes?** Its text never reaches a simulator. Only five kinds of line are read, my code writes the real files, and it runs in a container without network and with limits.
10. **What would you do next?** Write new sealed requests with the stricter checks from the start, test without the feedback step, then build a few boards and measure them.
