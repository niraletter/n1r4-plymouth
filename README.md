# N1R4 Plymouth Theme

**Catppuccin Mocha typewriter Plymouth splash with per-boot synced desktop wallpapers.**

<p align="center">
  <img src="assets/variant-1.png" alt="N1R4 Boot — Variant 1" width="720">
</p>

Each cold boot selects one variant from `/proc/sys/kernel/random/boot_id` (`0x<first2hex> % N`). Plymouth and your desktop wallpaper resolve the same index, handing off seamlessly from boot to desktop without rebuilding initramfs between reboots.

## Variants

| Variant 1 | Variant 2 | Variant 3 |
| :---: | :---: | :---: |
| ![Variant 1](assets/variant-1.png) | ![Variant 2](assets/variant-2.png) | ![Variant 3](assets/variant-3.png) |

## Install

```sh
git clone https://github.com/niraletter/n1r4-plymouth.git
cd n1r4-plymouth
sudo ./install.sh
```

Supports **Fedora / RHEL / openSUSE** (`dracut` + automatic Limine ESP sync), **Arch** (`mkinitcpio` / `dracut`), and **Debian / Ubuntu** (`initramfs-tools`).
Wallpaper sync auto-detects `noctalia`, `awww`, `swww`, `hyprpaper`, `swaybg`, and `gsettings`.

### Flags

```sh
./scripts/build.py --wall-size 2560x1440 --cell-w 20 --cell-h 40
sudo ./install.sh --skip-build     # use pre-built assets
sudo ./install.sh --system-only    # Plymouth + initramfs only
./install.sh --user-only           # wallpaper sync only
```

## Customize

Add, edit, or remove `.txt` wordmarks in `variants/` and re-run `sudo ./install.sh`. Variant count is detected automatically.

## Architecture

- **Sprite composition:** Splits each wordmark into per-letter RGBA PNGs (`~16 KiB` total in initramfs; only the selected variant is decoded at boot).
- **Zero build dependencies:** `scripts/build.py` uses only the Python 3 standard library.
- **Seamless handoff:** Uses `plymouth quit --retain-splash` so the final frame stays on screen until your compositor takes over. On **Niri**, set `layout { background-color "#1e1e2e" }` and `overview { backdrop-color "#1e1e2e" }` in `~/.config/niri/config.kdl` to prevent Niri's default gray startup frame.
- **Full Plymouth support:** Catppuccin Mocha LUKS password prompt, offline-update progress bar, and cursor-free shutdown/reboot.

## Uninstall

```sh
sudo ./uninstall.sh [fallback-theme]   # defaults to 'bgrt' (e.g. sudo ./uninstall.sh noctalia)
```

## License

Distributed under the [MIT License](LICENSE). See `LICENSE` for details.
