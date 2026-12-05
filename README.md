# WearTAK Manual

## Purpose and Capabilities

Public, searchable mirror of the [canonical Confluence manual](https://wiki.tak.gov/spaces/~alex@weartak.com/pages/454033873/WearTAK+Manual), preserving its page hierarchy and available screenshots. WearTAK works standalone; the ATAK companion plugin is optional.

Capabilities and Walkthroughs links to individual capability pages. The original walkthrough table remains available for reference.

## Status

**Review in progress:** imported material may describe older releases or features moved to plugins. DESIGNING and TEAMING are historical labels requiring verification. Missing source attachments and other import gaps appear in `docs/import-report.json`.

## Point of Contacts

WearTAK: [weartak.com](https://weartak.com/).

## Ports Required

HTTPS (443) for Confluence access and the published manual.

## Equipment Required

A web browser to read the manual. Python 3 is required to stage an import.

## Equipment Supported

See the manual's hardware and deployment pages.

## Compilation

The site is static; no build dependencies are required. To create a **private** staging copy on Windows:

```powershell
python scripts\sync_confluence.py --output C:\private\weartak-manual-review
```

The output directory must be new or empty and outside this repository. The importer reads the `tak-confluence-api` Windows Credential Manager entry, or uses `CONFLUENCE_TOKEN` if supplied. Never put credentials or unreviewed content in this public repository.

## Developer Notes

Confluence is canonical. Future imports are **not** automatically published: stage privately, inspect all content and `import-report.json`, resolve or explicitly accept gaps, then copy only approved output into `docs` and commit it to `develop`. Review screenshots and linked attachments as well as text. Delete obsolete files from `docs` when promoting an approved complete snapshot. A failed import may leave an incomplete staging directory; discard it and use a new empty directory.

Publishing requires a separate manual run of the [Publish approved manual workflow](https://github.com/aegorsuch/weartak-manual/actions/workflows/pages.yml) on `develop`. Commits and staging do not trigger deployment.

The importer copies referenced Confluence attachments and rewrites links to mirrored pages. Where Confluence shows a missing `worddav` image, the importer can recover a same-named attachment from another manual page only when its bytes match the MD5 encoded in the filename; these recoveries are listed in the import report. Links to pages outside the mirrored hierarchy remain Confluence links and may require access. Missing attachments and unsupported embeds are reported rather than silently treated as successfully mirrored.

Run importer tests with `python -m unittest discover -s tests` and search tests with `node tests\test_search.js`.

## License

Original repository code is licensed under GPL-3.0; imported manual content and other third-party material remain subject to their applicable rights.
