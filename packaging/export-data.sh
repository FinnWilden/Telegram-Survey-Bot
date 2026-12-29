#!/bin/sh
# Writes the files for the data analysis into the folder "analysis" next to this file.
# Start it at any time, also while the bot is running.
# Do you use another config file than config/config.yml? Then name it: ./export-data.sh /path/to/config.yml
CONFIG="${1:-config/config.yml}"
case "$CONFIG" in
  /*) ;;
  *) [ -n "$1" ] && CONFIG="$PWD/$CONFIG" ;;
esac
cd "$(dirname "$0")" || exit 1
./Survey-Bot "$CONFIG" --export analysis || exit 1
echo "The files are in the folder $PWD/analysis"
