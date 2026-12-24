#!/usr/bin/env bash
# Copies a published release of PerfecSys/fluxa-code to PerfecSys/PerfecSys_FC_Releases, the same files:
# the release workflow's publish-public-release job.
#
#   GH_TOKEN=<reads this repository> PUBLIC_TOKEN=<writes to the public one> scripts/publish_public_release.sh v1.2.3
#
# Refused unless the tag is of main and of pyproject's version, and each file has the release's SHA-256
# and GitHub's attestation that release.yml built it from that tag. A release there is never replaced.
set -euo pipefail
cd "$(dirname "$0")/.."

SOURCE=PerfecSys/fluxa-code
PUBLIC=PerfecSys/PerfecSys_FC_Releases
TAG="${1:?the tag, as v1.2.3}"
fail() { echo "::error::$*"; exit 1; }
public() { GH_TOKEN="$PUBLIC_TOKEN" gh "$@"; }

[ -n "${GH_TOKEN:-}" ] || fail "GH_TOKEN is missing"
[ -n "${PUBLIC_TOKEN:-}" ] || fail "FC_RELEASES_TOKEN is missing from the public-release environment"
[[ "$TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || fail "$TAG is not a stable version's tag (v1.2.3)"
version="${TAG#v}"
[ "$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)" = "$version" ] || fail "the tag $TAG doesn't match pyproject's version"
commit="$(git rev-parse --verify "refs/tags/$TAG^{commit}")"
[ "$(git rev-parse HEAD)" = "$commit" ] || fail "this is not $TAG's code"
git merge-base --is-ancestor "$commit" origin/main || fail "$TAG is not a commit of main"

out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
[ "$(gh release view "$TAG" --repo "$SOURCE" --json isDraft,isPrerelease --jq '.isDraft or .isPrerelease')" = false ] \
  || fail "$TAG is a draft or a pre-release on $SOURCE"
gh release view "$TAG" --repo "$SOURCE" --json body --jq .body > "$out/notes.md"
mkdir "$out/files"
gh release download "$TAG" --repo "$SOURCE" --dir "$out/files"

built=(FluxaCode-Setup.exe "FluxaCode-Setup-$version.exe" fluxa-code-linux.tar.gz install.sh)
expected="$(printf '%s\n' "${built[@]}" SHA256SUMS.txt | LC_ALL=C sort)"
found="$(cd "$out/files" && printf '%s\n' * | LC_ALL=C sort)"
[ "$found" = "$expected" ] || fail "the release doesn't have exactly the files of a version: $(echo $found)"
[ "$(awk '{print $2}' "$out/files/SHA256SUMS.txt" | tr -d '*' | LC_ALL=C sort)" = "$(printf '%s\n' "${built[@]}" | LC_ALL=C sort)" ] \
  || fail "SHA256SUMS.txt doesn't list exactly the version's files"
(cd "$out/files" && sha256sum --check --strict SHA256SUMS.txt) || fail "a file is not the one in SHA256SUMS.txt"
for file in "${built[@]}"; do
  gh attestation verify "$out/files/$file" --repo "$SOURCE" --signer-workflow "$SOURCE/.github/workflows/release.yml" \
    --source-ref "refs/tags/$TAG" --source-digest "$commit" --deny-self-hosted-runners > /dev/null \
    || fail "$file has no attestation of $TAG's build"
done

# the list has the drafts too: one left by a run that stopped halfway is looked at by a person
there="$(public api "repos/$PUBLIC/releases" --paginate --jq '.[].tag_name')" || fail "$PUBLIC doesn't answer: is the token still good?"
new="FluxaCode-$TAG"
! grep -Fxq "$new" <<< "$there" || fail "$new is already on $PUBLIC: a release is never replaced"
newest="$( { sed -n 's/^FluxaCode-v//p' <<< "$there"; echo "$version"; } | sort -V | tail -1)"
latest=false
[ "$newest" != "$version" ] || latest=true

public release create "$new" --repo "$PUBLIC" --title "Fluxa Code $version" --notes-file "$out/notes.md" \
  --latest="$latest" "${built[@]/#/$out/files/}" "$out/files/SHA256SUMS.txt"
echo "Published: https://github.com/$PUBLIC/releases/tag/$new"
