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
converts images to PNG. No answer key is imported. Check formulas, historical
marks and page cuts against the original before distributing work to students.

## Runtime

The site needs the usual schema migration for LMS Quiz and the compiled file
at `sites/<site>/private/laboratory.sqlite`, readable by the web worker.
Publish the closed database separately from the application image. Keep IDs
stable when refreshing it. Missing data disables the laboratory API.
Previous quizzes keep their own questions and private File attachments.

The server resolves IDs, validates a complete template or a single sample,
and creates a normal LMS Quiz. The existing catalogue places it in
«Варианты ЕГЭ». The teacher assigns it from there. The quiz uses written
solutions with manual grading. Samples are immutable. Changes to ordinary
assemblies are handled by the standard quiz editor.
