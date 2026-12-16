# Validate a vertical short before delivery

This example is intended for independent creators delivering a 1080 × 1920, 30 fps, H.264/AAC short. The audio bounds are an example internal delivery contract, not a platform requirement. Adjust them for your client or platform.

## Run on an actual export

Install SIGO from the repository according to the README. Put a locally exported, trusted MP4 named `export.mp4` in the working directory. Ensure `build` exists and `build/vertical-delivery-review.json` does not already exist. From the repository root run:

```sh
python -m sigo_production examples/vertical-delivery.json
```

Alternatively run the equivalent standalone check:

```sh
sigo export.mp4 --width 1080 --height 1920 --fps 30 --video-codec h264 --pixel-format yuv420p --audio-codec aac --sample-rate 48000 --channels 2 --min-lufs -16 --max-lufs -12 --max-true-peak -1
```

Exit 0 indicates that the supplied requirements pass; 1 indicates a delivery mismatch; 2 indicates a processing or input error. Check the JSON report for individual requirement results. Correct the source export in your editing software and rerun with a fresh output path. SIGO does not establish subjective quality or constant-frame-rate compliance.

## Share reproducible feedback

If you choose to report a real workflow result, include the SIGO version or commit, operating system, FFmpeg version, anonymized export requirements, individual pass/fail outcomes, and any corrective action. Remove local paths and private media metadata before sharing; do not upload client media without permission. A synthetic fixture is a test, not evidence of external adoption.

This is a proposed reusable workflow. No external users or completed production runs are claimed by this example.
