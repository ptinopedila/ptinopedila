#!/usr/bin/env bash
# Exercise the installed completion without loading a user's dotfiles.
set -euo pipefail
test_home=$(mktemp -d)
trap 'rm -rf -- "$test_home"' EXIT
export HOME=$test_home ZDOTDIR=$test_home TERM=dumb
cd "$test_home"

cat > setup.zsh <<'ZSH'
bindkey -e
autoload -Uz compinit
compinit -D -i
capture_line() {
    print -r -- "$BUFFER" > "$HOME/completed-line"
    exit
}
zle -N capture_line
bindkey '^G' capture_line
PROMPT='ready-for-tab> '
RPROMPT=''
ZSH

# Wait for the prompt so Tab reaches Zsh's line editor. Ctrl-G records the
# buffer and exits without submitting the recipe.
if ! timeout 20s zsh -f <<'ZSH'
zmodload zsh/zpty || exit 1
zpty shell zsh -f -i || exit 1
zpty -w shell 'source "$HOME/setup.zsh"' || exit 1
zpty -r shell prompt '*ready-for-tab> ' || exit 1
zpty -w -n shell $'ujust install-r-wor\t\x07' || exit 1
while zpty -r shell output; do :; done
ZSH
then
    echo 'The interactive Zsh completion test did not finish.' >&2
    exit 1
fi

if [[ ! -f completed-line ]]; then
    echo 'Zsh exited without recording the completed command.' >&2
    exit 1
fi
line=$(<completed-line)
if [[ ${line% } != 'ujust install-r-workbench' ]]; then
    printf 'Tab should complete ujust install-r-workbench, got %q\n' "$line" >&2
    exit 1
fi
echo 'Tab completed ujust install-r-workbench.'
