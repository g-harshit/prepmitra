# Accuracy checks

This folder will hold one script per AI task, run against the validation set of real mock papers:
questions extracted correctly, ticks read correctly, response sheets read correctly, AI key answers
matching official keys, and tags matching hand labels.

Nothing is here yet because the validation set has not been collected.

The papers themselves must never be committed. They are copyrighted. Keep them in private storage
and commit only the expected results. `evals/papers/` is in `.gitignore` for local copies.
