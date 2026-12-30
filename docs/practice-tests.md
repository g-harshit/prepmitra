# Practice tests and the question bank

A practice test is a short test on the subtopics where a mock lost the most marks. It is made
from the report's "Where marks went" tab and taken under **Practice**.

## How a test is made

1. **Plan.** The subtopics of the mock are ranked by marks missed (wrong and blank answers). The
   test covers up to four of them, at least three questions each, and the rest are shared out in
   proportion to marks missed. The level for each subtopic follows the accuracy there: under 40%
   easy, under 70% medium, otherwise hard.
2. **Fill from the bank.** Questions come from `bank_questions`, one bank shared by all users. A
   question is filed under a subtopic slug, so exams whose topic trees share that slug share the
   question. A user is never given a question they have already had.
3. **Write what is missing.** If the bank is short, the test waits (`preparing`) and the worker
   has the AI write the missing questions. Each new question is then solved again by a separate
   request that is not told the intended answer. Where the two answers agree the question becomes
   `active`. Where they do not, it is stored as `held` with the reason and is never served.
4. **Take it.** Answers are saved as they are chosen. Finishing scores the test with the exam's
   own marking and shows the answer and an explanation for every question.

So the bank fills as it is used, and a question is paid for once however many people answer it.
With AI off, a test can only be made from questions already in the bank.

## Keeping bad questions out

- A question that fails its check is never served.
- A user can report a question once the test is finished. One report takes it out of use
  (`REPORTS_TO_HOLD` in `packages/core/src/prepmitra_core/practice.py`).
- Held questions stay in the table with `held_reason`, for review.

## Difficulty

A question starts at the level it was written for. After 20 answers its level follows how
people did: over 70% right is easy, under 40% is hard.

## Filling the bank ahead of time

```
make bank EXAM=upsc-cse-prelims-gs1 TOPIC=geography
```

tops every subtopic of the topic up to four active questions per level, using the AI provider
and database in the environment. Leave `TOPIC` out for the whole paper.

## Not built yet

- Previous-year questions. Only AI-written questions are in the bank.
- Picking topics by hand in the website. The API accepts `subtopics`, the screens do not offer it.
- A screen for reviewing held questions.
- Questions in Hindi.
