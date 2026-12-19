"""Рендер диапазона листа Excel в PNG, близко к тому, как он выглядит в Excel.

python render_sheet.py <xlsx> <лист> <последняя строка> <последняя колонка> <out.png>
"""
import sys
import textwrap
import warnings

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.transforms import Bbox, TransformedBbox
import openpyxl
from openpyxl.utils import get_column_letter

warnings.filterwarnings("ignore")

DEFAULT_COL_W = 8.43   # ширина колонки Excel в символах
DEFAULT_ROW_H = 15.0   # высота строки Excel в пунктах
PX_PER_CHAR = 7.0
PX_PER_PT = 4 / 3
HEADER_PX = 20


def color(c, default):
    try:
        if c is not None and c.type == "rgb" and isinstance(c.rgb, str) and len(c.rgb) == 8:
            return "#" + c.rgb[2:]
    except Exception:
        pass
    return default


def render(path, sheet, max_row, max_col, out):
    wb = openpyxl.load_workbook(path)
    ws = wb[sheet]

    col_w = [ws.column_dimensions[get_column_letter(c)].width or DEFAULT_COL_W for c in range(1, max_col + 1)]
    col_px = [HEADER_PX * 2] + [w * PX_PER_CHAR + 5 for w in col_w]
    merged_cells = set()
    for rng in ws.merged_cells.ranges:
        for r in range(rng.min_row, rng.max_row + 1):
            for c in range(rng.min_col, rng.max_col + 1):
                merged_cells.add((r, c))

    def n_lines(cell, width_px):
        s = str(cell.value)
        f = cell.font
        size = (f.sz or 10) * 0.85 if f is not None else 8.5
        wrap = bool(cell.alignment and cell.alignment.wrap_text) or "\n" in s
        chars = max(4, int((width_px - 6) / (size * 100 / 72 * 0.56)))
        return sum(max(1, len(textwrap.wrap(p, chars))) if wrap else 1 for p in s.split("\n")), size

    # высота: явная из файла, иначе автоподгон под текст (как делает Excel/Google Таблицы)
    row_h = []
    for r in range(1, max_row + 1):
        h = ws.row_dimensions[r].height
        if not h:
            h = DEFAULT_ROW_H
            for c in range(1, max_col + 1):
                cell = ws.cell(r, c)
                if cell.value is None or (r, c) in merged_cells:
                    continue
                n, size = n_lines(cell, col_px[c])
                h = max(h, n * size * 1.25 + 4)
        row_h.append(h)
    row_px = [HEADER_PX] + [h * PX_PER_PT for h in row_h]

    xs = [0]
    for w in col_px:
        xs.append(xs[-1] + w)
    ys = [0]
    for h in row_px:
        ys.append(ys[-1] + h)
    W, H = xs[-1], ys[-1]

    dpi = 100
    fig = plt.figure(figsize=(W / dpi, H / dpi), dpi=dpi)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")

    # объединения: стартовая ячейка -> (r2, c2); прочие ячейки объединения пропускаем
    merged_start, merged_skip = {}, set()
    for rng in ws.merged_cells.ranges:
        r1, c1, r2, c2 = rng.min_row, rng.min_col, rng.max_row, rng.max_col
        if r1 > max_row or c1 > max_col:
            continue
        r2, c2 = min(r2, max_row), min(c2, max_col)
        merged_start[(r1, c1)] = (r2, c2)
        for r in range(r1, r2 + 1):
            for c in range(c1, c2 + 1):
                if (r, c) != (r1, c1):
                    merged_skip.add((r, c))

    # заголовки строк/колонок как в Excel
    hdr = "#efefef"
    for c in range(1, max_col + 1):
        ax.add_patch(Rectangle((xs[c], 0), col_px[c], HEADER_PX, fc=hdr, ec="#c0c0c0", lw=0.6))
        ax.text(xs[c] + col_px[c] / 2, HEADER_PX / 2, get_column_letter(c), ha="center", va="center", fontsize=8, color="#555")
    for r in range(1, max_row + 1):
        ax.add_patch(Rectangle((0, ys[r]), col_px[0], row_px[r], fc=hdr, ec="#c0c0c0", lw=0.6))
        ax.text(col_px[0] / 2, ys[r] + row_px[r] / 2, str(r), ha="center", va="center", fontsize=8, color="#555")
    ax.add_patch(Rectangle((0, 0), col_px[0], HEADER_PX, fc=hdr, ec="#c0c0c0", lw=0.6))

    for r in range(1, max_row + 1):
        for c in range(1, max_col + 1):
            if (r, c) in merged_skip:
                continue
            cell = ws.cell(r, c)
            r2, c2 = merged_start.get((r, c), (r, c))
            x0, y0 = xs[c], ys[r]
            w, h = xs[c2 + 1] - x0, ys[r2 + 1] - y0

            fc = "#ffffff"
            if cell.fill is not None and cell.fill.fill_type == "solid":
                fc = color(cell.fill.fgColor, "#ffffff")
            ax.add_patch(Rectangle((x0, y0), w, h, fc=fc, ec="#d4d4d4", lw=0.6))

            v = cell.value
            if v is None:
                continue
            s = str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)
            f = cell.font
            fcol = color(f.color, "#000000") if f is not None and f.color is not None else "#000000"
            size = (f.sz or 10) * 0.85 if f is not None else 8.5
            weight = "bold" if f is not None and f.b else "normal"
            al = cell.alignment
            wrap = bool(al and al.wrap_text) or "\n" in s
            chars = max(4, int((w - 6) / (size * 100 / 72 * 0.56)))
            lines = []
            for part in s.split("\n"):
                lines.extend(textwrap.wrap(part, chars) if wrap else [part])
            txt = "\n".join(lines) if lines else ""
            ha = {"center": "center", "right": "right"}.get(al.horizontal if al else None, "left")
            va_x = {"center": "center", "top": "top"}.get(al.vertical if al else None, "bottom")
            tx = x0 + 3 if ha == "left" else (x0 + w / 2 if ha == "center" else x0 + w - 3)
            ty = {"top": y0 + 2, "center": y0 + h / 2, "bottom": y0 + h - 2}[va_x]
            vax = {"top": "top", "center": "center", "bottom": "bottom"}[va_x]
            t = ax.text(tx, ty, txt, ha=ha, va=vax, fontsize=size, color=fcol, weight=weight,
                        family="DejaVu Sans", linespacing=1.15)
            t.set_clip_box(TransformedBbox(Bbox([[x0, y0], [x0 + w, y0 + h]]), ax.transData))
            t.set_clip_on(True)

    fig.savefig(out, dpi=dpi)
    print("saved", out, f"{int(W)}x{int(H)}px")


if __name__ == "__main__":
    p, sh, mr, mc, out = sys.argv[1:6]
    render(p, sh, int(mr), int(mc), out)
