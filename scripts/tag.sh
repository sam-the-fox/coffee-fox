#!/usr/bin/env bash
set -exuo pipefail

# use the GNU versions of sed/grep even on macos
command -v gsed && sed=gsed || sed=sed
command -v ggrep && grep=ggrep || grep=grep

# get the new version and the current one
version=$@
current_version=$($grep '__version__ = "\(.*\)"' coffee/__init__.py | $sed 's/__version__ = \"\(.*\)\"/\1/')

# check if there's any staged files
git diff --cached --quiet && has_staged=0 || has_staged=$?
if [[ $has_staged -ne 0 ]]; then
    echo "There are staged but uncommitted files, this script needs a clean staging area."
    exit 1
fi

if [ "$version" = "$current_version" ]; then
    echo "Current version '$current_version' is the same as new version '$version', aborting."
    exit 1
fi

$sed -i 's/\(__version__ = \"\).*\(\"\)/\1'$version'\2/' coffee/__init__.py
git add coffee/__init__.py
git commit -m "tag: v$version"
git tag v$version
