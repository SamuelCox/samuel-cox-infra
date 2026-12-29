#!/usr/bin/env bash
set -euo pipefail

cd /srv/website
key=/home/website-publisher/.ssh/deploy_key
[[ -s "$key" ]] || exit 0

export GIT_SSH_COMMAND="ssh -i $key -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/etc/ssh/ssh_known_hosts.d/website-github"
if [[ ! -d repository ]]; then
    git init --bare repository
    chmod 0700 repository
fi
git --git-dir=repository fetch --depth=1 --no-tags \
    git@github.com:SamuelCox/samuel-cox-website-deploy.git refs/heads/main
revision=$(git --git-dir=repository rev-parse FETCH_HEAD)
if [[ $(readlink current || true) == "release-$revision" ]]; then
    exit 0
fi

previous=$(readlink current || true)
staging=$(mktemp -d)
trap 'rm -rf -- "$staging"; rm -f -- current.next' EXIT
git --git-dir=repository archive "$revision:public" | tar -xf - -C "$staging"
if [[ -n $(find "$staging" -type l -print -quit) || ! -s "$staging/index.html" ]]; then
    echo "Website build must contain index.html and no symbolic links." >&2
    exit 1
fi
chmod 0755 "$staging"
release="release-$revision"
rm -rf -- "$release"
mv -- "$staging" "$release"
ln -sfnT -- "$release" current.next
mv -Tf -- current.next current
echo "Published website revision $revision"
if [[ "$previous" =~ ^release-[0-9a-f]{40}$ ]]; then
    rm -rf -- "$previous"
fi
