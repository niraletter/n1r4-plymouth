# N1R4 Plymouth theme

Lightweight Catppuccin Mocha typewriter boot splash (Plymouth) + matching desktop wallpaper sync.

On every fresh boot, the kernel's `/proc/sys/kernel/random/boot_id` deterministically selects one variant from `variants/` (`0x<first2hex> % N`). Both Plymouth and your desktop wallpaper use the same formula, so the boot animation transitions into the exact same logo on your desktop — with zero initramfs rebuilds between reboots.

## How It Works

- **Sprite composition (Plymouth `script` plugin):** Splits each ASCII block wordmark into per-letter 8-bit indexed PNG sprites (`~17 KiB` total for 3 variants; only the active variant's `~5.5 KiB` is decoded at boot).
- **Synced wallpaper:** A user systemd oneshot sets the matching lossless `#1E1E2E` wallpaper on login (`noctalia`, `swww`, `awww`, `hyprpaper`, `swaybg`, or `gsettings`).
- **Zero dependencies to build:** `scripts/build.py` uses only the Python 3 standard library.

## Quick Start

```sh
git clone https://github.com/niraletter/n1r4-boot.git
cd n1r4-boot
sudo ./install.sh
```

Reboot to see it live.

### Options

```sh
# Custom wallpaper resolution or Plymouth cell scale
./scripts/build.py --wall-size 2560x1440 --cell-w 20 --cell-h 40
sudo ./install.sh --skip-build

# Install only the user wallpaper sync (no root required)
./install.sh --user-only

# Install only the Plymouth theme + initramfs hook
sudo ./install.sh --system-only
```

## Distro Support

| Distro / Initramfs | What `install.sh` Does |
|---|---|
| **Fedora / RHEL / openSUSE (`dracut`)** | Installs `plymouth-plugin-script`, adds `51n1r4-variant` dracut module, runs `plymouth-set-default-theme -R n1r4`, and syncs Limine ESP if `/etc/kernel/install.d/99-limine-sync.install` exists |
| **Arch Linux (`mkinitcpio` / `dracut`)** | Installs `plymouth` if missing; for `mkinitcpio`, installs `n1r4-variant` hooks under `/etc/initcpio/` and rebuilds via `mkinitcpio -P` (add `n1r4-variant` after `plymouth` in `HOOKS`) |
| **Debian / Ubuntu (`initramfs-tools`)** | Installs Plymouth theme and rebuilds via `update-initramfs -u` |

## Customizing Variants

Drop or edit `.txt` block-art files in `variants/` (each glyph separated by at least one blank column) and re-run:

```sh
sudo ./install.sh
```

The variant count is detected automatically everywhere.

## Uninstall

```sh
sudo ./uninstall.sh              # defaults fallback theme to 'bgrt' (or pass a theme name)
sudo ./uninstall.sh noctalia     # example: restore 'noctalia'
```

## Layout

```text
variants/       ASCII block wordmarks (01.txt .. NN.txt)
scripts/        Zero-dep PNG/script builder, boot_id picker, wallpaper sync
systemd/        Boot/shutdown Plymouth unit + user login wallpaper sync unit
initramfs/      dracut and mkinitcpio hooks
install.sh      Build + install (system + user)
uninstall.sh    Full rollback
```

## License

[MIT](LICENSE)
