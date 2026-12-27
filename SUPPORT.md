# Troubleshooting

Open Thumbnail is shared as is. There is no dedicated support service or response schedule. Start with the [installation guide](README.md#install).

| Symptom | What to check |
| --- | --- |
| The plugin is missing | Check that you installed the plugin after adding the marketplace. Reload the host or start a fresh session. In Antigravity, run `agy plugin list` if the CLI is available. |
| Only one skill appears | Install both skill folders together. Studio uses the internal name `open-thumbnail`. Some hosts show that name in their picker. |
| A slash command does nothing | Pick Thumbnail and describe your request in plain language. In Claude Code, try `/open-thumbnail:thumbnail`. |
| The upload dialog rejects my ZIP | Build the [plugin ZIP](README.md#plugin-zip) and select `outputs/open-thumbnail.zip`. GitHub’s source ZIP has a different directory layout. |
| The agent gives me a prompt instead of an image | Check whether the current agent session has image generation and available capacity. If the provider reports a temporary outage, retry later. |
| The thumbnail is flat and I wanted layers | Ask for Studio and set up the [local tools](README.md#studio). The PSD contains raster layers. Edit live text in the project HTML. |
| Studio cannot find the CLI | Activate the environment where you installed it. Run `open-thumbnail doctor` from the same environment as the agent. |
| The browser check fails | Run `python -m playwright install chromium` in the active environment, then repeat `open-thumbnail doctor`. |
| A build produced files but exited with code 1 | Inspect the lint and audit reports in the output directory. A failed design check can leave files for review. Use a fresh directory when rebuilding. |

## Still stuck?

Search the [issue tracker](https://github.com/abhiradar/open-thumbnail/issues). If you can reproduce a bug, [file a report](https://github.com/abhiradar/open-thumbnail/issues/new/choose) with your host, version, and a minimal example. Remove private data first. For a possible vulnerability, follow [SECURITY.md](SECURITY.md).
