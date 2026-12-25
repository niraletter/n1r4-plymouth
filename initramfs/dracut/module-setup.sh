#!/usr/bin/bash

check() {
    [[ -f /usr/share/plymouth/themes/n1r4/n1r4.plymouth ]] || return 1
    return 0
}

depends() {
    echo plymouth
    return 0
}

install() {
    inst_script "$moddir/n1r4-pick-variant" /usr/libexec/n1r4-pick-variant
    inst_simple "$moddir/plymouth-n1r4-variant.service" "$systemdsystemunitdir/plymouth-n1r4-variant.service"
    $SYSTEMCTL -q --root "$initdir" add-wants plymouth-start.service plymouth-n1r4-variant.service
}
