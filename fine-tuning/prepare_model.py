"""Download the pinned public Qwen base before starting offline experiments."""
import argparse
from pathlib import Path

from android_slm.layout import BASE_REPO, BASE_REVISION, DEFAULT_BASE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_BASE)
    args = parser.parse_args()

    from huggingface_hub import snapshot_download

    snapshot_download(
        BASE_REPO, revision=BASE_REVISION, local_dir=args.output,
        allow_patterns=["*.json", "*.safetensors", "*.txt", "*.model", "*.jinja", "LICENSE"],
    )
    print(args.output.resolve())


if __name__ == "__main__":
    main()
