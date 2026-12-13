# Security

Process only trusted local files using a maintained FFmpeg build. Do not run the utility as administrator or as a public upload service. FFmpeg is installed separately; no binary is bundled. Do not post private files, secrets or sensitive security reports in public issues. A dedicated private vulnerability reporting channel has not yet been configured.

Production jobs are trusted code. Renderer scripts, HTML, JavaScript and installed plugins can execute with your user permissions and may access the network. Inspect them first. Run trusted projects in isolation with a maintained browser and local assets. Some renderers may fall back to unsandboxed Chromium on restricted hosts. Do not accept third-party jobs, models or browser projects as uploads.
