#!/usr/bin/env bash
set -euo pipefail

readonly source_dir=/tmp/files/bonedigger
install -D -m 0755 "$source_dir/bonedigger-report.upstream" /usr/libexec/bonedigger-report
if [[ ! -x /usr/libexec/ublue-image-repo ]]; then
    install -D -m 0755 "$source_dir/ublue-image-repo.upstream" /usr/libexec/ublue-image-repo
fi
install -D -m 0644 "$source_dir/UPSTREAM-LICENSE" /usr/share/licenses/ptinopedila-bonedigger/LICENSE
