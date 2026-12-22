#!/bin/sh
# deploy/import-model.sh lists the installed models in /models/search-models.ini.
preset=/models/search-models.ini
if [ ! -f "$preset" ]; then
  preset=/tmp/none.ini
  echo "version = 1" >"$preset"
fi
exec /opt/llama/bin/llama-server --models-preset "$preset" --host 0.0.0.0 --port 8080 --no-ui --offline
