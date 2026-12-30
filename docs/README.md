# Documents

- [PRD: Mock test analyzer](https://claude.ai/artifact/SX8DJhYeixW5Ao4YmrZnmQ)
- [TRD: Mock test analyzer](https://claude.ai/artifact/A3DCB515P9Q2MEMF1KiU6v)

- [Hosting on Render, Aiven and Cloudflare R2](deploy.md)
- [Practice tests and the question bank](practice-tests.md): the second feature, not in the PRD or TRD
- [Beliefs to fix](beliefs.md): the third feature, not in the PRD or TRD

## Where the code differs from the TRD

- **Unreadable papers.** The TRD fails a mock when under half the expected questions are found.
  The code fails it only when fewer than 5 are found, and otherwise adds a note about the count,
  so that shorter sectional mocks can be analyzed.
- **Page images.** The TRD stores rendered page images. The code renders a page when a stage needs
  it and stores nothing extra.
- **API additions.** `GET /v1/config` tells the web app which sign-in methods and limits apply.
  `POST /v1/auth/dev` is the local developer sign-in, available only when `AUTH_DEV_LOGIN` is on.
- **Explanations.** The TRD writes them up front for wrong, guessed and skipped questions. The code
  does so for wrong and guessed answers only. Blank questions are explained when opened, so leaving
  many blank does not set off many AI calls.
- **Answer key in the paper.** When no key is uploaded and the paper ends with its own answers, those
  are used before AI is asked.
- **Request rate limits** are not built yet. One mock per user is processed at a time.
- **Hosting.** The website and API run on Render, the database on Aiven. On Render the worker
  runs inside the API process; as its own process it works exactly as the TRD describes.
