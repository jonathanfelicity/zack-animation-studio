#!/usr/bin/env python3
"""ElevenLabs sound effects for a project. Dry run by default; see elevenlabs_media.py.

    uv run scripts/audio/elevenlabs_sfx.py --project <slug> [--only ID,…] [--force] [--check-account] [--confirm-cost]
"""
import sys

import elevenlabs_media

if __name__ == "__main__":
    sys.exit(elevenlabs_media.main("sfx"))
