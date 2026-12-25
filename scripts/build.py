#!/usr/bin/env python3
"""
Build Plymouth typewriter sprites + matching wallpapers for all variants in variants/.

Pure Python 3 standard library (no Pillow or external optimizers required).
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


def write_indexed_png(
    path: str,
    width: int,
    height: int,
    rows_idx: list[bytes],
    palette: list[tuple[int, int, int, int]],
) -> int:
    """Write an 8-bit indexed PNG (color type 3) with PLTE + tRNS chunks."""
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0)
    plte = b"".join(struct.pack("BBB", r, g, b) for r, g, b, _ in palette)
    alphas = [a for _, _, _, a in palette]
    while alphas and alphas[-1] == 255:
        alphas.pop()

    raw = bytearray()
    prev = bytes(width)
    zero_row = b"\x00" * width
    for row in rows_idx:
        if row == prev:
            raw.append(2)  # Up filter -> all zeros on identical scanlines
            raw.extend(zero_row)
        else:
            raw.append(0)
            raw.extend(row)
        prev = row

    parts = [
        b"\x89PNG\r\n\x1a\n",
        png_chunk(b"IHDR", ihdr),
        png_chunk(b"PLTE", plte),
    ]
    if alphas:
        parts.append(png_chunk(b"tRNS", bytes(alphas)))
    parts.append(png_chunk(b"IDAT", zlib.compress(bytes(raw), level=9)))
    parts.append(png_chunk(b"IEND", b""))

    blob = b"".join(parts)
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

    palette: list[tuple[int, int, int, int]] = [(0, 0, 0, 0)]
    col_to_idx: list[int] = []
    if solid_color is not None:
        palette.append((*solid_color, 255))
        col_to_idx = [1] * cols
    else:
        seen: dict[tuple[int, int, int], int] = {}
        for local_c in range(cols):
            rgb = mocha_gradient((c0 + local_c) / max(1, total_cols - 1))
            if rgb not in seen:
                seen[rgb] = len(palette)
                palette.append((*rgb, 255))
            col_to_idx.append(seen[rgb])

    scanlines: list[bytes] = []
    for r in range(rows):
        top_row = bytearray(px_w)
        bot_row = bytearray(px_w)
        for local_c in range(cols):
            src_c = (cols - 1 - local_c) if flip_x else local_c
            ch = padded[r][c0 + src_c]
            if ch == " ":
                continue
            fill = bytes([col_to_idx[local_c]]) * cell_w
            x0 = local_c * cell_w
            x1 = x0 + cell_w
            if ch == "▀":
                top_row[x0:x1] = fill
            elif ch == "▄":
                bot_row[x0:x1] = fill
            else:
                top_row[x0:x1] = fill
                bot_row[x0:x1] = fill
        tb, bb = bytes(top_row), bytes(bot_row)
        scanlines.extend([tb] * half_h)
        scanlines.extend([bb] * half_h)

    return px_w, px_h, write_indexed_png(path, px_w, px_h, scanlines, palette)


def render_common_sprites(out_dir: str, cell_w: int, word_h: int) -> dict[str, int]:
    sizes: dict[str, int] = {}

    cw = max(10, cell_w - 2)
    sizes["cursor.png"] = write_indexed_png(
        os.path.join(out_dir, "cursor.png"),
        cw,
        word_h,
        [bytes([1]) * cw] * word_h,
        [(0, 0, 0, 0), (*C_ROSEWATER, 255)],
    )

    ew, eh = 320, 40
    erows: list[bytes] = []
    for y in range(eh):
        buf = bytearray(ew)
        for x in range(ew):
            if (x in (0, ew - 1) and y in (0, 1, eh - 2, eh - 1)) or (
                x in (1, ew - 2) and y in (0, eh - 1)
            ):
                buf[x] = 0
            elif x < 2 or x >= ew - 2 or y < 2 or y >= eh - 2:
                buf[x] = 2
            else:
                buf[x] = 1
        erows.append(bytes(buf))
    sizes["entry.png"] = write_indexed_png(
        os.path.join(out_dir, "entry.png"),
        ew,
        eh,
        erows,
        [(0, 0, 0, 0), (*C_SURFACE0, 255), (*C_MAUVE, 255)],
    )

    bw = bh = 10
    brows: list[bytes] = []
    for y in range(bh):
        buf = bytearray(bw)
        for x in range(bw):
            if (x - 4.5) ** 2 + (y - 4.5) ** 2 <= 4.3**2:
                buf[x] = 1
        brows.append(bytes(buf))
    sizes["bullet.png"] = write_indexed_png(
        os.path.join(out_dir, "bullet.png"),
        bw,
        bh,
        brows,
        [(0, 0, 0, 0), (*C_BLUE, 255)],
    )

    pw, ph = 320, 8
    sizes["bar_bg.png"] = write_indexed_png(
        os.path.join(out_dir, "bar_bg.png"),
        pw,
        ph,
        [bytes([1]) * pw] * ph,
        [(0, 0, 0, 0), (*C_SURFACE0, 255)],
    )

    pal_pf: list[tuple[int, int, int, int]] = [(0, 0, 0, 0)]
    seen: dict[tuple[int, int, int], int] = {}
    pf_row = bytearray(pw)
    for x in range(pw):
        step = int((x / max(1, pw - 1)) * 31) / 31.0
        rgb = mocha_gradient(step)
        if rgb not in seen:
            seen[rgb] = len(pal_pf)
            pal_pf.append((*rgb, 255))
        pf_row[x] = seen[rgb]
    sizes["bar_fg.png"] = write_indexed_png(
        os.path.join(out_dir, "bar_fg.png"), pw, ph, [bytes(pf_row)] * ph, pal_pf
    )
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
    bg_row = b"\x00" + bg_px * wall_w
    col_px = [bytes([*mocha_gradient(c / max(1, cols - 1)), 255]) * cell_w for c in range(cols)]

    raw = bytearray()
    for _ in range(y0):
        raw.extend(bg_row)

    for r in range(rows):
        top_buf = bytearray(bg_px * wall_w)
        bot_buf = bytearray(bg_px * wall_w)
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
        tb = b"\x00" + bytes(top_buf)
        bb = b"\x00" + bytes(bot_buf)
        for _ in range(half_h):
            raw.extend(tb)
        for _ in range(half_h):
            raw.extend(bb)

    for _ in range(max(0, wall_h - y0 - word_h)):
        raw.extend(bg_row)

    ihdr = struct.pack(">IIBBBBB", wall_w, wall_h, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=6)
    blob = (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", ihdr)
        + png_chunk(b"IDAT", idat)
        + png_chunk(b"IEND", b"")
    )
    with open(dst_png, "wb") as f:
        f.write(blob)
    return word_w, word_h, len(blob)


def generate_plymouth_script(meta: list[dict], cell_w: int, word_h: int) -> str:
    n_variants = len(meta)
    max_glyphs = max(len(m["glyphs"]) for m in meta)

    lines = [
        "# N1R4 Plymouth Theme — Catppuccin Mocha Typewriter (Sprite Composition)",
        f"# Randomly selects 1 of {n_variants} variants per boot via boot_id and lazy-loads",
        "# only the chosen variant's sprites.",
        "",
        "Window.SetBackgroundTopColor(0.117647, 0.117647, 0.180392);",
        "Window.SetBackgroundBottomColor(0.117647, 0.117647, 0.180392);",
        "",
        "screen_w = Window.GetWidth();",
        "screen_h = Window.GetHeight();",
        f"variant_count = {n_variants};",
        f"glyph_stride = {max_glyphs};",
        "",
        "# Flat 1D geometry tables (slot = variant * glyph_stride + glyph)",
    ]

    for vi, m in enumerate(meta):
        lines.append(f"v_word_w[{vi}] = {m['word_w']};")
        lines.append(f"v_glyph_n[{vi}] = {len(m['glyphs'])};")
        for gi, g in enumerate(m["glyphs"]):
            slot = vi * max_glyphs + gi
            lines.append(f"v_gx[{slot}] = {g['x']};")
            lines.append(f"v_gw[{slot}] = {g['w']};")

    status_branches = []
    for vi in range(n_variants):
        prefix = "if" if vi == 0 else "else if"
        status_branches.append(f'    {prefix} (status == "n1r4:{vi}") init_variant({vi});')

    lines.append("")
    lines.append(f"word_h = {word_h};")
    lines.append(f"cursor_gap = {max(6, cell_w // 2)};")
    lines.append("")
    lines.append(
        """initialized = 0;
variant = 0;
glyph_n = 0;
word_w = 0;
base_x = 0;
base_y = 0;
cursor_spr = NULL;
mode = Plymouth.GetMode();
instant_mode = (mode == "shutdown" || mode == "reboot" || mode == "updates" || mode == "system-upgrade" || mode == "firmware-upgrade");
typo_slot = -1;

wait_ticks = 0;
tick = 0;
state = -1;
cur_idx = 0;
step_timer = 0;
typo_phase = 0;

fun place_cursor_after(count) {
    if (!cursor_spr) return;
    if (count <= 0) {
        cursor_spr.SetX(base_x);
    } else {
        last = count - 1;
        slot = variant * glyph_stride + last;
        cursor_spr.SetX(base_x + v_gx[slot] + v_gw[slot] + cursor_gap);
    }
}

fun init_variant(v) {
    if (initialized) return;
    if (v < 0) v = 0;
    if (v >= variant_count) v = variant_count - 1;
    variant = v;
    glyph_n = v_glyph_n[variant];
    initialized = 1;

    word_w = v_word_w[variant];
    base_x = Math.Int((screen_w - word_w) / 2);
    base_y = Math.Int((screen_h - word_h) / 2) - 12;

    for (i = 0; i < glyph_n; i++) {
        glyph_img[i] = Image("v" + variant + "_g" + i + ".png");
        flash_img[i] = Image("v" + variant + "_f" + i + ".png");
        typo_img[i]  = Image("v" + variant + "_t" + i + ".png");

        gx = base_x + v_gx[variant * glyph_stride + i];

        glyph_spr[i] = Sprite(glyph_img[i]);
        glyph_spr[i].SetPosition(gx, base_y, 10);
        glyph_spr[i].SetOpacity(0);

        flash_spr[i] = Sprite(flash_img[i]);
        flash_spr[i].SetPosition(gx, base_y, 15);
        flash_spr[i].SetOpacity(0);

        typo_spr[i] = Sprite(typo_img[i]);
        typo_spr[i].SetPosition(gx, base_y, 16);
        typo_spr[i].SetOpacity(0);

        flash_age[i] = -1;
    }

    cursor_img = Image("cursor.png");
    cursor_spr = Sprite(cursor_img);
    cursor_spr.SetPosition(base_x, base_y, 20);
    cursor_spr.SetOpacity(1);

    if (!instant_mode && glyph_n > 2 && Math.Random() < 0.35) {
        typo_slot = 1 + Math.Int(Math.Random() * (glyph_n - 2));
        if (typo_slot >= glyph_n - 1) typo_slot = glyph_n - 2;
    }

    if (instant_mode) {
        for (i = 0; i < glyph_n; i++) {
            glyph_spr[i].SetOpacity(1);
        }
        place_cursor_after(glyph_n);
        cursor_spr.SetOpacity(0);
        state = 2;
    } else {
        state = 0;
        tick = 0;
    }
}

fun status_callback(status) {
    if (initialized) return;
"""
        + "\n".join(status_branches)
        + """
}

Plymouth.SetUpdateStatusFunction(status_callback);

fun refresh_callback() {
    if (!initialized) {
        wait_ticks++;
        if (wait_ticks >= 15) {
            init_variant(Math.Int(Math.Random() * variant_count));
        }
        return;
    }

    tick++;

    for (i = 0; i < glyph_n; i++) {
        if (flash_age[i] >= 0) {
            flash_age[i]++;
            if (flash_age[i] >= 12) {
                flash_spr[i].SetOpacity(0);
                flash_age[i] = -1;
            } else {
                rem = 1.0 - (flash_age[i] / 12.0);
                flash_spr[i].SetOpacity(rem * rem);
            }
        }
    }

    if (state == 0) {
        place_cursor_after(0);
        if (tick % 20 < 12) cursor_spr.SetOpacity(1);
        else cursor_spr.SetOpacity(0.15);

        if (tick >= 14) {
            state = 1;
            step_timer = 0;
            cursor_spr.SetOpacity(1);
        }
    } else if (state == 1) {
        step_timer++;
        cursor_spr.SetOpacity(1);

        if (typo_phase == 1) {
            if (step_timer >= 8) {
                typo_spr[cur_idx].SetOpacity(0);
                place_cursor_after(cur_idx);
                typo_phase = 2;
                step_timer = 0;
            }
        } else if (typo_phase == 2) {
            if (step_timer >= 6) {
                glyph_spr[cur_idx].SetOpacity(1);
                flash_spr[cur_idx].SetOpacity(1);
                flash_age[cur_idx] = 0;
                cur_idx++;
                place_cursor_after(cur_idx);
                typo_phase = 0;
                step_timer = 0;
                if (cur_idx >= glyph_n) state = 2;
            }
        } else {
            if (step_timer >= 10) {
                if (cur_idx == typo_slot) {
                    typo_spr[cur_idx].SetOpacity(1);
                    place_cursor_after(cur_idx + 1);
                    typo_phase = 1;
                    step_timer = 0;
                } else {
                    glyph_spr[cur_idx].SetOpacity(1);
                    flash_spr[cur_idx].SetOpacity(1);
                    flash_age[cur_idx] = 0;
                    cur_idx++;
                    place_cursor_after(cur_idx);
                    step_timer = 0;
                    if (cur_idx >= glyph_n) state = 2;
                }
            }
        }
    } else {
        if (!instant_mode) {
            if (tick % 40 < 24) cursor_spr.SetOpacity(1);
            else cursor_spr.SetOpacity(0);
        }
    }
}

Plymouth.SetRefreshFunction(refresh_callback);

# LUKS password prompt
entry_spr = NULL;
prompt_spr = NULL;
bullet_img = NULL;
bullet_count = 0;

fun hide_password_dialog() {
    if (entry_spr) entry_spr.SetOpacity(0);
    if (prompt_spr) prompt_spr.SetOpacity(0);
    for (i = 0; i < bullet_count; i++) {
        if (bullet_spr[i]) bullet_spr[i].SetOpacity(0);
    }
}

fun display_password_callback(prompt, bullets) {
    if (!initialized) init_variant(Math.Int(Math.Random() * variant_count));
    if (!entry_spr) {
        entry_img = Image("entry.png");
        entry_spr = Sprite(entry_img);
        entry_x = Math.Int((screen_w - entry_img.GetWidth()) / 2);
        entry_y = base_y + word_h + 64;
        entry_spr.SetPosition(entry_x, entry_y, 30);
        bullet_img = Image("bullet.png");
    }

    entry_spr.SetOpacity(1);

    if (prompt && prompt != "") {
        p_img = Image.Text(prompt, 0.8039, 0.8392, 0.9569, 1.0, "Sans 11");
        if (!prompt_spr) prompt_spr = Sprite();
        prompt_spr.SetImage(p_img);
        prompt_spr.SetPosition(Math.Int((screen_w - p_img.GetWidth()) / 2), entry_y - 28, 30);
        prompt_spr.SetOpacity(1);
    }

    max_bullets = 18;
    shown = bullets;
    if (shown > max_bullets) shown = max_bullets;

    for (i = 0; i < shown; i++) {
        if (!bullet_spr[i]) {
            bullet_spr[i] = Sprite(bullet_img);
            bullet_spr[i].SetPosition(entry_x + 16 + i * 16, entry_y + 15, 35);
        }
        bullet_spr[i].SetOpacity(1);
    }
    for (i = shown; i < bullet_count; i++) {
        if (bullet_spr[i]) bullet_spr[i].SetOpacity(0);
    }
    if (shown > bullet_count) bullet_count = shown;
}

fun display_normal_callback() {
    hide_password_dialog();
}

Plymouth.SetDisplayNormalFunction(display_normal_callback);
Plymouth.SetDisplayPasswordFunction(display_password_callback);

# System updates progress bar
bar_bg_spr = NULL;
bar_fg_spr = NULL;
bar_fg_full = NULL;

fun progress_callback(duration, progress) {
    if (mode != "updates" && mode != "system-upgrade" && mode != "firmware-upgrade") return;
    if (!initialized) init_variant(Math.Int(Math.Random() * variant_count));
    if (!bar_bg_spr) {
        bg_img = Image("bar_bg.png");
        bar_fg_full = Image("bar_fg.png");
        bar_x = Math.Int((screen_w - bg_img.GetWidth()) / 2);
        bar_y = base_y + word_h + 52;
        bar_bg_spr = Sprite(bg_img);
        bar_bg_spr.SetPosition(bar_x, bar_y, 25);
        bar_fg_spr = Sprite();
        bar_fg_spr.SetPosition(bar_x, bar_y, 26);
    }
    p = progress;
    if (p < 0) p = 0;
    if (p > 1) p = 1;
    w = Math.Int(bar_fg_full.GetWidth() * p);
    if (w > 0) {
        bar_fg_spr.SetImage(bar_fg_full.Crop(0, 0, w, bar_fg_full.GetHeight()));
        bar_fg_spr.SetOpacity(1);
    } else {
        bar_fg_spr.SetOpacity(0);
    }
}

Plymouth.SetBootProgressFunction(progress_callback);

msg_spr = NULL;

fun message_callback(text) {
    if (!text || text == "") {
        if (msg_spr) msg_spr.SetOpacity(0);
        return;
    }
    if (!initialized) init_variant(Math.Int(Math.Random() * variant_count));
    m_img = Image.Text(text, 0.6510, 0.6784, 0.7843, 1.0, "Sans 10");
    if (!msg_spr) msg_spr = Sprite();
    msg_spr.SetImage(m_img);
    msg_spr.SetPosition(Math.Int((screen_w - m_img.GetWidth()) / 2), base_y + word_h + 120, 25);
    msg_spr.SetOpacity(1);
}

Plymouth.SetMessageFunction(message_callback);

fun quit_callback() {
    if (cursor_spr) cursor_spr.SetOpacity(0);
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
    ap = argparse.ArgumentParser(description="Build n1r4-boot Plymouth theme and wallpapers.")
    ap.add_argument("--cell-w", type=int, default=22, help="Plymouth cell width in px (default: 22)")
    ap.add_argument("--cell-h", type=int, default=44, help="Plymouth cell height in px, even (default: 44)")
    ap.add_argument("--wall-size", type=parse_size, default=(1920, 1200), help="Wallpaper WxH (default: 1920x1200)")
    ap.add_argument("--wall-cell-w", type=int, default=0, help="Wallpaper cell width (0 = auto ~33%% width)")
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

        w_cw = args.wall_cell_w or max(6, round((wall_w * 0.335) / cols))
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

    print(f"Built {total_ply_pngs} Plymouth PNGs ({total_ply_bytes / 1024:.1f} KiB) + {len(meta)} wallpapers in {BUILD_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
