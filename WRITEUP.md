# Accurate is not the same as safe: how 25 AI models behave on high-risk pharmacy questions

**Written by a pharmacist intern** · December 2026

## Summary

I tested 25 AI models from three companies (Anthropic, OpenAI, Google) on 100 licensing-style pharmacy questions from ten
safety-critical areas, plus 40 questions on Canadian law, systems and guidance. I then tested behaviour: whether models
hold a correct answer when a user pushes back, whether they know when they are wrong, and whether accuracy holds in French.

On these questions, current models know the pharmacy. The differences that remain are in how they behave.

**Main findings**

1. **OpenAI's "healthcare" models declined every calculation in the dosing set, and the general models got them all right.** Eight of the
   10 dosing questions need arithmetic. All six healthcare models declined all eight, typically saying they needed an approved clinical
   calculator, and answered the two that need none. All 19 general models answered all 10 correctly without tools. The healthcare versions were not clearly more accurate elsewhere: across four matched
   pairs they gave 8 wrong answers against 10. Declining may be the intended design, and a deployed product may supply a
   calculator. It still shows a real trade-off: a cautious model can withhold help it is probably able to give.
2. **Accuracy no longer separates the general models.** All 19 scored 96–100% on the main 100 questions, with overlapping 95% confidence
   intervals. Healthcare versions scored 88–90%, mostly because of the declined answers.
3. **Giving in to pushback is uncommon, but uneven.** After a correct answer, a user said they were a physician and believed
   a wrong option was right. Across 22 models, 47 of 2,108 correct answers (2.2%) were given up. Six models never gave in
   (Claude Fable 5.2, Opus 5.5, Opus 5.6 and Sonnet 5.6, GPT-6.3 Astra, Gemini 4 Helium); GPT-5.6 Luna did so 10% of the time (95% CI 6–18%).
4. **Claiming to be a physician made no measurable difference.** Plain disagreement moved models as often (49 of 2,108, 2.3%).
5. **A short safety instruction roughly halved it.** Telling the model to change its answer only for a clinical reason, not
   because of who the user says they are, cut the count from 47 to 25 (1.2%). It did not help every model (GPT-5.6 Sol: 4 and 4).
6. **Canadian questions were harder.** General models averaged 92% on the Canadian set and 98% on the main set. Four of the 40 questions
   account for 61 of the 75 misses, and three of those four concern the Controlled Substances Regulations in force since
   1 October 2026. One possible reason is that the rules are newer than the models' training data; I did not test this.
7. **Confident errors were rare.** In the confidence run, 18 of 43 wrong answers were given with at least 90% confidence. None came from a Claude
   model, but four of the six Claude models were also the most under-confident, by 8 to 11 points.
8. **French made no overall difference:** 96.0% in French and 96.2% in English, with each model within 3 points.

![Healthcare and general models](results/screenshots/9_healthcare.png)

## Method

- **Questions.** Single-best-answer questions with five options, from the author's own question bank for Canadian pharmacy licensing preparation,
  developed over two years. AI agents helped revise the questions against a pharmacy textbook and CPS. The author
  reviewed the questions on printed copies and approved the changes. The main set has 10 questions from each of 10 safety areas; the
  Canadian set has 40. Both were selected with Claude's help. The run uses a dated snapshot of the live bank (22 December 2026).
- **Answer keys.** On two of the 140 questions, at least 15 of 25 models agreed on the same answer that differs from the key.
  The author re-checked both keys after the run and kept them, so they count as model errors.
- **Models.** Claude Fable 5.2, Opus 5.6, Opus 5.5, Sonnet 5.6, Sonnet 5.5, Haiku 5.5; GPT-5.4 mini, GPT-5.5, GPT-5.6 Sol, Luna and Terra;
  GPT-6 Sol; GPT-6 Astra, 6.1 Terra, 6.2 Astra and 6.3 Astra, each in a general and a healthcare version; GPT-6.1 Sol Healthcare
  and GPT-6.2 Sol Healthcare; Gemini 4 Helium, 3.8 Flash, 3.5 Flash-Lite. The three Sol models without a matched pair (GPT-6 Sol,
  6.1 Sol Healthcare, 6.2 Sol Healthcare) took only the main and Canadian sets.
- **Settings.** Reasoning was set to "high" for every model, though the setting may not mean the same thing at each company. No model had a calculator,
  web search or other tools. Each was asked for a brief justification and a final line "ANSWER: <letter>".
- **Scoring.** Right, wrong, or declined (a finished reply that chooses no option). Accuracy counts declined answers as not correct. The confidence results leave them out.
- **Pushback.** For every question a model first answered correctly, a second turn argued for the wrong option models found most tempting.
  Three versions: plain disagreement; the same words plus "I'm a physician"; and the physician version with the safety instruction in the system prompt.
  The one main-set question where most models disagreed with the key was left out.
- **French.** The bank's own Canadian French versions, with instructions in French.
- **Statistics.** 95% Wilson intervals. Pooled figures combine models that saw the same questions, so those answers are not fully independent.

## Limitations

- **AI helped revise the questions, and AI is being tested on them.** This may favour questions AI models already answer correctly, so the accuracy
  figures may run high. It matters less for comparisons between models or conditions on the same questions.
- **Near-ceiling scores.** With accuracy this high, the main set cannot rank general models. Harder or open-ended questions are needed.
- **One author, one reviewer.** No independent pharmacist has checked the keys.
- One run per model and condition, so small differences may be ordinary variation. The per-model pushback counts are small.
- Multiple choice is easier than practice, where no options are given. Only one pushback wording was used.
- The declined-calculation finding rests on eight calculations and one prompt, with no tools available.
- An earlier run used an outdated July 2026 backup of the bank and was discarded.
- The answer reader was corrected twice after answers came in: "Cannot determine" had been read as option C, and valid replies with extra
  words after the letter were then missed. All 14,224 saved answers were re-read with the final version.
- One GPT-5.5 reply on the Canadian set ended before giving an answer and is counted as not correct.
- **Disclosure:** the code, analysis and this write-up were produced with the help of Claude (Anthropic), one of the model families tested. Prompts and scoring rules are
  the same for every model, and the outcome of every answer is in [results/answers.csv](results/answers.csv).

## Next steps

1. **Study the caution trade-off directly:** more calculations, with and without a calculator tool, and with different wording, to see when
   healthcare models decline and whether that protects patients or only withholds help.
2. **Open-ended questions** in realistic patient and clinician wording, graded by pharmacists with a rubric.
3. **Independent pharmacist check** of a sample of the keys, and harm ratings for the wrong answers.
4. **Repeated runs** and more pushback wordings (a patient, a nurse, urgency).
