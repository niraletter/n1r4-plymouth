#!/usr/bin/env python3
"""
Build Plymouth typewriter sprites + matching wallpapers for all variants in variants/.

Pure Python 3 standard library (no Pillow or external optimizers required).
All PNGs use standard 8-bit/color RGBA (color type 6) for universal libpng/DRM compatibility.
"""

import argparse
import os
import struct
import zlib

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VARIANTS_DIR = os.path.join(ROOT_DIR, "variants")
BUILD_DIR = os.path.join(ROOT_DIR, "build")

# Catppuccin Mocha palette
C_BASE = (0x1E, 0x1E, 0x2E)       # #1e1e2e
C_SURFACE0 = (0x31, 0x32, 0x44)   # #313244
C_TEXT = (0xCD, 0xD6, 0xF4)       # #cdd6f4
C_ROSEWATER = (0xF5, 0xE0, 0xDC)  # #f5e0dc
C_TEAL = (0x94, 0xE2, 0xD5)       # #94e2d5
C_BLUE = (0x89, 0xB4, 0xFA)       # #89b4fa
C_MAUVE = (0xCB, 0xA6, 0xF7)      # #cba6f7
C_RED = (0xF3, 0x8B, 0xA8)        # #f38ba8


def lerp_rgb(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(round(a[0] + (b[0] - a[0]) * t)),
        int(round(a[1] + (b[1] - a[1]) * t)),
        int(round(a[2] + (b[2] - a[2]) * t)),
    )


def mocha_gradient(t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    if t < 0.5:
        return lerp_rgb(C_TEAL, C_BLUE, t * 2.0)
    return lerp_rgb(C_BLUE, C_MAUVE, (t - 0.5) * 2.0)


def png_chunk(ctype: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)


def write_rgba_png(path: str, width: int, height: int, rows_rgba: list[bytes]) -> int:
    """Write a standard 8-bit/color RGBA PNG (color type 6) using Up-filter compression."""
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    stride = width * 4
    raw = bytearray()
    prev = bytes(stride)
    zero_row = b"\x00" * stride
    for row in rows_rgba:
        if row == prev:
            raw.append(2)  # Up filter -> all zeros on identical scanlines
            raw.extend(zero_row)
        else:
            raw.append(0)
            raw.extend(row)
        prev = row

    blob = (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", ihdr)
        + png_chunk(b"IDAT", zlib.compress(bytes(raw), level=9))
        + png_chunk(b"IEND", b"")
    )
    with open(path, "wb") as f:
        f.write(blob)
    return len(blob)


def load_variant_lines(path: str) -> tuple[list[str], int, int]:
    with open(path, "r", encoding="utf-8") as f:
        lines = [ln.rstrip("\r\n") for ln in f.read().splitlines()]
    while lines and not lines[-1].strip():
        lines.pop()
    cols = max(len(ln) for ln in lines)
    rows = len(lines)
    return [ln.ljust(cols) for ln in lines], cols, rows


def split_glyphs(padded: list[str], cols: int, rows: int) -> list[tuple[int, int]]:
    non_empty = [any(padded[r][c] != " " for r in range(rows)) for c in range(cols)]
    spans: list[tuple[int, int]] = []
    in_span = False
    start = 0
    for c, occupied in enumerate(non_empty):
        if occupied and not in_span:
            start = c
            in_span = True
        elif not occupied and in_span:
            spans.append((start, c))
            in_span = False
    if in_span:
        spans.append((start, cols))
    if not spans:
        raise ValueError("Variant contains no visible glyphs")
    return spans


def render_glyph_png(
    path: str,
    padded: list[str],
    total_cols: int,
    c0: int,
    c1: int,
    cell_w: int,
    cell_h: int,
    solid_color: tuple[int, int, int] | None = None,
    flip_x: bool = False,
) -> tuple[int, int, int]:
    cols = c1 - c0
    rows = len(padded)
    half_h = cell_h // 2
    px_w = cols * cell_w
    px_h = rows * cell_h
    stride = px_w * 4

    col_px: list[bytes] = []
    for local_c in range(cols):
        rgb = solid_color if solid_color is not None else mocha_gradient((c0 + local_c) / max(1, total_cols - 1))
        col_px.append(bytes([rgb[0], rgb[1], rgb[2], 255]) * cell_w)

    scanlines: list[bytes] = []
    for r in range(rows):
        top_row = bytearray(stride)
        bot_row = bytearray(stride)
        for local_c in range(cols):
            src_c = (cols - 1 - local_c) if flip_x else local_c
            ch = padded[r][c0 + src_c]
            if ch == " ":
                continue
            x0 = local_c * cell_w * 4
            x1 = x0 + cell_w * 4
            if ch == "▀":
                top_row[x0:x1] = col_px[local_c]
            elif ch == "▄":
                bot_row[x0:x1] = col_px[local_c]
            else:
                top_row[x0:x1] = col_px[local_c]
                bot_row[x0:x1] = col_px[local_c]
        tb, bb = bytes(top_row), bytes(bot_row)
        scanlines.extend([tb] * half_h)
        scanlines.extend([bb] * half_h)

    return px_w, px_h, write_rgba_png(path, px_w, px_h, scanlines)


def render_common_sprites(out_dir: str, cell_w: int, word_h: int) -> dict[str, int]:
    sizes: dict[str, int] = {}

    # 1x1 #1E1E2E background tile (scaled full-screen at z=0 so no dirty-rect boxes ever appear)
    sizes["bg.png"] = write_rgba_png(
        os.path.join(out_dir, "bg.png"), 1, 1, [bytes([*C_BASE, 255])]
    )

    cw = max(10, cell_w - 2)
    cur_row = bytes([*C_ROSEWATER, 255]) * cw
    sizes["cursor.png"] = write_rgba_png(os.path.join(out_dir, "cursor.png"), cw, word_h, [cur_row] * word_h)

    ew, eh = 320, 40
    px_trans = b"\x00\x00\x00\x00"
    px_surf = bytes([*C_SURFACE0, 255])
    px_mauve = bytes([*C_MAUVE, 255])
    erows: list[bytes] = []
    for y in range(eh):
        buf = bytearray()
        for x in range(ew):
            if (x in (0, ew - 1) and y in (0, 1, eh - 2, eh - 1)) or (
                x in (1, ew - 2) and y in (0, eh - 1)
            ):
                buf.extend(px_trans)
            elif x < 2 or x >= ew - 2 or y < 2 or y >= eh - 2:
                buf.extend(px_mauve)
            else:
                buf.extend(px_surf)
        erows.append(bytes(buf))
    sizes["entry.png"] = write_rgba_png(os.path.join(out_dir, "entry.png"), ew, eh, erows)

    bw = bh = 10
    px_blue = bytes([*C_BLUE, 255])
    brows: list[bytes] = []
    for y in range(bh):
        buf = bytearray()
        for x in range(bw):
            buf.extend(px_blue if (x - 4.5) ** 2 + (y - 4.5) ** 2 <= 4.3**2 else px_trans)
        brows.append(bytes(buf))
    sizes["bullet.png"] = write_rgba_png(os.path.join(out_dir, "bullet.png"), bw, bh, brows)

    pw, ph = 320, 8
    sizes["bar_bg.png"] = write_rgba_png(os.path.join(out_dir, "bar_bg.png"), pw, ph, [px_surf * pw] * ph)

    pf_row = bytearray()
    for x in range(pw):
        rgb = mocha_gradient(x / max(1, pw - 1))
        pf_row.extend(bytes([*rgb, 255]))
    sizes["bar_fg.png"] = write_rgba_png(os.path.join(out_dir, "bar_fg.png"), pw, ph, [bytes(pf_row)] * ph)
    return sizes


def render_wallpaper_rgba(
    padded: list[str],
    cols: int,
    rows: int,
    dst_png: str,
    wall_w: int,
    wall_h: int,
    cell_w: int,
    cell_h: int,
) -> tuple[int, int, int]:
    """Render lossless 8-bit/color RGBA PNG wallpaper on #1E1E2E background."""
    half_h = cell_h // 2
    word_w = cols * cell_w
    word_h = rows * cell_h
    x0 = max(0, (wall_w - word_w) // 2)
    y0 = max(0, (wall_h - word_h) // 2)

    bg_px = bytes([C_BASE[0], C_BASE[1], C_BASE[2], 255])
    bg_row = bg_px * wall_w
    col_px = [bytes([*mocha_gradient(c / max(1, cols - 1)), 255]) * cell_w for c in range(cols)]

    scanlines: list[bytes] = [bg_row] * y0
    for r in range(rows):
        top_buf = bytearray(bg_row)
        bot_buf = bytearray(bg_row)
        for c in range(cols):
            ch = padded[r][c]
            if ch == " ":
                continue
            off = (x0 + c * cell_w) * 4
            end = off + cell_w * 4
            if end > wall_w * 4:
                continue
            if ch == "▀":
                top_buf[off:end] = col_px[c]
            elif ch == "▄":
                bot_buf[off:end] = col_px[c]
            else:
                top_buf[off:end] = col_px[c]
                bot_buf[off:end] = col_px[c]
        tb, bb = bytes(top_buf), bytes(bot_buf)
        scanlines.extend([tb] * half_h)
        scanlines.extend([bb] * half_h)

    scanlines.extend([bg_row] * max(0, wall_h - y0 - word_h))
    return word_w, word_h, write_rgba_png(dst_png, wall_w, wall_h, scanlines)


def generate_plymouth_script(meta: list[dict], cell_w: int, word_h: int) -> str:
    n_variants = len(meta)
    max_glyphs = max(len(m["glyphs"]) for m in meta)

    lines = [
        "# N1R4 Plymouth Theme — Catppuccin Mocha Typewriter",
        f"# Picks 1 of {n_variants} variants per boot via boot_id and lazy-loads only its sprites.",
        "# NOTE: All shared state uses explicit `global.` scope so Plymouth's script VM never",
        "# garbage-collects sprites created inside functions.",
        "",
        "# Catppuccin Mocha Base (#1E1E2E) — both window bg and full-screen sprite at z=0",
        "Window.SetBackgroundTopColor(0.117647, 0.117647, 0.180392);",
        "Window.SetBackgroundBottomColor(0.117647, 0.117647, 0.180392);",
        "",
        "global.screen_w = Window.GetWidth();",
        "global.screen_h = Window.GetHeight();",
        "global.bg_img = Image(\"bg.png\").Scale(global.screen_w, global.screen_h);",
        "global.bg_spr = Sprite(global.bg_img);",
        "global.bg_spr.SetPosition(0, 0, 0);",
        "global.bg_spr.SetOpacity(1);",
        f"global.variant_count = {n_variants};",
        f"global.glyph_stride = {max_glyphs};",
        f"global.word_h = {word_h};",
        f"global.cursor_gap = {max(6, cell_w // 2)};",
        "",
        "# Flat 1D geometry tables (slot = variant * glyph_stride + glyph)",
        "global.v_word_w[0] = 0;",
        "global.v_glyph_n[0] = 0;",
        "global.v_gx[0] = 0;",
        "global.v_gw[0] = 0;",
    ]

    for vi, m in enumerate(meta):
        lines.append(f"global.v_word_w[{vi}] = {m['word_w']};")
        lines.append(f"global.v_glyph_n[{vi}] = {len(m['glyphs'])};")
        for gi, g in enumerate(m["glyphs"]):
            slot = vi * max_glyphs + gi
            lines.append(f"global.v_gx[{slot}] = {g['x']};")
            lines.append(f"global.v_gw[{slot}] = {g['w']};")

    status_branches = []
    for vi in range(n_variants):
        prefix = "if" if vi == 0 else "else if"
        status_branches.append(f'    {prefix} (status == "n1r4:{vi}") init_variant({vi});')

    lines.append("")
    lines.append(
        """global.glyph_img[0] = NULL;
global.flash_img[0] = NULL;
global.typo_img[0] = NULL;
global.glyph_spr[0] = NULL;
global.flash_spr[0] = NULL;
global.typo_spr[0] = NULL;
global.flash_age[0] = -1;

global.initialized = 0;
global.variant = 0;
global.glyph_n = 0;
global.word_w = 0;
global.eff_scale = 1.0;
global.eff_h = 0;
global.base_x = 0;
global.base_y = 0;
global.cursor_img = NULL;
global.cursor_spr = NULL;
global.is_boot = (Plymouth.GetMode() == "boot");
global.typo_slot = -1;

global.wait_ticks = 0;
global.tick = 0;
global.state = -1;
global.cur_idx = 0;
global.step_timer = 0;
global.typo_phase = 0;

fun place_cursor_after(count) {
    if (!global.cursor_spr) return;
    if (count <= 0) {
        global.cursor_spr.SetX(global.base_x);
    } else {
        local.last = count - 1;
        local.slot = global.variant * global.glyph_stride + local.last;
        global.cursor_spr.SetX(global.base_x + Math.Int((global.v_gx[local.slot] + global.v_gw[local.slot] + global.cursor_gap) * global.eff_scale));
    }
}

fun init_variant(v) {
    if (global.initialized) return;
    if (v < 0) v = 0;
    if (v >= global.variant_count) v = global.variant_count - 1;
    global.variant = v;
    global.glyph_n = global.v_glyph_n[v];
    global.is_boot = (Plymouth.GetMode() == "boot");
    global.initialized = 1;

    global.word_w = global.v_word_w[v];
    # Match exact desktop wallpaper proportion (~35.8% screen width) regardless of 1x/2x HiDPI
    local.target_w = global.screen_w * (global.v_word_w[v] / 1440.0);
    local.scale = local.target_w / global.word_w;
    local.need_scale = (local.scale < 0.96 || local.scale > 1.04);

    if (local.need_scale) {
        global.word_w = Math.Int(global.word_w * local.scale);
        local.eff_h = Math.Int(global.word_h * local.scale);
        global.eff_scale = local.scale;
    } else {
        local.eff_h = global.word_h;
        global.eff_scale = 1.0;
    }

    global.eff_h = local.eff_h;
    global.base_x = Math.Int((global.screen_w - global.word_w) / 2);
    global.base_y = Math.Int((global.screen_h - local.eff_h) / 2);

    # Lazy-load ONLY the chosen variant's sprites
    for (local.i = 0; local.i < global.glyph_n; local.i++) {
        local.slot = v * global.glyph_stride + local.i;
        local.gx = global.base_x + Math.Int(global.v_gx[local.slot] * global.eff_scale);
        local.gw = Math.Int(global.v_gw[local.slot] * global.eff_scale);

        local.g_raw = Image("v" + v + "_g" + local.i + ".png");
        if (local.need_scale) global.glyph_img[local.i] = local.g_raw.Scale(local.gw, local.eff_h);
        else global.glyph_img[local.i] = local.g_raw;
        global.glyph_spr[local.i] = Sprite(global.glyph_img[local.i]);
        global.glyph_spr[local.i].SetPosition(local.gx, global.base_y, 10);

        if (global.is_boot) {
            global.glyph_spr[local.i].SetOpacity(0);

            local.f_raw = Image("v" + v + "_f" + local.i + ".png");
            if (local.need_scale) global.flash_img[local.i] = local.f_raw.Scale(local.gw, local.eff_h);
            else global.flash_img[local.i] = local.f_raw;
            global.flash_spr[local.i] = Sprite(global.flash_img[local.i]);
            global.flash_spr[local.i].SetPosition(local.gx, global.base_y, 15);
            global.flash_spr[local.i].SetOpacity(0);

            local.t_raw = Image("v" + v + "_t" + local.i + ".png");
            if (local.need_scale) global.typo_img[local.i] = local.t_raw.Scale(local.gw, local.eff_h);
            else global.typo_img[local.i] = local.t_raw;
            global.typo_spr[local.i] = Sprite(global.typo_img[local.i]);
            global.typo_spr[local.i].SetPosition(local.gx, global.base_y, 16);
            global.typo_spr[local.i].SetOpacity(0);
        } else {
            # Shutdown / reboot / updates: show clean static logo with NO cursor
            global.glyph_spr[local.i].SetOpacity(1);
        }

        global.flash_age[local.i] = -1;
    }

    if (global.is_boot) {
        local.c_raw = Image("cursor.png");
        local.cw = Math.Int(local.c_raw.GetWidth() * global.eff_scale);
        if (local.need_scale) global.cursor_img = local.c_raw.Scale(local.cw, local.eff_h);
        else global.cursor_img = local.c_raw;
        global.cursor_spr = Sprite(global.cursor_img);
        global.cursor_spr.SetPosition(global.base_x, global.base_y, 20);
        global.cursor_spr.SetOpacity(1);

        if (global.glyph_n > 2 && Math.Random() < 0.30) {
            global.typo_slot = 1 + Math.Int(Math.Random() * (global.glyph_n - 2));
            if (global.typo_slot >= global.glyph_n - 1) global.typo_slot = global.glyph_n - 2;
        }
        global.state = 0;
        global.tick = 0;
    } else {
        global.state = 2;
    }
}

fun status_callback(status) {
    if (global.initialized) return;
"""
        + "\n".join(status_branches)
        + """
}

Plymouth.SetUpdateStatusFunction(status_callback);

fun refresh_callback() {
    if (!global.initialized) {
        global.wait_ticks++;
        # Fall back quickly (~0.16s) if boot_id hook did not send status yet
        if (global.wait_ticks >= 8) {
            init_variant(Math.Int(Math.Random() * global.variant_count));
        }
        return;
    }

    # Hide cursor immediately if Plymouth switched out of boot mode (reboot/poweroff)
    if (Plymouth.GetMode() != "boot") {
        if (global.cursor_spr) global.cursor_spr.SetOpacity(0);
        for (local.i = 0; local.i < global.glyph_n; local.i++) {
            global.glyph_spr[local.i].SetOpacity(1);
            if (global.flash_spr[local.i]) global.flash_spr[local.i].SetOpacity(0);
            if (global.typo_spr[local.i]) global.typo_spr[local.i].SetOpacity(0);
        }
        global.state = 2;
        return;
    }

    global.tick++;

    # Smooth quadratic phosphor flash decay (~0.20s)
    for (local.i = 0; local.i < global.glyph_n; local.i++) {
        if (global.flash_age[local.i] >= 0) {
            global.flash_age[local.i]++;
            if (global.flash_age[local.i] >= 10) {
                global.flash_spr[local.i].SetOpacity(0);
                global.flash_age[local.i] = -1;
            } else {
                local.rem = 1.0 - (global.flash_age[local.i] / 10.0);
                global.flash_spr[local.i].SetOpacity(local.rem * local.rem);
            }
        }
    }

    if (global.state == 0) {
        # Brief initial cursor beat (~0.14s) so typing finishes fast on NVMe boots
        place_cursor_after(0);
        if (global.tick >= 7) {
            global.state = 1;
            global.step_timer = 0;
        }
    } else if (global.state == 1) {
        global.step_timer++;
        if (global.cursor_spr) global.cursor_spr.SetOpacity(1);

        if (global.typo_phase == 1) {
            if (global.step_timer >= 6) {
                global.typo_spr[global.cur_idx].SetOpacity(0);
                place_cursor_after(global.cur_idx);
                global.typo_phase = 2;
                global.step_timer = 0;
            }
        } else if (global.typo_phase == 2) {
            if (global.step_timer >= 4) {
                global.glyph_spr[global.cur_idx].SetOpacity(1);
                global.flash_spr[global.cur_idx].SetOpacity(1);
                global.flash_age[global.cur_idx] = 0;
                global.cur_idx++;
                place_cursor_after(global.cur_idx);
                global.typo_phase = 0;
                global.step_timer = 0;
                if (global.cur_idx >= global.glyph_n) {
                    global.state = 2;
                    global.step_timer = 0;
                }
            }
        } else {
            # Crisp ~0.14s per character
            if (global.step_timer >= 7) {
                if (global.cur_idx == global.typo_slot) {
                    global.typo_spr[global.cur_idx].SetOpacity(1);
                    place_cursor_after(global.cur_idx + 1);
                    global.typo_phase = 1;
                    global.step_timer = 0;
                } else {
                    global.glyph_spr[global.cur_idx].SetOpacity(1);
                    global.flash_spr[global.cur_idx].SetOpacity(1);
                    global.flash_age[global.cur_idx] = 0;
                    global.cur_idx++;
                    place_cursor_after(global.cur_idx);
                    global.step_timer = 0;
                    if (global.cur_idx >= global.glyph_n) {
                        global.state = 2;
                        global.step_timer = 0;
                    }
                }
            }
        }
    } else {
        # Finished typing: blink cursor briefly, then settle to clean static logo for seamless wallpaper handoff
        global.step_timer++;
        if (global.cursor_spr) {
            if (global.step_timer < 40) {
                if (global.step_timer % 20 < 11) global.cursor_spr.SetOpacity(1);
                else global.cursor_spr.SetOpacity(0);
            } else {
                global.cursor_spr.SetOpacity(0);
            }
        }
    }
}

Plymouth.SetRefreshFunction(refresh_callback);

# LUKS password prompt
global.entry_spr = NULL;
global.prompt_spr = NULL;
global.bullet_img = NULL;
global.bullet_spr[0] = NULL;
global.bullet_count = 0;
global.entry_x = 0;
global.entry_y = 0;

fun hide_password_dialog() {
    if (global.entry_spr) global.entry_spr.SetOpacity(0);
    if (global.prompt_spr) global.prompt_spr.SetOpacity(0);
    for (local.i = 0; local.i < global.bullet_count; local.i++) {
        if (global.bullet_spr[local.i]) global.bullet_spr[local.i].SetOpacity(0);
    }
}

fun display_password_callback(prompt, bullets) {
    if (!global.initialized) init_variant(Math.Int(Math.Random() * global.variant_count));
    if (!global.entry_spr) {
        local.entry_img = Image("entry.png");
        global.entry_spr = Sprite(local.entry_img);
        global.entry_x = Math.Int((global.screen_w - local.entry_img.GetWidth()) / 2);
        global.entry_y = global.base_y + global.eff_h + 64;
        global.entry_spr.SetPosition(global.entry_x, global.entry_y, 30);
        global.bullet_img = Image("bullet.png");
    }

    global.entry_spr.SetOpacity(1);

    if (prompt && prompt != "") {
        local.p_img = Image.Text(prompt, 0.8039, 0.8392, 0.9569, 1.0, "Sans 11");
        if (!global.prompt_spr) global.prompt_spr = Sprite();
        global.prompt_spr.SetImage(local.p_img);
        global.prompt_spr.SetPosition(Math.Int((global.screen_w - local.p_img.GetWidth()) / 2), global.entry_y - 28, 30);
        global.prompt_spr.SetOpacity(1);
    }

    local.max_bullets = 18;
    local.shown = bullets;
    if (local.shown > local.max_bullets) local.shown = local.max_bullets;

    for (local.i = 0; local.i < local.shown; local.i++) {
        if (!global.bullet_spr[local.i]) {
            global.bullet_spr[local.i] = Sprite(global.bullet_img);
            global.bullet_spr[local.i].SetPosition(global.entry_x + 16 + local.i * 16, global.entry_y + 15, 35);
        }
        global.bullet_spr[local.i].SetOpacity(1);
    }
    for (local.i = local.shown; local.i < global.bullet_count; local.i++) {
        if (global.bullet_spr[local.i]) global.bullet_spr[local.i].SetOpacity(0);
    }
    if (local.shown > global.bullet_count) global.bullet_count = local.shown;
}

fun display_normal_callback() {
    hide_password_dialog();
}

Plymouth.SetDisplayNormalFunction(display_normal_callback);
Plymouth.SetDisplayPasswordFunction(display_password_callback);

# System updates progress bar
global.bar_bg_spr = NULL;
global.bar_fg_spr = NULL;
global.bar_fg_full = NULL;

fun progress_callback(duration, progress) {
    local.m = Plymouth.GetMode();
    if (local.m != "updates" && local.m != "system-upgrade" && local.m != "firmware-upgrade") return;
    if (!global.initialized) init_variant(Math.Int(Math.Random() * global.variant_count));
    if (!global.bar_bg_spr) {
        local.bg_img = Image("bar_bg.png");
        global.bar_fg_full = Image("bar_fg.png");
        local.bar_x = Math.Int((global.screen_w - local.bg_img.GetWidth()) / 2);
        local.bar_y = global.base_y + global.eff_h + 52;
        global.bar_bg_spr = Sprite(local.bg_img);
        global.bar_bg_spr.SetPosition(local.bar_x, local.bar_y, 25);
        global.bar_fg_spr = Sprite();
        global.bar_fg_spr.SetPosition(local.bar_x, local.bar_y, 26);
    }
    local.p = progress;
    if (local.p < 0) local.p = 0;
    if (local.p > 1) local.p = 1;
    local.w = Math.Int(global.bar_fg_full.GetWidth() * local.p);
    if (local.w > 0) {
        global.bar_fg_spr.SetImage(global.bar_fg_full.Crop(0, 0, local.w, global.bar_fg_full.GetHeight()));
        global.bar_fg_spr.SetOpacity(1);
    } else {
        global.bar_fg_spr.SetOpacity(0);
    }
}

Plymouth.SetBootProgressFunction(progress_callback);

global.msg_spr = NULL;

fun message_callback(text) {
    if (!text || text == "") {
        if (global.msg_spr) global.msg_spr.SetOpacity(0);
        return;
    }
    if (!global.initialized) init_variant(Math.Int(Math.Random() * global.variant_count));
    local.m_img = Image.Text(text, 0.6510, 0.6784, 0.7843, 1.0, "Sans 10");
    if (!global.msg_spr) global.msg_spr = Sprite();
    global.msg_spr.SetImage(local.m_img);
    global.msg_spr.SetPosition(Math.Int((global.screen_w - local.m_img.GetWidth()) / 2), global.base_y + global.eff_h + 120, 25);
    global.msg_spr.SetOpacity(1);
}

Plymouth.SetMessageFunction(message_callback);

fun quit_callback() {
    if (global.cursor_spr) global.cursor_spr.SetOpacity(0);
}

Plymouth.SetQuitFunction(quit_callback);
"""
    )
    return "\n".join(lines)


def parse_size(raw: str) -> tuple[int, int]:
    parts = raw.lower().split("x")
    if len(parts) != 2:
        raise argparse.ArgumentTypeError("Expected WxH (e.g. 1920x1200)")
    return int(parts[0]), int(parts[1])


def main() -> int:
    ap = argparse.ArgumentParser(description="Build n1r4-plymouth theme and wallpapers.")
    ap.add_argument("--cell-w", type=int, default=12, help="Plymouth cell width in px for 1440-wide logical canvas (default: 12)")
    ap.add_argument("--cell-h", type=int, default=24, help="Plymouth cell height in px, even (default: 24)")
    ap.add_argument("--wall-size", type=parse_size, default=(1920, 1200), help="Wallpaper WxH (default: 1920x1200)")
    ap.add_argument("--wall-cell-w", type=int, default=0, help="Wallpaper cell width (0 = exact match to Plymouth proportion)")
    args = ap.parse_args()

    if args.cell_h % 2 != 0:
        ap.error("--cell-h must be even for crisp half-block pixels")

    variant_files = sorted(f for f in os.listdir(VARIANTS_DIR) if f.endswith(".txt"))
    if not variant_files:
        raise SystemExit(f"No .txt variants found in {VARIANTS_DIR}")

    plymouth_dir = os.path.join(BUILD_DIR, "plymouth")
    wall_dir = os.path.join(BUILD_DIR, "wallpapers")
    for d in (plymouth_dir, wall_dir):
        os.makedirs(d, exist_ok=True)
        for fn in os.listdir(d):
            p = os.path.join(d, fn)
            if os.path.isfile(p):
                os.remove(p)

    wall_w, wall_h = args.wall_size
    meta: list[dict] = []
    total_ply_bytes = 0
    total_ply_pngs = 0
    word_h = 0

    for vi, vfile in enumerate(variant_files):
        padded, cols, rows = load_variant_lines(os.path.join(VARIANTS_DIR, vfile))
        spans = split_glyphs(padded, cols, rows)
        word_w = cols * args.cell_w
        word_h = rows * args.cell_h

        glyph_meta = []
        v_bytes = 0
        for gi, (c0, c1) in enumerate(spans):
            gw, _, nb_g = render_glyph_png(
                os.path.join(plymouth_dir, f"v{vi}_g{gi}.png"),
                padded, cols, c0, c1, args.cell_w, args.cell_h, solid_color=None,
            )
            _, _, nb_f = render_glyph_png(
                os.path.join(plymouth_dir, f"v{vi}_f{gi}.png"),
                padded, cols, c0, c1, args.cell_w, args.cell_h, solid_color=C_TEXT,
            )
            _, _, nb_t = render_glyph_png(
                os.path.join(plymouth_dir, f"v{vi}_t{gi}.png"),
                padded, cols, c0, c1, args.cell_w, args.cell_h, solid_color=C_RED, flip_x=True,
            )
            v_bytes += nb_g + nb_f + nb_t
            total_ply_pngs += 3
            glyph_meta.append({"x": c0 * args.cell_w, "w": gw})

        total_ply_bytes += v_bytes
        meta.append({"file": vfile, "word_w": word_w, "glyphs": glyph_meta})

        w_cw = args.wall_cell_w or max(6, round(args.cell_w * (wall_w / 1440.0)))
        w_ch = w_cw * 2
        ww, wh, wbytes = render_wallpaper_rgba(
            padded, cols, rows, os.path.join(wall_dir, f"n1r4-v{vi + 1}.png"), wall_w, wall_h, w_cw, w_ch
        )
        print(
            f"Variant {vi + 1} ({vfile}): plymouth {word_w}x{word_h}px ({v_bytes:,} B) "
            f"| wallpaper {ww}x{wh}px in {wall_w}x{wall_h} ({wbytes:,} B)"
        )

    common_sizes = render_common_sprites(plymouth_dir, args.cell_w, word_h)
    total_ply_bytes += sum(common_sizes.values())
    total_ply_pngs += len(common_sizes)

    plymouth_cfg = (
        "[Plymouth Theme]\n"
        "Name=N1R4\n"
        f"Description=N1R4 Catppuccin Mocha {len(meta)}-variant typewriter boot splash\n"
        "ModuleName=script\n\n"
        "[script]\n"
        "ImageDir=/usr/share/plymouth/themes/n1r4\n"
        "ScriptFile=/usr/share/plymouth/themes/n1r4/n1r4.script\n"
        "Font=Cantarell 12\n"
    )
    with open(os.path.join(plymouth_dir, "n1r4.plymouth"), "w", encoding="utf-8") as f:
        f.write(plymouth_cfg)

    with open(os.path.join(plymouth_dir, "n1r4.script"), "w", encoding="utf-8") as f:
        f.write(generate_plymouth_script(meta, args.cell_w, word_h))

    count_str = f"{len(meta)}\n"
    with open(os.path.join(plymouth_dir, "variant.count"), "w", encoding="utf-8") as f:
        f.write(count_str)
    with open(os.path.join(wall_dir, "variant.count"), "w", encoding="utf-8") as f:
        f.write(count_str)

    print(f"Built {total_ply_pngs} Plymouth RGBA PNGs ({total_ply_bytes / 1024:.1f} KiB) + {len(meta)} wallpapers in {BUILD_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
