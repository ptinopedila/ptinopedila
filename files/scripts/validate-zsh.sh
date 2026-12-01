#!/usr/bin/env bash

set -euo pipefail

for config in /etc/zshenv /etc/zprofile /etc/zshrc; do
    zsh -n "$config"
done
