#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_PLYMOUTH="$ROOT_DIR/build/plymouth"
BUILD_WALLS="$ROOT_DIR/build/wallpapers"
THEME_DEST="/usr/share/plymouth/themes/n1r4"

DO_SYSTEM=1
DO_USER=1
SKIP_BUILD=0

for arg in "$@"; do
  case "$arg" in
    --system-only) DO_USER=0 ;;
    --user-only)   DO_SYSTEM=0 ;;
    --skip-build)  SKIP_BUILD=1 ;;
    -h|--help)
      echo "Usage: [sudo] $0 [--system-only | --user-only] [--skip-build]"
      exit 0
      ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

# Resolve target user when invoked under sudo
TARGET_USER="${SUDO_USER:-$USER}"
TARGET_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"

run_as_user() {
  if [[ $EUID -eq 0 && -n "${SUDO_USER:-}" ]]; then
    sudo -u "$SUDO_USER" "$@"
  else
    "$@"
  fi
}

if (( SKIP_BUILD == 0 )); then
  echo "==> Building Plymouth sprites and wallpapers..."
  run_as_user python3 "$ROOT_DIR/scripts/build.py"
fi

install_system() {
  if [[ $EUID -ne 0 ]]; then
    echo "System install requires root. Run: sudo $0 (or $0 --user-only)" >&2
    exit 1
  fi

  # Ensure Plymouth script plugin is installed
  if [[ ! -f /usr/lib64/plymouth/script.so && ! -f /usr/lib/plymouth/script.so && ! -f /usr/lib/x86_64-linux-gnu/plymouth/script.so ]]; then
    echo "==> Installing Plymouth script plugin..."
    if command -v dnf >/dev/null 2>&1; then
      dnf install -y plymouth-plugin-script
    elif command -v pacman >/dev/null 2>&1; then
      pacman -S --needed --noconfirm plymouth
    elif command -v apt-get >/dev/null 2>&1; then
      apt-get update && apt-get install -y plymouth plymouth-themes
    elif command -v zypper >/dev/null 2>&1; then
      zypper --non-interactive install plymouth-plugin-script
    else
      echo "Install plymouth-plugin-script manually for your distro." >&2
      exit 1
    fi
  fi

  echo "==> Installing Plymouth theme to $THEME_DEST..."
  rm -rf "$THEME_DEST"
  mkdir -p "$THEME_DEST"
  cp -a "$BUILD_PLYMOUTH/." "$THEME_DEST/"
  chmod 644 "$THEME_DEST"/*

  # Wait for native KMS driver instead of flickering simpledrm -> GPU mid-animation
  mkdir -p /etc/plymouth
  touch /etc/plymouth/plymouthd.conf
  grep -q '^\[Daemon\]' /etc/plymouth/plymouthd.conf || printf '[Daemon]\n' >> /etc/plymouth/plymouthd.conf
  if grep -q '^UseSimpledrmNoLuks=' /etc/plymouth/plymouthd.conf; then
    sed -i 's/^UseSimpledrmNoLuks=.*/UseSimpledrmNoLuks=0/' /etc/plymouth/plymouthd.conf
  else
    sed -i '/^\[Daemon\]/a UseSimpledrmNoLuks=0' /etc/plymouth/plymouthd.conf
  fi

  echo "==> Installing boot_id variant picker..."
  install -Dm755 "$ROOT_DIR/scripts/n1r4-pick-variant" /usr/libexec/n1r4-pick-variant
  install -Dm644 "$ROOT_DIR/systemd/plymouth-n1r4-variant.service" /etc/systemd/system/plymouth-n1r4-variant.service
  # Ensure shutdown/reboot/halt always receive this boot's exact boot_id variant
  for unit in plymouth-reboot.service plymouth-poweroff.service plymouth-halt.service; do
    mkdir -p "/etc/systemd/system/${unit}.d"
    printf '[Service]\nExecStartPost=-/usr/libexec/n1r4-pick-variant\n' \
      > "/etc/systemd/system/${unit}.d/n1r4-variant.conf"
  done
  # Retain final Plymouth frame on framebuffer until display manager / compositor takes DRM
  mkdir -p /etc/systemd/system/plymouth-quit.service.d
  printf '[Service]\nExecStart=\nExecStart=-/usr/bin/plymouth quit --retain-splash\n' \
    > /etc/systemd/system/plymouth-quit.service.d/n1r4-retain-splash.conf
  systemctl daemon-reload
  systemctl reenable plymouth-n1r4-variant.service

  # Install initramfs hook + activate theme
  if command -v dracut >/dev/null 2>&1 && [[ -d /usr/lib/dracut/modules.d ]]; then
    echo "==> Installing dracut module (n1r4-plymouth)..."
    local dmod="/usr/lib/dracut/modules.d/51n1r4-plymouth"
    rm -rf /usr/lib/dracut/modules.d/51n1r4-variant "$dmod"
    mkdir -p "$dmod"
    install -Dm755 "$ROOT_DIR/initramfs/dracut/module-setup.sh" "$dmod/module-setup.sh"
    install -Dm755 "$ROOT_DIR/scripts/n1r4-pick-variant" "$dmod/n1r4-pick-variant"
    install -Dm644 "$ROOT_DIR/systemd/plymouth-n1r4-variant.service" "$dmod/plymouth-n1r4-variant.service"
    plymouth-set-default-theme -R n1r4
  elif command -v mkinitcpio >/dev/null 2>&1; then
    echo "==> Installing mkinitcpio hook (n1r4-plymouth)..."
    rm -f /etc/initcpio/install/n1r4-variant /etc/initcpio/hooks/n1r4-variant
    install -Dm644 "$ROOT_DIR/initramfs/mkinitcpio/install-hook" /etc/initcpio/install/n1r4-plymouth
    install -Dm644 "$ROOT_DIR/initramfs/mkinitcpio/runtime-hook" /etc/initcpio/hooks/n1r4-plymouth
    plymouth-set-default-theme n1r4
    if ! grep -qE '^\s*HOOKS=.*n1r4-plymouth' /etc/mkinitcpio.conf /etc/mkinitcpio.conf.d/*.conf 2>/dev/null; then
      echo "NOTE: Add 'n1r4-plymouth' right after 'plymouth' in /etc/mkinitcpio.conf HOOKS, then run: sudo mkinitcpio -P"
    else
      mkinitcpio -P
    fi
  elif command -v update-initramfs >/dev/null 2>&1; then
    echo "==> Activating theme and running update-initramfs..."
    if command -v plymouth-set-default-theme >/dev/null 2>&1; then
      plymouth-set-default-theme n1r4
    else
      update-alternatives --install /usr/share/plymouth/themes/default.plymouth default.plymouth "$THEME_DEST/n1r4.plymouth" 200
      update-alternatives --set default.plymouth "$THEME_DEST/n1r4.plymouth"
    fi
    update-initramfs -u
  else
    plymouth-set-default-theme n1r4 || true
    echo "NOTE: Rebuild your initramfs manually for your distro."
  fi

  # Sync Limine ESP if present (e.g. Fedora + Limine)
  if [[ -x /etc/kernel/install.d/99-limine-sync.install ]]; then
    echo "==> Syncing rebuilt initramfs to Limine ESP..."
    /etc/kernel/install.d/99-limine-sync.install add "$(uname -r)"
  elif command -v limine-mkinitcpio >/dev/null 2>&1; then
    limine-mkinitcpio
  elif command -v limine-update >/dev/null 2>&1; then
    limine-update
  fi
}

install_user() {
  echo "==> Installing user wallpaper sync for $TARGET_USER..."
  local bin_dir="$TARGET_HOME/.local/bin"
  local data_dir="$TARGET_HOME/.local/share/n1r4-plymouth/wallpapers"
  local unit_dir="$TARGET_HOME/.config/systemd/user"

  run_as_user mkdir -p "$bin_dir" "$data_dir" "$unit_dir"
  run_as_user rm -f "$data_dir"/n1r4-v*.png "$data_dir/variant.count"
  run_as_user cp -a "$BUILD_WALLS/." "$data_dir/"
  run_as_user install -m 755 "$ROOT_DIR/scripts/n1r4-sync-wallpaper" "$bin_dir/n1r4-sync-wallpaper"
  run_as_user install -m 644 "$ROOT_DIR/systemd/n1r4-wallpaper-sync.service" "$unit_dir/n1r4-wallpaper-sync.service"

  # Enable user service if a user systemd bus is reachable
  local uid
  uid="$(id -u "$TARGET_USER")"
  if [[ -S "/run/user/$uid/bus" ]]; then
    run_as_user env XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" \
      systemctl --user daemon-reload
    run_as_user env XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" \
      systemctl --user enable n1r4-wallpaper-sync.service
    run_as_user env XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" \
      systemctl --user start n1r4-wallpaper-sync.service || true
  else
    echo "NOTE: Run 'systemctl --user enable --now n1r4-wallpaper-sync.service' after logging in."
  fi
}

(( DO_SYSTEM == 1 )) && install_system
(( DO_USER == 1 )) && install_user

echo "Done."
