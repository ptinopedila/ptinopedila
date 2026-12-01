#!/usr/bin/env bash
set -euo pipefail
case ${1:-} in classic|classic-nvidia|utah) ;; *) echo "Usage: $0 classic|classic-nvidia|utah" >&2; exit 2 ;; esac
cd "$(dirname "$0")/.."
image="localhost/ptinopedila-testing-$1:latest"
options=(--rm --pull=never --network=none)
if [[ -n ${TRIAL_CGROUP_PARENT:-} ]]; then
    options+=(--cgroup-parent="$TRIAL_CGROUP_PARENT")
fi
podman run "${options[@]}" --entrypoint bootc "$image" container lint
podman run "${options[@]}" --user 1000:1000 --tmpfs /tmp:rw,mode=1777 \
    --security-opt label=disable --volume "$PWD:/src:ro" --entrypoint bash \
    "$image" /src/files/trials/check-regressions.sh /src
podman run "${options[@]}" --security-opt label=disable --volume "$PWD:/src:ro" \
    --entrypoint bash "$image" -euc '
    XDG_CACHE_HOME=/tmp XDG_CONFIG_HOME=$(mktemp -d) GSETTINGS_BACKEND=dconf \
        /usr/bin/python3 /src/tests/desktop-menu.py "${1%-nvidia}"
    bash /src/tests/desktop-branding.sh
    bash /src/tests/brew-fonts-install-root.sh
    systemd-tmpfiles --create /usr/lib/tmpfiles.d/ptinopedila-brew-fonts.conf
    test "$(stat -c "%a:%u" /usr/local/share/fonts/homebrew)" = 755:1000
    grep -Fxq HOMEBREW_CASK_OPTS=--fontdir=/usr/local/share/fonts/homebrew /etc/homebrew/brew.env
    # Carlito arrives at login. Fontconfig must already know the Calibri substitute.
    fc-pattern --config --format="%{family}" Calibri | tr "," "\n" | grep -Fxq Carlito
    cmp /usr/lib/pki/containers/ptinopedila.pub /src/cosign.pub
    cmp /etc/containers/registries.d/ptinopedila-testing.yaml /src/files/trials/testing-registries.yaml
    jq -e --arg name "ptinopedila-testing-$1" '\''.["image-name"] == $name'\'' /usr/share/ublue-os/image-info.json >/dev/null
    if [[ $1 == classic-nvidia ]]; then
        bash /src/files/scripts/assert-inherited-nvidia-container-toolkit.sh
        command -v nvidia-smi >/dev/null
        for kernel in /usr/lib/modules/*/vmlinuz; do
            test -f "$kernel"
            version=$(basename "$(dirname "$kernel")")
            modinfo -k "$version" nvidia >/dev/null
        done
    fi
    for base in classic classic-nvidia utah; do
        jq -e --arg ref "ghcr.io/ptinopedila/ptinopedila-testing-$base" \
            '\''.transports.docker[$ref] == [{type:"sigstoreSigned",keyPath:"/usr/lib/pki/containers/ptinopedila.pub",signedIdentity:{type:"matchRepository"}}]'\'' \
            /etc/containers/policy.json >/dev/null
    done' bash "$1"

case "$1" in
    classic|classic-nvidia)
        podman run "${options[@]}" -i --user 1000:1000 --tmpfs /tmp:rw,mode=1777 \
            --entrypoint bash "$image" -s < tests/ujust-tab-completion.sh ;;
    utah)
        podman run "${options[@]}" --user 1000:1000 --tmpfs /tmp:rw,mode=1777 \
            --security-opt label=disable --volume "$PWD:/src:ro" --entrypoint bash "$image" \
            /src/tests/ujust-zsh-completion.sh /usr/share/zsh/site-functions/_ujust ;;
esac
