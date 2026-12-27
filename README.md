# Open Thumbnail

**Turn a video idea into a YouTube thumbnail in your AI agent.** Give it a title, a rough idea, or a reference image. It picks a moment to show, generates a 16:9 image, and checks the preview when it can.

[Install](#install) · [Try a prompt](#try-a-prompt) · [Studio](#studio) · [Contribute](#contribute) · [MIT license](LICENSE)

![A climber pulls an orange tent taut on a snowy ledge above the clouds](examples/gallery/mountain-survival.png)

*“I Survived 30 Days in the Mountains” · Generated with Open Thumbnail in Codex*

The title gives you the 30 days. The picture gives you a question. **Can they keep that tent on the ledge?** That’s the idea behind Open Thumbnail. Let the title and image tell different parts of the same story.

I built this entirely for fun. It’s a completely vibe-coded side project, and I’m sharing it so you can try it, break it, and make it your own.

## Install

Pick your host. For everyday use, **Thumbnail** uses the image generator already available in your agent. Your host’s plan and usage limits apply. If generation is unavailable, you get a prompt you can use elsewhere. No separate API key or local renderer is required for this workflow.

### Codex

```sh
codex plugin marketplace add abhiradar/open-thumbnail
```

Open the plugin directory, select the **Open Thumbnail** marketplace, and install the plugin. Pick **Thumbnail** from the skills list or type `$thumbnail` where supported. If you use a plugin upload dialog, follow the [ZIP instructions](#plugin-zip).

### Claude Code

```sh
claude plugin marketplace add abhiradar/open-thumbnail
claude plugin install open-thumbnail@open-thumbnail
```

Start a new session and try `/open-thumbnail:thumbnail` followed by your video idea. Use `/open-thumbnail:open-thumbnail` for Studio. To try the local checkout for a single session, run `claude --plugin-dir .` from its root.

### Antigravity

Extract the [plugin ZIP](#plugin-zip) into `.agents/plugins/open-thumbnail/` in your workspace. Check that `plugin.json` sits directly inside that folder. Reload the workspace, select **Open Thumbnail**, and describe your video.

### Plugin ZIP

For ChatGPT accounts with custom plugin uploads, choose **Add plugin** and upload `outputs/open-thumbnail.zip`. To build that archive from source, use Python 3.10 or newer.

```sh
git clone https://github.com/abhiradar/open-thumbnail.git
cd open-thumbnail
python scripts/package_plugin.py
```

The packager uses only the Python standard library. GitHub’s **Download ZIP** gives you the source code. Run the packaging command inside the extracted folder to get the smaller, uploadable plugin.

Using another agent that supports skills? Copy both directories under [skills](skills/) into the same skills folder. Keep them together so Thumbnail can find Studio’s design references.

## Try a prompt

> Create a YouTube thumbnail for my video titled “I Survived 30 Days in the Mountains”.

Or give it more direction.

> I turned a closet into a recording booth. Show the same mic surrounded by winter coats. Use exactly “SAME MIC?” in large letters. Keep my face out of it.

Attach a photo if you want your own likeness. For a recurring character, include a reference and specify what should stay the same.

| What you want | Shortcut | What you get |
| --- | --- | --- |
| Make a thumbnail | `/thumbnail` | One image |
| Test different ideas | `/thumbnail abc` | Three separate images with different concepts |
| Get feedback | `/thumbnail critique` | A prioritized list of fixes for your image |
| Plan a shoot or generation | `/thumbnail prompt` | Written prompts only |
| Edit a reference | `/thumbnail remix` | A variation that keeps the details you specify |
| Work with layers | `/thumbnail studio` or `/open-thumbnail` | Art direction, editable projects, and technical checks with local tools |

These shortcuts describe requests to the agent. Some hosts add a plugin prefix or hide slash commands. Selecting the skill and asking in plain language works too.

## Studio

[Thumbnail](skills/thumbnail/SKILL.md) is the quick path to an image. Choose [Studio](skills/open-thumbnail/SKILL.md) when you want to edit the composition, compare designs at phone size, or export layers. Without local tools, Studio can still provide creative direction and use the host’s image generator.

For local production, start in the [source checkout](#plugin-zip) with Python 3.10 or newer. Create and activate a virtual environment.

| Shell | Create | Activate |
| --- | --- | --- |
| Windows PowerShell | `py -m venv .venv` | `.\.venv\Scripts\Activate.ps1` |
| macOS or Linux | `python3 -m venv .venv` | `source .venv/bin/activate` |

```sh
python -m pip install .
open-thumbnail doctor
```

If the browser check fails, run `python -m playwright install chromium` and repeat `open-thumbnail doctor`. The bundled demo uses local artwork and needs no provider key.

```sh
open-thumbnail build examples/build.json -o outputs/first-run --layers
```

Open `outputs/first-run/export/comparison_sheet_blind.png`. Look at the smallest row first. Which design can you understand before reading the title? Then check `outputs/first-run/export/packaging.md` for the title pairings.

The [Studio walkthrough](examples/README.md) covers editing, six-layer PSD export, and custom designs. The [CLI reference](skills/open-thumbnail/cli.md) lists every command. Scores measure things like contrast, clutter, and overlap with the duration badge. They don’t predict click-through rate.

## Privacy and artwork

- Keep drafts, scripts, channel data, and exports in the ignored `outputs/` directory. Store API keys in environment variables.
- Only render HTML and assets you trust. Local HTML can reference files on your machine. Check exported projects and logs before sharing them.
- Your agent and any image provider you choose may process uploaded material. Stock searches and model downloads use the network. Check the source license and attribution requirements before publishing downloaded artwork.

## Contribute

Found a bad crop, an install issue, or a prompt that went sideways? [Open an issue](https://github.com/abhiradar/open-thumbnail/issues) with your host, what you tried, and what happened. Remove personal details and keys. For a visual issue, a small example you’re comfortable sharing helps.

For code changes, use the virtual environment above and run these checks from the repository root.

```sh
python -m pip install -e ".[dev]"
python -m pytest -q
python -m ruff check .
python scripts/package_plugin.py
```

For skill changes, also run the [routing checks](tests/routing.md) in a fresh agent session. The benchmark generates its own fixtures. Keep generated images and reports out of pull requests.

## License

The code and documentation use the [MIT License](LICENSE). The bundled fonts use the SIL Open Font License 1.1. See the notices for [Anton](src/open_thumbnail/templates/fonts/OFL-Anton.txt), [Barlow Condensed](src/open_thumbnail/templates/fonts/OFL-BarlowCondensed.txt), and [Inter](src/open_thumbnail/templates/fonts/OFL-Inter.txt). Third-party artwork keeps its original license.
