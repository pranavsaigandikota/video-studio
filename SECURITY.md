# Security

Please report security problems privately, with **Report a vulnerability** on the [Security page](https://github.com/pranavsaigandikota/video-studio/security), not in a public issue.

The app only listens on this computer (127.0.0.1) and refuses requests that other websites send through the browser. The setup downloads programs and models from their makers over HTTPS, at fixed versions, and compares every model file and program archive with a known checksum. A Hugging Face token is only sent to huggingface.co and is not saved.

Only the newest version gets fixes.
