# Security policy

Open Thumbnail is an experimental side project provided as is. There are no actively supported release lines, scheduled patches, or guaranteed response times.

## Report a vulnerability

1. Open the repository’s [Security tab](https://github.com/abhiradar/open-thumbnail/security). If **Report a vulnerability** is available, use it to file a private report.
2. If that option is missing, [open a blank issue](https://github.com/abhiradar/open-thumbnail/issues/new) titled **Private security contact requested**. Ask how to share a report privately. Leave out the affected component, reproduction steps, and sensitive details until you have a private channel.
3. In the private report, include the affected commit or version, operating system, impact, and a minimal reproduction using synthetic data. Remove real tokens, private images, and personal paths.

Keep vulnerability details out of public pull requests, comments, screenshots, and logs. If a key was exposed, revoke or rotate it with the provider before sharing a redacted report.

## Working with local and remote data

- Inspect plugin instructions and code before allowing your agent to run local commands.
- Render only trusted HTML and assets. HTML can reference local files. Review exported HTML, layers, and bundled assets before sharing them.
- Keep keys in environment variables and drafts in `outputs/`. Git ignores that folder, but any files you attach or upload can still leave your machine.
- Your agent or chosen image provider may process prompts, images, and reference material. Stock searches transmit search terms. Optional model downloads use the network.
- Review scripts, channel profiles, source paths, and diagnostic logs for identifying details before posting them.
