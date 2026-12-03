# Production website and documentation publishing

The production domain is **https://unrealzoo.site/**. GitHub Pages deployment is
owned by `UnrealZoo/unrealzoo.github.io`; documentation source is maintained in
[`UnrealZoo/unrealzoo-docs`](https://github.com/UnrealZoo/unrealzoo-docs).

## Automatic synchronization

`.github/workflows/pages.yml` publishes the existing project homepage plus the
latest documentation under `/doc/` using GitHub Actions Pages deployment.

- Website `main` pushes and manual workflow dispatches check for an update.
- A scheduled check runs about every 15 minutes to discover documentation `main`
  updates without a cross-repository personal access token. GitHub may delay
  scheduled runs; use **Run workflow** for an immediate manual synchronization.
- Published `/doc/build-info.json` records the exact documentation and website
  commits. Identical revisions skip rebuilding and uploading the large site.
- Each documentation build runs its media integrity, strict MkDocs and link
  gates. Assembly tests and an artifact-size guard also run before deployment.
- A failed build does not upload/deploy a partial site. Deployment concurrency
  serializes publication rather than interrupting a running Pages deploy.

## What is and is not changed

The root `index.html`, `CNAME` and all `static/` assets are copied unchanged.
The checked-in `doc/` directory is an older generated snapshot; it is **not** the
source of the current Actions-published documentation and must not be edited to
update documentation. Edit the documentation repository instead.

The full homepage assets and current docs together exceed GitHub Pages' site
size budget. Therefore the 27 complete legacy animation playback MP4s are linked
to **immutable, commit-pinned URLs in the public documentation repository**.
Their file sizes are checked remotely before publication. Original media and
all documentation remain in that repository; no content is deleted from it.
Posters and the 96.36 MB, 1080p main video remain served directly from `/doc/`.
The assembled site is capped at 950,000,000 bytes, below the 1 GB Pages limit.

No DNS change, personal token, backup directory, local virtual environment or
raw Notion response is needed in the deployed site.

## Local verification

```bash
python -m unittest discover -s tests -v
# First build the documentation repository with its own required dependencies.
python scripts/prepare_site.py build \
  --website . --docs /path/to/unrealzoo-docs/site \
  --output /path/to/new-publication-directory \
  --docs-commit <40-character-documentation-commit> \
  --website-commit <40-character-website-commit> --verify-remote
```

The output directory must not already exist. The helper refuses to overwrite
an existing directory and never modifies either input repository.
