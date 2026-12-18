# Repositories omvoid installs from, and their keys.
#
# The key for each has to be in place before xbps will take anything from that
# repository -- otherwise it asks whether to trust a fingerprint, and an
# unattended install has nobody to answer.
#
# Signing and publishing omvoid's own packages, for reference:
#   omvoid-pkg-build <name>...
#   omvoid-pkg-publish

source "$OMVOID_INSTALL/lib/sources.sh"

sudo mkdir -p /var/db/xbps/keys /etc/xbps.d

for conf in "${!XBPS_REPOS[@]}"; do
  keydir="${XBPS_REPO_KEYS[$conf]:-}"
  if [[ -n $keydir && -d ~/.local/share/omvoid/default/repokeyes/$keydir ]]; then
    sudo cp -R ~/.local/share/omvoid/default/repokeyes/"$keydir"/* /var/db/xbps/keys/
  else
    echo "omvoid-repo: no key directory for $conf — xbps will ask about its fingerprint"
  fi

  echo "repository=${XBPS_REPOS[$conf]}" | sudo tee "/etc/xbps.d/$conf.conf" >/dev/null
  echo "repository: $conf"
done

# Sync once for all subsequent steps. The ISO uses its local mirror and
# needs the remote repositories only after the installed system boots.
if [[ -z ${OMVOID_IN_CHROOT:-} ]]; then
  sudo xbps-install -S
else
  echo "repositories: configured, sync left for the installed system"
fi
