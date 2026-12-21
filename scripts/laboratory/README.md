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

## Private statement images

Run the offline presentation pass after compiling a fresh statement database.
It needs Node 24+, playwright-core and a local Chromium executable. Use the same
trusted, statement-only manifest and asset root as the compiler. If an export
contains display widths, supply them in item.widths in image order (CSS pixels,
null for unspecified). Keep the original SVGs beside the export. An empty
source image needs a verified replacement from the original question.

```sh
umask 077
CHROME_PATH=/path/to/chrome node scripts/laboratory/pictures.cjs /private/raw/laboratory.sqlite /private/export/manifest.json /private/export/statements /private/output/laboratory.sqlite
```

This creates a new database. Existing full scans are retained. The renderer
captures complete questions 14–16 and 32, as well as diagram markup and SVG
formulae identified in other slots. It restores positioned labels on reaction
arrows and renders MathML offline, with no external requests. Inspect the
rendered PNGs before publication. Review any missing-scheme warnings against
the source. A standalone incomplete reaction chain is left in the original
database and omitted from the new selection. A broken complete paper stops
the export instead of changing its numbering.

The new item.picture is a digest in the private images table. The original HTML,
IDs, answer hashes and search text are retained. Validate the output against the
site's existing key index. Record the statement database SHA-256 with the LMS
candidate and install the verified file atomically as private/laboratory.sqlite
on the appropriate site. Regenerate the verified index for the new statement digest. A change to this
file changes the candidate for acceptance. Previously assigned quizzes have
their own copies and are not rewritten.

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

### Audited keys

The private legacy index is an input to the audit only. Model predictions are
never published. The offline solver, if explicitly run, records attempts only.
A teacher can save a missing or disputed short answer for manual grading after
acknowledging the list of affected numbers. The client never receives the key.

Run the audit on a restricted host using the site's own snapshot and the
private evidence ledger. Each JSONL row links the statement bank digest and
exact question hash to an independently checked source document, URL, method
(including any permutation), and payload. Treat this ledger as sensitive and
review its provenance before use. A matching digest alone does not establish
correctness. Do not copy it or generated reports into the application tree.

```sh
umask 077
PYTHONPATH=. python3 scripts/laboratory/audit.py laboratory.sqlite laboratory-keys.sqlite manifest.json proofs.jsonl laboratory-verified.sqlite
```

The output is a fresh index without solver attempts. For the shared candidate
use the audited baseline that includes the original keys of materialized
assignments. Retain the environment-specific audits separately for comparison.
Record the SHA-256 of both the statements and verified SQLite with the
candidate. Stage the matching laboratory-verified.sqlite beside laboratory.sqlite
before migration, using an atomic rename, preserving the previous version.
The migration links unchanged copies, corrects only known old keys and
withholds any unverifiable key. It never writes scores. If installed later,
preview with `bench --site SITE execute lms.lms.laboratory.reconcile.reconcile`
then run the same command with `--kwargs '{"apply":true}'` in the maintenance
window. A new audit requires a new candidate. Back up the SQL database and
private files together for rollback. Existing scores require explicit reviewer
confirmation on the individual submission.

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

## OGE chemistry

Select ОГЭ in the laboratory. The EGE endpoints retain their defaults. OGE requests
pass `exam=oge` and use a separate pair of private databases. Build them offline
with the same dependencies as above, from the repository root.

```sh
python -m scripts.laboratory.compile_oge /private/oge/manifest.json /private/oge/build-01
```

The input is a trusted editorial export. Keep the originals and evidence alongside
the manifest. Use UTF-8, the block format above and the following conventions.

- Prefix entry IDs with `oge:`. Use slots 1–18 and 20–23. Slot 18 contains
  labels 18 and 19 in that order. Each sample has slot 0 and labels 1–23.
  Include all referenced images and repeat any shared context in both items.
- Group equivalent prompts before export. Compare complete pairs together.
  Preserve numbers, oxidation states, diagrams, negation and option order when
  reconciling keys. Never copy digits between different permutations of choices.
  Use a stable content signature per item. Compilation rejects duplicate blocks
  by signature and by final rendered content.
- Each item may have a `proofs` array. Each proof has `file` relative to the
  manifest, its SHA-256 `document`, the publisher HTTPS URL in `source`,
  the editorial reconciliation `method`, and `payload` containing string
  `answers`, `unordered` and optional choice `count`. Use the official answer
  table or compare the publisher key with its worked answer. These checks cover
  transcription and provenance. They cannot detect a mistake shared by both.
  Omit unconfirmed keys. Conflicting proofs go to quarantine. Written tasks
  20–23 have no short answer. Never put solutions in student HTML.
- Inspect `counts.json` and the audit journal. Per-number totals exclude complete
  samples. The picker counts ready pairs when both answers are verified. Test
  saving the samples and a mixed paper in an isolated site before use.
- Install only `laboratory-oge.sqlite` and `laboratory-oge-verified.sqlite` in
  the site's private directory, read-only for the application. Check both file
  digests against the report. Keep manifests, proofs and source material private.

### Teacher links for both exams

Build a separate private index from the original **statement** registry. Supply one
JSON line per occurrence (including written tasks and samples) with fields
`exam` (`ege` or `oge`), `entry`, zero-based `ordinal`, `hash` from
`answers.identity(item)`, publisher HTTPS `url` and a human-readable `locator`
(question number and original ID or paper title). Never substitute a grading
proof URL. Verify publisher hosts and the target page or archive before import.

```sh
python -m scripts.laboratory.compile_sources --ege laboratory.sqlite \
  --oge laboratory-oge.sqlite --records statements.jsonl --output laboratory-sources.sqlite
```

Migrate the site to add the private reference token. Install the resulting file
read-only in the site’s private directory alongside the banks. Refresh it when
either bank changes. Missing links do not prevent grading or test creation.
New copies retain their original publication even after edits. Older copies
get a link only when their rendered prompt identifies one source within the
same exam and collection type.
