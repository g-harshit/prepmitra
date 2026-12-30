# Beliefs to fix

Most questions in these exams test several statements at once, and the option a candidate picks
shows what they think of each. Choosing "1 and 3 only" when the answer is "1 only" means taking
statement 3 as true. The report's "Beliefs to fix" tab and the **Beliefs** page keep that: a list
of the specific statements a user took the wrong way, each with the correct fact, and a true or
false check that brings each one back until it is answered right twice in a row.

## How the list is made

The `beliefs` job runs after a mock is scored (when AI is on), and from the button on the tab for
mocks scored earlier. It looks at every question answered wrongly, or rightly by a guess.

1. **Find.** `find_beliefs` is given the question, the correct option and the chosen option, five
   questions at a time. For each statement the question tested it returns the statement rewritten
   to stand on its own, whether it is true, a correction, and what the chosen option shows:
   `believed_true`, `believed_false` or `unknown`. A "how many are correct" question gives only a
   count, so its statements are usually `unknown`.
2. **Keep what needs work.** Statements the answer shows were taken the right way are dropped.
   Those taken the wrong way, and those the answer does not settle, are kept.
3. **Check.** `judge_statements` judges each kept statement true or false with nothing else to go
   on. Where its verdict differs from step 1 the statement is stored as `held` with the reason and
   is never shown: a wrong "fact" here would teach the mistake it is meant to fix.

Changing an answer or the key after the report queues the job again. It removes the statements of
questions that changed and works those out afresh, and leaves the rest alone.

## The check

- A statement is due when it is new, the day after a wrong answer, or three days after a right one.
- Two right answers in a row clear it.
- Statements the paper showed were held wrongly are asked first.
- A statement the paper did not settle keeps its answer hidden in the list until it has been asked.

## Not built yet

- Recognising the same wrong belief across two mocks. Each mock's statements stand alone.
- A screen for reviewing held statements, and a way for a user to report one.
- Statements in Hindi.
