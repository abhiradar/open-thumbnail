<p align="center">
  <img src="assets/logo.svg" width="88" height="88" alt="">
</p>

<h1 align="center">Open Thumbnail</h1>

<p align="center"><strong>Turn a video title into a YouTube thumbnail in Codex, Antigravity, or Claude Code.</strong></p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#try-it">Try it</a> ·
  <a href="#gallery">Gallery</a> ·
  <a href="#studio">Studio</a> ·
  <a href="CONTRIBUTING.md">Contribute</a> ·
  <a href="LICENSE">MIT license</a>
</p>

![A climber braces against the wind, pulling an orange tent taut on a snowy ledge above the clouds](examples/gallery/mountain-survival.png)

*“I Survived 30 Days in the Mountains” · Generated with Open Thumbnail in Codex*

The title tells you how long. The image makes you wonder **whether that tent will stay on the ledge**. That’s the idea behind Open Thumbnail. Give it a title and it looks for a moment that adds something the words leave out.

> **⚠️ Vibe Code Alert**
>
> This project was 99% vibe coded as a fun Saturday experiment. I wanted to see what different AI agents would do with the same video title. I’m sharing it as is, for anyone who wants to play with it or borrow an idea. I don’t plan to maintain it or provide support. If you want it to work differently, fork it and ask your favorite LLM to help you make it yours.

## Install

**Ask your agent to install it.** Paste this into Antigravity, Codex, or Claude Code in a session that can install plugins.

```text
Install Open Thumbnail from https://github.com/abhiradar/open-thumbnail
for the agent I’m using. Follow this repository’s manual install steps
for my host. Enable both skills, Thumbnail and Studio. Skip the optional
Python CLI. Verify that both skills are available without generating an
image. If I need to approve anything or reload the app, tell me how.
```

For everyday use, the plugin uses your agent’s image generator. Your plan and usage limits apply. If image generation is unavailable, you get a ready-to-use prompt. You only need Python to build the plugin ZIP or run Studio’s local tools.

### Manual install

<details>
<summary><strong>Codex</strong></summary>

Add the marketplace from your terminal.

```sh
codex plugin marketplace add abhiradar/open-thumbnail
```

Open the plugin directory, choose the **Open Thumbnail** marketplace, and install **Open Thumbnail**. In a fresh session, pick **Thumbnail** from the skills list or type `$thumbnail` where supported. If you have a custom plugin upload dialog, you can also [build the ZIP](#plugin-zip).

</details>

<details>
<summary><strong>Antigravity</strong></summary>

With the Antigravity CLI, run these commands and look for `open-thumbnail` in the list.

```sh
agy plugin install https://github.com/abhiradar/open-thumbnail
agy plugin list
```

For a workspace-only install in the standalone IDE, extract the [plugin ZIP](#plugin-zip) into `.agents/plugins/open-thumbnail/` at the project root. Check that `plugin.json` sits directly inside that folder. Reload the workspace and check the skills under **Customizations**.

</details>

<details>
<summary><strong>Claude Code</strong></summary>

Run both commands in your terminal.

```sh
claude plugin marketplace add abhiradar/open-thumbnail
claude plugin install open-thumbnail@open-thumbnail
```

Start a fresh session. Use `/open-thumbnail:thumbnail` for Thumbnail or `/open-thumbnail:open-thumbnail` for Studio. To try a checkout for one session, run `claude --plugin-dir .` from the repository root.

</details>

### Plugin ZIP

If your ChatGPT account offers custom plugin uploads, choose **Add plugin** and upload `outputs/open-thumbnail.zip`. Build it from source with Python 3.10 or newer.

```sh
git clone https://github.com/abhiradar/open-thumbnail.git
cd open-thumbnail
python scripts/package_plugin.py
```

GitHub’s **Download ZIP** contains the entire repository. If you downloaded it that way, extract it and run just the last command inside the project folder. Packaging uses only the Python standard library.

For other agents that support skills, copy both folders under [skills](skills/) into the same skills directory. Thumbnail reads design references from Studio, so keep them together.

## Try it

Select **Open Thumbnail** or **Thumbnail** and try the prompt behind the image above.

> Create a YouTube thumbnail for my video titled “I Survived 30 Days in the Mountains”.

For more control, describe the shot and quote any words you want on the image.

> I turned a closet into a recording booth. Show a studio mic surrounded by winter coats. Use exactly “SAME MIC?” in large letters. Keep my face out of it.

Attach a photo for your likeness or a reference for a recurring character. If your agent doesn’t offer slash commands, ask in plain language.

| I want to… | Shortcut | Result |
| --- | --- | --- |
| Make one thumbnail | `/thumbnail` | One 16:9 image |
| Compare ideas | `/thumbnail abc` | Three distinct images |
| Check an existing design | `/thumbnail critique` | Feedback and fixes in priority order |
| Write a prompt | `/thumbnail prompt` | Text only |
| Edit a reference | `/thumbnail remix` | One variation that keeps your specified details |
| Work with layers | `/thumbnail studio` or `/open-thumbnail` | Editable projects, audits, and exports with local tools |

## Gallery

The same mountain title led to two more takes. Antigravity showed how small the shelter was. Studio in Codex turned the shelter itself into a question.

<table>
  <thead>
    <tr>
      <th width="50%" align="center">Antigravity · No text</th>
      <th width="50%" align="center">Codex · Studio</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><a href="examples/gallery/ridge-camp.jpg"><img width="640" alt="A climber kneels beside a glowing orange tent under a snow-covered ridge" src="examples/gallery/ridge-camp.jpg"></a></td>
      <td><a href="examples/gallery/mountain-home.png"><img width="640" alt="A climber shelters by a campfire beneath the word HOME?" src="examples/gallery/mountain-home.png"></a></td>
    </tr>
  </tbody>
</table>

You can also render these two designs locally with the Studio CLI. Follow the links to open the editable source.

<table>
  <thead>
    <tr>
      <th width="50%" align="center"><a href="examples/showcases/doc_editorial.html">The Vanishing Island · HTML</a></th>
      <th width="50%" align="center"><a href="examples/build.json">Same Desk · Variant B</a></th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><a href="examples/gallery/vanishing-island.png"><img width="640" alt="A marked map and the headline It Never Existed" src="examples/gallery/vanishing-island.png"></a></td>
      <td><a href="examples/gallery/same-desk.png"><img width="640" alt="A home recording desk before and after a lighting makeover" src="examples/gallery/same-desk.png"></a></td>
    </tr>
  </tbody>
</table>

## Studio

Use [Thumbnail](skills/thumbnail/SKILL.md) for a quick image. Choose [Studio](skills/open-thumbnail/SKILL.md) to compare designs at phone size, edit HTML and CSS, or export six raster layers to a PSD. Without local tools, Studio can still help with the concept and use your agent’s image generator.

<details>
<summary><strong>Set up the optional Python CLI and build the demo</strong></summary>

Start in the [source checkout](#plugin-zip) with Python 3.10 or newer. Create and activate a virtual environment.

| Shell | Create | Activate |
| --- | --- | --- |
| Windows PowerShell | `py -m venv .venv` | `.\.venv\Scripts\Activate.ps1` |
| macOS or Linux | `python3 -m venv .venv` | `source .venv/bin/activate` |

```sh
python -m pip install .
open-thumbnail doctor
```

If the browser check fails, run `python -m playwright install chromium` and repeat `open-thumbnail doctor`. The demo uses local artwork and needs no provider key. Choose a new or empty output folder.

```sh
open-thumbnail build examples/build.json -o outputs/first-run --layers
```

Open `outputs/first-run/export/comparison_sheet_blind.png` and compare the smallest previews. Then read the matching titles in `outputs/first-run/export/packaging.md`. Scores check contrast, clutter, and safe zones. They don’t predict click-through rate.

</details>

[Studio walkthrough](examples/README.md) · [CLI reference](skills/open-thumbnail/cli.md)

## Privacy and artwork

Keep unpublished work in the ignored `outputs/` folder and keys in environment variables. Only render HTML you trust. Your agent and image providers may process uploaded material. Review exports for private details and check artwork licenses before publishing. See the [security policy](SECURITY.md) for safe reporting.

## Contribute

Forks and focused pull requests are welcome. There’s no guarantee of review or a merge. The [contribution guide](CONTRIBUTING.md) covers setup, testing, and what to include. For troubleshooting, start with [common issues](SUPPORT.md).

[Code of conduct](CODE_OF_CONDUCT.md) · [Changelog](CHANGELOG.md) · [CI results](https://github.com/abhiradar/open-thumbnail/actions/workflows/ci.yml)

## License

Code and documentation use the [MIT License](LICENSE). The bundled fonts use the SIL Open Font License 1.1. See the notices for [Anton](src/open_thumbnail/templates/fonts/OFL-Anton.txt), [Barlow Condensed](src/open_thumbnail/templates/fonts/OFL-BarlowCondensed.txt), and [Inter](src/open_thumbnail/templates/fonts/OFL-Inter.txt). Third-party artwork keeps its original license.
