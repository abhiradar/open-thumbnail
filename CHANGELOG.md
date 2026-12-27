# Changelog

## Unreleased

- Added an install prompt for Codex, Antigravity, and Claude Code, plus manual setup instructions.
- Added contribution, conduct, security, and troubleshooting guides with issue and pull request templates.
- Updated offline tests to cover provider SDKs that use either HTTPX client package.

## 0.1.0

The initial source snapshot includes the two agent skills and the optional Studio CLI.

- **Thumbnail** generates a single design, compares three concepts, critiques an existing image, writes prompts, or remixes a reference.
- **Studio** supports editable HTML and CSS, small-screen previews, technical audits, PNG layers, and raster PSD export.
- The [plugin packager](scripts/package_plugin.py) builds an uploadable ZIP. The [Studio walkthrough](examples/README.md) uses bundled assets for a local demo.
