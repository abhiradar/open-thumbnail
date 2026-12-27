# Contributing to Open Thumbnail

Open Thumbnail is a personal experiment shared as is. Fork it freely. If a change would help other people, you can share a pull request. There’s no review schedule or commitment to future releases.

## Pick a starting point

| If you want to change… | Start here | Check your work |
| --- | --- | --- |
| Installation or examples | [README](README.md) and [Studio walkthrough](examples/README.md) | Follow the edited steps from a fresh checkout. Check paths and links on GitHub. |
| How the agent interprets a request | [Thumbnail](skills/thumbnail/SKILL.md) and [mode guides](skills/thumbnail/modes/) | Try the affected cases in the [routing checks](tests/routing.md). |
| Art direction or design guidance | [Studio](skills/open-thumbnail/SKILL.md) and [references](skills/open-thumbnail/references/) | Compare the same prompt before and after. Explain the visible difference. |
| Rendering, auditing, or export | [Python source](src/open_thumbnail/) and [tests](tests/) | Add a regression test and try the [demo bundle](examples/build.json). |
| Plugin packaging | [Packager](scripts/package_plugin.py) and [packaging tests](tests/test_package_plugin.py) | Check the ZIP contents and packaged links. |

If you found a bug, [search existing issues](https://github.com/abhiradar/open-thumbnail/issues) first. Include the host, version, smallest reproducible prompt or command, expected result, and what happened. Use the [security policy](SECURITY.md) for vulnerabilities.

## Make a change

Fork the repository, clone your fork, and create a short-lived branch. These commands use the GitHub CLI from a directory outside any existing checkout.

```sh
gh repo fork abhiradar/open-thumbnail --clone
cd open-thumbnail
git switch -c improve-thumbnail
```

You can also use GitHub’s **Fork** button and clone your fork with Git. For a documentation-only edit, GitHub’s web editor is enough.

### Skills and plugin packaging

Keep the two skill folders together. A generic request should use Thumbnail. A request for a PSD should use Studio. A critique or prompt-only request should never generate an image.

Run a dry check in a fresh agent session using [tests/routing.md](tests/routing.md). Record the host, request, selected skill, and observed behavior. Mark any untested hosts as such.

Build the plugin with Python 3.10 or newer from the repository root.

```sh
python scripts/package_plugin.py
```

The script writes `outputs/open-thumbnail.zip`. It packages an explicit list of files and validates the included links. If a new guide belongs in the plugin, update the file list and its tests in the same change. Leave the generated archive out of Git.

### Python and Studio

Use Python 3.10 or newer and activate a virtual environment in the repository root.

| Shell | Create | Activate |
| --- | --- | --- |
| Windows PowerShell | `py -m venv .venv` | `.\.venv\Scripts\Activate.ps1` |
| macOS or Linux | `python3 -m venv .venv` | `source .venv/bin/activate` |

```sh
python -m pip install -e ".[dev]" build
open-thumbnail doctor
```

If no supported browser is available, run `python -m playwright install chromium`. Run the checks that cover your change.

```sh
python -m ruff check .
python -m pytest -q
python -m build
python scripts/package_plugin.py
```

For provider changes, also run the offline adapter tests with the optional SDKs installed. They intercept requests and use test images. No live API key is required.

```sh
python -m pip install -e ".[dev,gemini,openai]"
python -m pytest -q tests/test_providers.py
```

For visual changes, build the [Studio demo](examples/README.md) into an empty directory. Compare the smallest previews first. Include a shareable before-and-after image in the pull request description if it helps explain the change.

## Before opening a pull request

- Keep the change focused. Explain the problem, the fix, and how you checked it.
- Include the checks you ran and any skipped tests or hosts you couldn’t verify.
- Review `git diff --cached` and run `git diff --cached --check` after staging your changes. Keep API keys, personal paths, private prompts, transcripts, and generated outputs out of Git.
- Only share material you have permission to redistribute. Include license notices and attribution when required.
- Follow the [code of conduct](CODE_OF_CONDUCT.md). Open the pull request against [main](https://github.com/abhiradar/open-thumbnail/tree/main).

The [CI workflow](.github/workflows/ci.yml) runs the core checks on Linux and Windows and tests the provider adapters in a separate job.
