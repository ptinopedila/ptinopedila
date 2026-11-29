#!/usr/bin/env bash
# Exercise the installed tmpfiles rule in an empty Atomic target as root.
set -euo pipefail

target=$(mktemp -d)
trap 'rm -rf -- "$target"' EXIT
rule=/usr/lib/tmpfiles.d/ptinopedila-brew-fonts.conf
install -D -m 0644 "$rule" "$target$rule"
install -d "$target/etc" "$target/var/usrlocal"
cp /etc/passwd /etc/group "$target/etc/"
ln -s ../var/usrlocal "$target/usr/local"

# Anaconda runs a prefix-limited pass before the first boot.
fonts="$target/usr/local/share/fonts/homebrew"
systemd-tmpfiles --root="$target" --create --boot --prefix=/var/usrlocal
test "$(stat -c '%a:%u:%g' "$fonts")" = 755:1000:0

# An existing shared parent can have an administrator-selected mode.
chmod 0711 "$target/var/usrlocal/share"
systemd-tmpfiles --root="$target" --create --boot
test "$(stat -c %a "$target/var/usrlocal/share")" = 711
test "$fonts" -ef "$target/var/usrlocal/share/fonts/homebrew"
test "$(stat -c '%a:%u:%g' "$fonts")" = 755:1000:0
