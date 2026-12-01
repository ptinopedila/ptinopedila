# Ptinopedila

[![Build images](https://github.com/ptinopedila/ptinopedila/actions/workflows/build.yml/badge.svg)](https://github.com/ptinopedila/ptinopedila/actions/workflows/build.yml)

> [!WARNING]
> Ptinopedila is an experimental personal project, not an official Fedora,
> Universal Blue, or Bluefin image. Keep a working rollback deployment and test
> it in a virtual machine before relying on it.

The project provides a streamlined workstation for economists and data
scientists, with an emphasis on reproducible academic workflows.

## Images

### Classic

Choose the signed production image for your hardware.
Both variants follow Bluefin's `stable` stream.

| Image | Intended hardware |
|---|---|
| `ghcr.io/ptinopedila/ptinopedila-classic:latest` | Systems using standard Bluefin Classic, including Intel and AMD graphics |
| `ghcr.io/ptinopedila/ptinopedila-classic-nvidia:latest` | Systems using Bluefin Classic with NVIDIA open kernel modules |

The daily 04:00 Athens build is currently paused.
These builds replace the retired daily Home and Home NVIDIA builds.
Homebrew and Flatpak applications update separately on the installed system.

## Documentation

This project is based on [Universal Blue](https://universal-blue.org/) and
[Bluefin](https://projectbluefin.io/). It aims to remain close to upstream
while documenting Ptinopedila-specific changes.

For economics-specific tools and programs, open an issue in this repository.

For upstream concepts and administration, see the
[Universal Blue website](https://universal-blue.org/) and
[Bluefin documentation](https://docs.projectbluefin.io/).

Ptinopedila-specific guides:

- [Install and manage applications](docs/install-applications.md)
- [Use Homebrew fonts across accounts](docs/fonts.md)
- [Set up and remove Virtual Machine Manager](docs/virtualization.md)
- [Run CUDA containers on Ptinopedila NVIDIA](docs/cuda-containers.md)
- [Choose a tmux session when connecting over SSH](docs/ssh-tmux-sessions.md)
- [Install dotfiles](docs/install-dotfiles.md)
- [Install Conda](docs/install-conda.md)
- [Install Dynare for Octave](docs/install-dynare.md)
- [Install R and Quarto for VS Code](docs/install-r-vscode.md)
- [Install RStudio and Positron in an R workbench](docs/install-r-workbench.md)
- [Install Julia](docs/install-julia.md)
- [Install LanguageTool](docs/install-languagetool.md)
- [Look up words from Raffi](docs/use-word-lookup.md)
- [Configure LaTeX projects](docs/configure-latex.md)
- [Use a Ptinopedila PC as a Tailscale exit node](docs/use-tailscale-exit-node.md)
- [Manage login lockouts](docs/manage-faillock.md)
- [Use and customize Zsh](docs/zsh.md)

## Installation

> [!IMPORTANT]
> Switching to Ptinopedila changes the system-wide Flatpak configuration.
> Bluefin removes the Fedora Flatpak remote and configures Flathub.
> Ptinopedila installs its default applications through `flatpak preinstall`.

<details>
<summary>How Ptinopedila manages Flatpaks</summary>

Bluefin's `flatpak-preinstall.service` runs on each boot. It reads
Ptinopedila's [main defaults](files/shared/usr/share/flatpak/preinstall.d/ptinopedila.preinstall)
and [home variant defaults](files/home/usr/share/flatpak/preinstall.d/ptinopedila-home.preinstall),
then installs missing applications from Flathub. For an application installed by
this service, Flatpak remembers if you uninstall it and does not reinstall it.

When Ptinopedila removes an application from its default list, Flatpak may
also remove an application that it preinstalled. Applications previously
installed by BlueBuild are not automatically adopted into Flatpak's
preinstalled set. For those applications, uninstalling alone may not opt out;
add a local `Install=false` override first. See the
[application guide](docs/install-applications.md#customize-preinstalled-flatpaks).
Inspect any existing system Flatpaks before switching because Bluefin removes
the Fedora remote that may provide some of them:

```sh
flatpak list --system --app --columns=application,origin
```

To check the service after switching, run:

```sh
systemctl status flatpak-preinstall.service
```

See the [Flatpak preinstall documentation](https://docs.flatpak.org/en/latest/flatpak-command-reference.html#flatpak-preinstall)
for the application-list and opt-out behavior.

</details>

### Switch to Classic

The commands below use the standard Classic image.
For NVIDIA open kernel modules, use `ptinopedila-classic-nvidia` in place of
`ptinopedila-classic` in each image reference.
If you are migrating a retired Ptinopedila Home deployment, see the
[Home bridge staging script](bridge/stage-from-home.sh) for its supported starting deployment.

If your current system already requires the [Ptinopedila signing key](cosign.pub)
for your chosen production image, go directly to the signature-enforced switch below.
Otherwise, the first switch relies on the registry to deliver the image and its signing policy.

```sh
sudo bootc switch ghcr.io/ptinopedila/ptinopedila-classic:latest
sudo systemctl reboot
```

Once booted into Classic, stage the image with signature verification enabled.
Reboot after the switch succeeds.

```sh
sudo bootc switch --enforce-container-sigpolicy ghcr.io/ptinopedila/ptinopedila-classic:latest
sudo systemctl reboot
```

<details>
<summary>rpm-ostree compatibility commands</summary>

BlueBuild also documents the older `rpm-ostree` syntax for systems where
`bootc switch` is not available:

```sh
sudo rpm-ostree rebase \
    ostree-unverified-registry:ghcr.io/ptinopedila/ptinopedila-classic:latest
sudo systemctl reboot
```

After booting the image:

```sh
sudo rpm-ostree rebase \
    ostree-image-signed:docker://ghcr.io/ptinopedila/ptinopedila-classic:latest
sudo systemctl reboot
```

</details>

### Image tags

- `latest` points to the newest successful Ptinopedila build.
- A Fedora-major tag such as `45` follows Ptinopedila builds for that Fedora
  release without crossing into the next major release.
- Date tags such as `20261201` and `20261201-45` select a particular build.
- An image digest provides the strongest immutable pin.

The recipes consume Bluefin's moving `stable` stream. Consequently,
Ptinopedila's `latest` tag can move to a new Fedora major release when Bluefin
promotes it to `stable`; `latest` is not a Fedora-major pin. Available tags can
be inspected with:

```sh
skopeo list-tags docker://ghcr.io/ptinopedila/ptinopedila-classic
```
