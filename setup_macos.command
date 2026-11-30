#!/bin/bash
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is not installed. Download the official macOS Python installer in a browser, then run this file again."
  read -r -p "Press Return to close..."
  exit 1
fi
python3 hashtag_top_posts.py
read -r -p "Press Return to close..."
