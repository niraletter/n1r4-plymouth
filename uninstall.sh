#!/usr/bin/env bash
set -euo pipefail

FALLBACK_THEME="${1:-bgrt}"
THEME_DEST="/usr/share/plymouth/themes/n1r4"
TARGET_USER="${SUDO_USER:-$USER}"
TARGET_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"

if [[ $EUID -ne 0 ]]; then
  echo "Run with sudo: sudo $0 [fallback-theme]" >&2
  exit 1
fi

echo "==> Removing system Plymouth theme and hooks..."
systemctl disable plymouth-n1r4-variant.service 2>/dev/null || true
rm -f /etc/systemd/system/plymouth-n1r4-variant.service /usr/libexec/n1r4-pick-variant \
      /etc/systemd/system/plymouth-quit.service.d/n1r4-retain-splash.conf \
      /etc/systemd/system/plymouth-reboot.service.d/n1r4-variant.conf \
      /etc/systemd/system/plymouth-poweroff.service.d/n1r4-variant.conf \
      /etc/systemd/system/plymouth-halt.service.d/n1r4-variant.conf
rm -rf /usr/lib/dracut/modules.d/51n1r4-variant /usr/lib/dracut/modules.d/51n1r4-plymouth
rm -f /etc/initcpio/install/n1r4-variant /etc/initcpio/hooks/n1r4-variant \
      /etc/initcpio/install/n1r4-plymouth /etc/initcpio/hooks/n1r4-plymouth
systemctl daemon-reload

if command -v dracut >/dev/null 2>&1 && command -v plymouth-set-default-theme >/dev/null 2>&1; then
  plymouth-set-default-theme -R "$FALLBACK_THEME"
elif command -v mkinitcpio >/dev/null 2>&1; then
  plymouth-set-default-theme "$FALLBACK_THEME" || true
  mkinitcpio -P
elif command -v update-initramfs >/dev/null 2>&1; then
  plymouth-set-default-theme "$FALLBACK_THEME" 2>/dev/null || true
  update-initramfs -u
fi

rm -rf "$THEME_DEST"
sed -i '/^UseSimpledrmNoLuks=0$/d' /etc/plymouth/plymouthd.conf 2>/dev/null || true

if [[ -x /etc/kernel/install.d/99-limine-sync.install ]]; then
  /etc/kernel/install.d/99-limine-sync.install add "$(uname -r)"
elif command -v limine-mkinitcpio >/dev/null 2>&1; then
  limine-mkinitcpio
elif command -v limine-update >/dev/null 2>&1; then
  limine-update
fi

echo "==> Removing user wallpaper sync for $TARGET_USER..."
uid="$(id -u "$TARGET_USER")"
if [[ -S "/run/user/$uid/bus" ]]; then
  sudo -u "$TARGET_USER" env XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" \
    systemctl --user disable n1r4-wallpaper-sync.service 2>/dev/null || true
fi
rm -f "$TARGET_HOME/.config/systemd/user/n1r4-wallpaper-sync.service" "$TARGET_HOME/.local/bin/n1r4-sync-wallpaper"
rm -rf "$TARGET_HOME/.local/share/n1r4-plymouth"

echo "Done. Restored Plymouth theme to '$FALLBACK_THEME'."
