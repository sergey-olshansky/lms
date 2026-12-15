# Chemistry laboratory

The teacher route is `/quizzes/laboratory`. Access requires Course Creator.
The database is private per site. Keep source material, the input manifest and
SQLite outside the repository and the public asset build.

## Offline compilation

Use a separate Python environment with Beautiful Soup, Pillow and resvg-py.
For example, with a trusted, rights-cleared content export on a private host

```sh
uv run --with beautifulsoup4 --with pillow --with resvg-py python scripts/laboratory/build.py manifest.json /private/export/statements /private/output/laboratory.sqlite
```

The UTF-8 manifest has arrays `blocks` and `samples`. Each entry has a unique
string `id`, a `source`, a `title` and ordered `items`. A block also has its first
exam number as integer `slot`. Slots 1 and 29 contain 1–3 and 29–30 respectively.
Repeat any shared premise in each question so each remains readable on its own.
A sample is a complete, ordered paper, including historical numbering.

Each item supplies a string `label`, statement-only `html`, positive integer
`marks` and, for selectable blocks, an original question `id` and a content
signature `sig` for duplicate detection. Image paths are relative to the second
argument and must resolve inside its parent export directory. The offline tool
converts images to PNG. This stage imports statements only. Check formulas, historical
marks and page cuts against the original before distributing work to students.

## Answer keys

Run the following on the private export host. The root contains
`chemistry-private/laboratory.sqlite`, `chemistry-sources/{reshu,webege}.jsonl`
and `fipi-chemistry-bank/questions.jsonl` from the same export. An optional
`chemistry-private/checked.json` maps SHA-256 of label, NUL and exact compiled HTML
to objects containing a source and a payload (answers, count, unordered).

```sh
umask 077
PYTHONPATH=. python3 scripts/laboratory/seed_keys.py /private/export /private/output/laboratory-keys.sqlite
```

Install both SQLite files in the same site private directory. The web API
opens both read-only. The offline and priority workers write approved keys using independent SQLite transactions.
Run one copy from the bench with the configured GLM account and private site
path. This sends public tasks and their images to GLM, never submissions.
It may take a long time. Rerunning resumes missing passes. Keep a backup of
the key index before changing the source export.

```sh
env/bin/python apps/lms/scripts/laboratory/solve_bank.py sites/SITE
```

AI keys require two matching responses, which can still share a mistake.
Review conflicts in the private attempts table. The full catalogue stays available during enrichment. Saving a selection with
missing keys starts a priority job. The quiz is inserted only once every short
answer has a key. The second part is reserved for instructor grading.

## Runtime

The site needs the usual schema migration for LMS Quiz and the compiled file
at `sites/<site>/private/laboratory.sqlite`, readable by the web worker.
Publish the closed database separately from the application image. Keep IDs
stable when refreshing it. Missing data disables the laboratory API.
Previous quizzes keep their own questions and private File attachments.

The server resolves IDs, validates a complete template or a single sample,
and creates a normal LMS Quiz. The existing catalogue places it in
«Варианты ЕГЭ». The teacher assigns it from there. Short questions use the PDF trainer fields and server-side key replay.
Written solutions use the file bundle. Both samples and custom assemblies create
independent quizzes with their own questions. The standard quiz editor can change
the saved quiz, including its answer keys and scoring, without writing back to
the source catalogue. The laboratory origin stays server-managed.
