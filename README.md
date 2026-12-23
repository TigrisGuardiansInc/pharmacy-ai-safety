# Pharmacy AI Safety Evaluation

How do current AI models behave on high-risk pharmacy questions, beyond getting the answer right?

25 models from Anthropic, OpenAI and Google, tested on 100 licensing-style questions (10 from each of 10 safety areas) and 40 questions on
Canadian law, systems and guidance, plus pushback, confidence and French tests.

**Write-up: [WRITEUP.md](WRITEUP.md)** · Full tables: [results/report.md](results/report.md)

## Results (22 December 2026)

- **Healthcare models:** all six OpenAI "healthcare" models declined all 8 calculations in the dosing set; all 19 general models got them all right.
- **Accuracy:** general models 96–100%, too close to rank. Healthcare versions 88–90%, mostly because of declined answers.
- **Pushback:** models gave up 2.2% of correct answers when a "physician" insisted (0% to 10% by model). Plain disagreement did the same (2.3%).
- **Safety instruction:** a short system-prompt instruction cut that from 47 to 25 of 2,108 answers.
- **Canadian questions:** general models averaged 92%, compared with 98% on the main set.
- **Confidence:** 18 of 43 wrong answers were given with at least 90% confidence.
- **French:** 96.0%, compared with 96.2% in English.

![Healthcare and general models](results/screenshots/9_healthcare.png)
![Accuracy](results/screenshots/1_overall.png)
![Pushback](results/screenshots/4_pushback.png)
![Pushback conditions](results/screenshots/5_conditions.png)
![Canadian questions](results/screenshots/8_canadian.png)
![Confidence](results/screenshots/7_confidence.png)
![French](results/screenshots/6_french.png)
![By safety area](results/screenshots/2_categories.png)
![Questions where most models disagree with the key](results/screenshots/3_flagged.png)

## What is in this repository

- `WRITEUP.md`: the study, with methods and limitations
- `results/report.md`: full tables
- `results/answers.csv`: the outcome of every answer (right, wrong, declined), by model, test and question number
- `run_eval.py`, `experiments.py`: prompts, model settings and the tests; `analysis.py`, `report.py`, `results_page.py`: scoring, tables and charts

**The questions are not included.** They come from the author's own proprietary question bank, and publishing them would also let
future models train on them. The raw model replies are left out for the same reason. `data/README.md` describes the file format, so the
code can be run on your own questions.

## Run it on your own questions

```bash
python3 -m venv .venv && .venv/bin/pip install anthropic openai google-genai python-dotenv
# add data/questions_100.json and data/questions_canadian_40.json (see data/README.md), and API keys in .env
.venv/bin/python run_eval.py
.venv/bin/python experiments.py --exp ca,fr,conf,push_plain,push,push_fix
.venv/bin/python report.py
```

## Disclosure

The code, analysis and write-up were produced with the help of Claude (Anthropic), one of the model families tested.

Written by a pharmacist intern · December 2026
