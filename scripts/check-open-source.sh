#!/bin/sh
# Fails if a secret or a local-only file is tracked in this repository.
cd "$(git rev-parse --show-toplevel)" || exit 1
bad=0
if git ls-files | grep -qE '(^|/)\.env$|\.impeccable/|(^|/)CLAUDE\.local\.md$|(^|/)vana\.db$'; then
  echo "tracked .env, .impeccable, CLAUDE.local.md or a local database"; bad=1
fi
if git ls-files | grep -qE '\.(wav|mp3|mp4)$'; then
  echo "tracked audio or video file (check its licence before committing)"; bad=1
fi
exit $bad
