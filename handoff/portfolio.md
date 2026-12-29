# Circuit Builder, for the portfolio

**One line:** Say what a small circuit should do; an AI draws it, a computer search fixes it, two simulators check it, and it becomes a finished board layout.

**Niche:** small low-voltage analog circuits (filters, amplifiers, references, oscillators, switches) of up to 10 parts.

**Three numbers** (corrected; do not use the older 52%, 39% or 11% against 48%)
1. **4% to 41%**: sealed requests met by the AI alone and by the full loop. 18 requests, 3 runs each (39% to 44%), settings committed beforehand. Met means: on target in both simulators, and at least 95 of 100 copies with inexact parts still work.
2. **0% against 37%** on the 9 requests of a new kind: search without AI and full loop. This is where the AI helps. Say with it: on familiar kinds the search without AI did better (56% against 44%), and over all 18 it reached 28%, so the overall lead of 13 points is not proven (95% range -4 to 31).
3. **35 of 35** working designs became a two-layer board with no KiCad rule error.

**Say openly:** the first scoring was higher, 52%. A review after the sealed test found that the grader had passed circuits that do not do what was asked (an op-amp without power, a switch working the wrong way round, a pin pushed backwards, filters that leak further out). The checks were made stricter and the same saved designs graded again. The search and the feedback had worked with the old checks.

**Honest points to keep:** telling the AI what went wrong did not help (48% without, 41% with; the setting was fixed beforehand and kept). Seven of the 18 requests were never met. In the app, the sharp filters needed a second design round, and two of the five (1 and 3 kHz) still fail. The two simulators never disagreed in the final test. The requests were written by the same author as the search.

**Do not say:** that a circuit was built or measured, that it is the first (AnalogCoder and others came before), that the boards were reviewed by an engineer, or that it handles mains or high voltage.

**Good story for the video:** "Remove 50 Hz mains hum" (`s10`). The AI's first drawing missed three of five requirements, the search without AI failed too, together they found a working filter of four parts. A good miss: "Amplify only the difference of two wires" (`s12`) was perfect with exact parts, but only 2 of 100 copies with real parts worked.

**Built with:** ngspice, Xyce, KiCad, Qwen3.5 4B, CMA-ES, Python, Docker. Page in plain HTML and Python.

**Licences:** see CREDITS.md. Simulators and KiCad are GPL and are downloaded, not shipped.

**Zip:** `dist/circuit-builder.zip`, 5.1 MB. First start downloads nothing. The optional live design (`python start.py --full`) needs Docker, Ollama and a 6 GB graphics card, and downloads about 4.7 GB once. Port 8043.

**Files here:** `demo.json` (all 18 requests with the AI's first answer, the final circuit, both simulators' values and the misses), `shots/` (1600x1000).
