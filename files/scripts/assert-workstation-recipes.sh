#!/usr/bin/env bash
# Inspect recipe definitions in the finished image without running them.
set -euo pipefail

entry=${1:-/usr/share/ublue-os/just/00-entry.just}

assert_recipe_line() {
    local recipe=$1 expected=$2 definition
    definition=$(just --justfile "$entry" --show "$recipe")
    if ! grep -Fxq -- "$expected" <<< "$definition"; then
        printf 'Unexpected definition for %s. Expected line:\n%s\nActual definition:\n%s\n' \
            "$recipe" "$expected" "$definition" >&2
        return 1
    fi
}

assert_recipe_line devmode '    @/usr/libexec/ptinopedila/developer-tools'
assert_recipe_line toggle-devmode 'toggle-devmode: devmode'
assert_recipe_line setup-vms '    /usr/libexec/ptinopedila/manage-vm-flatpaks setup'
assert_recipe_line toggle-vms '    /usr/libexec/ptinopedila/manage-vm-flatpaks toggle'
