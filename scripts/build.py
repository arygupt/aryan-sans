#!/usr/bin/env python3
"""
Build Aryan Sans (Variable WOFF2/TTF + Static TTFs).

Custom Swiss neo-grotesque derived under SIL OFL 1.1 from Geist Variable,
with calibrated x-height, baked alternates, optical weight curve, and
balanced sidebearings.
"""
import argparse
import math
import os
import shutil
from pathlib import Path
from fontTools.ttLib import TTFont, newTable
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.subset import Subsetter, Options

ROOT = Path(__file__).resolve().parent.parent

# Optical tuning parameters
SX = 1.016                 # +1.6% horizontal roundness (o, e, c, u, m, A, C)
TARGET_XH = 515.0          # Lowercase x-height (515/710 = 0.7254 vs Geist 530/710 = 0.7465)
EXTEND_R = 18              # +18u wider right shoulder on lowercase r
SB_DELTA = -2              # -2u per side (-4u adv), net +0.9% advance width
WGHT_SRC_RANGE = (296, 394, 690)  # Compensates +1.6% stem width & aligns 500 to crisp medium
AVAR_MAP = {
    -1.0: -1.0,            # CSS 300 -> src 296
     0.0:  0.0,            # CSS 400 -> src 394
     0.3333: 0.2770,       # CSS 500 -> src 476
     0.6667: 0.6419,       # CSS 600 -> src 584
     1.0:  1.0,            # CSS 700 -> src 690
}

STATIC_WEIGHTS = [
    (300, "Light"),
    (400, "Regular"),
    (500, "Medium"),
    (600, "SemiBold"),
    (700, "Bold"),
]

LC_SIMPLE_PURE = {
    "a", "a.ss01", "a.ss02", "c", "e", "g", "m", "n", "o", "p", "q", "r", "s",
    "u", "v", "w", "x", "y", "z", "dotlessi", "dotlessj", "ae", "oe", "eth",
    "oslash", "eng", "germandbls",
}
LC_SIMPLE_ASC = {"b", "d", "h", "k", "f", "t", "thorn"}

UNICODES = (
    list(range(0x0020, 0x007F))      # Basic Latin
    + list(range(0x00A0, 0x0100))    # Latin-1 Supplement
    + [0x0131, 0x0152, 0x0153, 0x0178]  # dotlessi, OE, oe, Ydieresis
    + [cp for cp in range(0x2000, 0x2070) if cp not in (0x2028, 0x2029)]  # General Punctuation
    + [0x20AC, 0x2122]               # Euro, Trademark
    + list(range(0x2190, 0x219A))    # Arrows
    + [0x2212, 0x221E, 0x2248, 0x2260, 0x2264, 0x2265]  # Math symbols
)


def bake_ss_into_cmap(font, features=("ss01", "ss03", "ss08")):
    gsub = font["GSUB"].table
    feat_maps = {}
    for fr in gsub.FeatureList.FeatureRecord:
        if fr.FeatureTag in features:
            mp = feat_maps.setdefault(fr.FeatureTag, {})
            for lidx in fr.Feature.LookupListIndex:
                lk = gsub.LookupList.Lookup[lidx]
                for st in lk.SubTable:
                    if hasattr(st, "mapping"):
                        mp.update(st.mapping)
    changed = 0
    for sub in font["cmap"].tables:
        if sub.isUnicode():
            for cp, gn in list(sub.cmap.items()):
                cur = gn
                for ft in features:
                    cur = feat_maps.get(ft, {}).get(cur, cur)
                if cur != gn:
                    sub.cmap[cp] = cur
                    changed += 1
    return changed


def engineer_font(font, is_italic=False):
    # 1. Restrict wght range to stem-compensated (296, 394, 690) and remap to 300..700 with avar
    instantiateVariableFont(font, {"wght": WGHT_SRC_RANGE}, inplace=True)

    axis = font["fvar"].axes[0]
    assert axis.axisTag == "wght"
    axis.minValue = 300.0
    axis.defaultValue = 400.0
    axis.maxValue = 700.0
    font["OS/2"].usWeightClass = 400

    keep_weights = {300.0, 400.0, 500.0, 600.0, 700.0}
    new_instances = []
    seen = set()
    for inst in font["fvar"].instances:
        w = round(inst.coordinates.get("wght", 0.0))
        if float(w) in keep_weights and w not in seen:
            inst.coordinates["wght"] = float(w)
            new_instances.append(inst)
            seen.add(w)
    if new_instances:
        font["fvar"].instances = new_instances

    if "STAT" in font and font["STAT"].table.AxisValueArray:
        avs = []
        for av in font["STAT"].table.AxisValueArray.AxisValue:
            if getattr(av, "AxisIndex", None) == 0 and hasattr(av, "Value"):
                if 300.0 <= av.Value <= 700.0:
                    avs.append(av)
            else:
                avs.append(av)
        font["STAT"].table.AxisValueArray.AxisValue = avs
        font["STAT"].table.AxisValueCount = len(avs)

    avar = newTable("avar")
    avar.segments = {"wght": dict(AVAR_MAP)}
    font["avar"] = avar

    # 2. Bake ss01 (no-tail a), ss03 (straight l), ss08 (round dots) into cmap
    n_baked = bake_ss_into_cmap(font, ("ss01", "ss03", "ss08"))
    assert n_baked > 20, f"Expected stylistic sets baked into cmap, got {n_baked}"

    glyf = font["glyf"]
    hmtx = font["hmtx"]
    gvar = font["gvar"]

    italic_deg = -float(font["post"].italicAngle)  # +12.0 for italic, 0.0 for roman
    tan_slant = math.tan(math.radians(italic_deg))

    # 3. Extend lowercase r right shoulder cleanly (slant-aware so italic terminal stays parallel)
    for gn in ["r", "racute", "rcaron", "rcommaaccent"]:
        if gn in glyf and not glyf[gn].isComposite() and glyf[gn].numberOfContours > 0:
            g = glyf[gn]
            coords = g.coordinates
            unskewed_top = [x - y * tan_slant for x, y in coords if y >= 400]
            if unskewed_top:
                max_u = max(unskewed_top)
                for i in range(len(coords)):
                    x, y = coords[i]
                    if y >= 400 and (x - y * tan_slant) >= max_u - 4.0:
                        coords[i] = (x + EXTEND_R, y)
                g.recalcBounds(glyf)
                adv, lsb = hmtx[gn]
                hmtx[gn] = (adv + int(round(EXTEND_R * 0.67)), lsb)

    # 4. Lowercase x-height optical tuning (530 -> 515, shear-preserving for italic)
    orig_xh = float(font["OS/2"].sxHeight)
    sy_lc = TARGET_XH / orig_xh
    dy_xh = int(round(TARGET_XH - orig_xh))
    dx_xh = int(round(dy_xh * tan_slant))

    scaled_y_pts = {}
    for gn in font.getGlyphOrder():
        g = glyf[gn]
        if g.isComposite():
            comps = g.components
            if comps and (comps[0].glyphName in LC_SIMPLE_PURE or comps[0].glyphName in LC_SIMPLE_ASC):
                for c in comps[1:]:
                    if "dot" in c.glyphName.lower() and comps[0].glyphName in ("dotlessi", "dotlessj"):
                        d_y = int(round(dy_xh * 0.65))
                        c.y += d_y
                        c.x += int(round(d_y * tan_slant))
                    else:
                        cg = glyf[c.glyphName]
                        if cg.numberOfContours != 0 and (cg.yMin + c.y) > 400:
                            c.y += dy_xh
                            c.x += dx_xh
                g.recalcBounds(glyf)
            continue
        if g.numberOfContours <= 0:
            continue
        if gn in LC_SIMPLE_PURE:
            coords = g.coordinates
            idx_set = set(range(len(coords)))
            for i in range(len(coords)):
                x, y = coords[i]
                ny = int(round(y * sy_lc))
                nx = int(round(x + (ny - y) * tan_slant))
                coords[i] = (nx, ny)
            g.recalcBounds(glyf)
            scaled_y_pts[gn] = idx_set
        elif gn in LC_SIMPLE_ASC:
            coords = g.coordinates
            idx_set = set()
            for i in range(len(coords)):
                x, y = coords[i]
                if y <= 545:
                    ny = int(round(y * sy_lc))
                    nx = int(round(x + (ny - y) * tan_slant))
                    coords[i] = (nx, ny)
                    idx_set.add(i)
            g.recalcBounds(glyf)
            scaled_y_pts[gn] = idx_set

    for gn, idx_set in scaled_y_pts.items():
        if gn in gvar.variations:
            for tv in gvar.variations[gn]:
                for i, d in enumerate(tv.coordinates):
                    if d is not None and i in idx_set:
                        dx, dy = d
                        ndy = int(round(dy * sy_lc))
                        ndx = int(round(dx + (ndy - dy) * tan_slant))
                        tv.coordinates[i] = (ndx, ndy)

    if "GPOS" in font:
        lc_bases = LC_SIMPLE_PURE | LC_SIMPLE_ASC
        for lk in font["GPOS"].table.LookupList.Lookup:
            if lk.LookupType == 4:
                for st in lk.SubTable:
                    cov = st.BaseCoverage.glyphs
                    for gname, br in zip(cov, st.BaseArray.BaseRecord):
                        if gname in lc_bases:
                            for a in br.BaseAnchor:
                                if a is not None and 490 <= a.YCoordinate <= 570:
                                    a.YCoordinate += dy_xh
                                    a.XCoordinate += dx_xh

    font["OS/2"].sxHeight = int(round(TARGET_XH))

    # 5. Global affine horizontal scale (SX = 1.016) across glyf, gvar, hmtx, HVAR, GPOS
    for gn in font.getGlyphOrder():
        g = glyf[gn]
        if g.isComposite():
            for c in g.components:
                c.x = int(round(c.x * SX))
        elif g.numberOfContours > 0:
            coords = g.coordinates
            for i in range(len(coords)):
                x, y = coords[i]
                coords[i] = (int(round(x * SX)), y)
        if g.numberOfContours != 0:
            g.recalcBounds(glyf)

    for gn, tv_list in gvar.variations.items():
        for tv in tv_list:
            for i, d in enumerate(tv.coordinates):
                if d is not None:
                    dx, dy = d
                    tv.coordinates[i] = (int(round(dx * SX)), dy)

    for gn in list(hmtx.metrics.keys()):
        adv, lsb = hmtx[gn]
        hmtx[gn] = (int(round(adv * SX)), int(round(lsb * SX)))

    if "HVAR" in font:
        for vd in font["HVAR"].table.VarStore.VarData:
            for item in vd.Item:
                for i in range(len(item)):
                    item[i] = int(round(item[i] * SX))
            vd.calculateNumShorts()

    if "GPOS" in font:
        def scale_vr(vr):
            if vr is None:
                return
            if getattr(vr, "XPlacement", None):
                vr.XPlacement = int(round(vr.XPlacement * SX))
            if getattr(vr, "XAdvance", None):
                vr.XAdvance = int(round(vr.XAdvance * SX))

        def scale_anchor(a):
            if a is None:
                return
            if hasattr(a, "XCoordinate"):
                a.XCoordinate = int(round(a.XCoordinate * SX))

        for lk in font["GPOS"].table.LookupList.Lookup:
            for st in lk.SubTable:
                t = lk.LookupType
                if t == 1:
                    if st.Format == 1:
                        scale_vr(st.Value)
                    elif st.Format == 2:
                        for v in st.Value:
                            scale_vr(v)
                elif t == 2:
                    if st.Format == 1:
                        for ps in st.PairSet:
                            for pvr in ps.PairValueRecord:
                                scale_vr(pvr.Value1)
                                scale_vr(pvr.Value2)
                    elif st.Format == 2:
                        for c1 in st.Class1Record:
                            for c2 in c1.Class2Record:
                                scale_vr(c2.Value1)
                                scale_vr(c2.Value2)
                elif t == 3:
                    for rec in st.EntryExitRecord:
                        scale_anchor(rec.EntryAnchor)
                        scale_anchor(rec.ExitAnchor)
                elif t == 4:
                    for mr in st.MarkArray.MarkRecord:
                        scale_anchor(mr.MarkAnchor)
                    for br in st.BaseArray.BaseRecord:
                        for a in br.BaseAnchor:
                            scale_anchor(a)
                elif t == 5:
                    for mr in st.MarkArray.MarkRecord:
                        scale_anchor(mr.MarkAnchor)
                    for la in st.LigatureArray.LigatureAttach:
                        for cr in la.ComponentRecord:
                            for a in cr.LigatureAnchor:
                                scale_anchor(a)
                elif t == 6:
                    for mr in st.Mark1Array.MarkRecord:
                        scale_anchor(mr.MarkAnchor)
                    for br in st.Mark2Array.Mark2Record:
                        for a in br.Mark2Anchor:
                            scale_anchor(a)

    # 6. Micro sidebearing calibration (SB_DELTA = -2u -> -4u adv)
    if SB_DELTA:
        for gn in font.getGlyphOrder():
            g = glyf[gn]
            if g.numberOfContours == 0:
                continue
            adv, lsb = hmtx[gn]
            if adv > 180:
                new_adv = max(120, adv + 2 * SB_DELTA)
                new_lsb = lsb + SB_DELTA
                if g.isComposite():
                    for c in g.components:
                        c.x += SB_DELTA
                else:
                    coords = g.coordinates
                    for i in range(len(coords)):
                        x, y = coords[i]
                        coords[i] = (x + SB_DELTA, y)
                g.recalcBounds(glyf)
                hmtx[gn] = (new_adv, new_lsb)

    # Re-sync tabular numerals to exact identical advanceWidth
    tf_names = [f"{w}.tf" for w in ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]]
    tf_advs = [hmtx[n][0] for n in tf_names if n in hmtx.metrics]
    if tf_advs:
        target_tf = sorted(tf_advs)[len(tf_advs) // 2]
        for n in tf_names:
            if n in hmtx.metrics and hmtx[n][0] != target_tf:
                adv, lsb = hmtx[n]
                shift = (target_tf - adv) // 2
                g = glyf[n]
                if not g.isComposite() and g.numberOfContours > 0:
                    coords = g.coordinates
                    for i in range(len(coords)):
                        x, y = coords[i]
                        coords[i] = (x + shift, y)
                    g.recalcBounds(glyf)
                hmtx[n] = (target_tf, lsb + shift)
        tf_advs_after = [hmtx[n][0] for n in tf_names if n in hmtx.metrics]
        assert len(set(tf_advs_after)) == 1, f"Tabular numerals drifted: {tf_advs_after}"

    for gn in font.getGlyphOrder():
        if gn not in gvar.variations:
            gvar.variations[gn] = []

    if "OS/2" in font:
        font["OS/2"].xAvgCharWidth = int(round(font["OS/2"].xAvgCharWidth * SX + 2 * SB_DELTA))


def rebrand_name_table(font, is_italic=False, weight_name=None, weight_val=None):
    name = font["name"]
    copyright_str = (
        "Copyright 2024 The Geist Project Authors (https://github.com/vercel/geist-font.git). "
        "Modified 2026 as Aryan Sans."
    )
    license_str = "This Font Software is licensed under the SIL Open Font License, Version 1.1."
    license_url = "https://openfontlicense.org"

    if weight_name is None:
        # Variable font naming
        style = "Italic" if is_italic else "Regular"
        ps_name = "AryanSans-Italic" if is_italic else "AryanSans-Regular"
        full_name = f"Aryan Sans {style}" if is_italic else "Aryan Sans"
        win_family = "Aryan Sans"
        win_subfamily = style
        typo_subfamily = style
    else:
        # Static instance naming (RIBBI-safe)
        if weight_val == 400:
            typo_subfamily = "Italic" if is_italic else "Regular"
            ps_style = "Italic" if is_italic else "Regular"
            win_family = "Aryan Sans"
            win_subfamily = typo_subfamily
        elif weight_val == 700:
            typo_subfamily = "Bold Italic" if is_italic else "Bold"
            ps_style = "BoldItalic" if is_italic else "Bold"
            win_family = "Aryan Sans"
            win_subfamily = typo_subfamily
        else:
            typo_subfamily = f"{weight_name} Italic" if is_italic else weight_name
            ps_style = f"{weight_name}Italic" if is_italic else weight_name
            win_family = f"Aryan Sans {weight_name}"
            win_subfamily = "Italic" if is_italic else "Regular"
        ps_name = f"AryanSans-{ps_style}"
        full_name = f"Aryan Sans {typo_subfamily}" if typo_subfamily != "Regular" else "Aryan Sans"

    unique_id = f"2.000;ARYN;{ps_name}"

    updates = {
        0: copyright_str,
        1: win_family,
        2: win_subfamily,
        3: unique_id,
        4: full_name,
        5: "Version 2.000",
        6: ps_name,
        8: "Aryan Gupta",
        9: "Aryan Gupta (derived from Geist by Vercel)",
        10: "Custom Swiss neo-grotesque variable typeface with calibrated x-height, round counters, straight stems, and optical weight curve.",
        13: license_str,
        14: license_url,
        16: "Aryan Sans",
        17: typo_subfamily,
    }
    if weight_name is None:
        updates[25] = "AryanSans"

    keep_records = [r for r in name.names if r.nameID >= 256]
    name.names = keep_records
    for nid, val in updates.items():
        name.setName(val, nid, 3, 1, 0x409)  # Windows Unicode BMP
        name.setName(val, nid, 1, 0, 0)      # Mac Roman


def verify_font(path, is_italic=False, weight_val=400):
    chk = TTFont(path)
    cm = chk.getBestCmap()
    if chk["post"].formatType != 3.0:
        assert cm[ord("a")] == "a.ss01", f"Expected baked a.ss01 in {path}, got {cm[ord('a')]}"
        assert cm[ord("l")] == "l.ss03", f"Expected baked l.ss03 in {path}, got {cm[ord('l')]}"
    gl = chk["glyf"][cm[ord("l")]]
    ga = chk["glyf"][cm[ord("a")]]
    go = chk["glyf"][cm[ord("o")]]
    gr = chk["glyf"][cm[ord("r")]]
    l_w = gl.xMax - gl.xMin
    a_w = ga.xMax - ga.xMin
    o_w, o_h = go.xMax - go.xMin, go.yMax - go.yMin
    r_w, r_h = gr.xMax - gr.xMin, gr.yMax - gr.yMin
    if not is_italic and weight_val == 400:
        assert l_w < 110, f"l looks hooked (w={l_w}) in {path}"
        assert a_w < 465, f"a looks tailed (w={a_w}) in {path}"
    print(
        f"Built {os.path.relpath(path, ROOT)}: {os.path.getsize(path):,} bytes | "
        f"{len(chk.getGlyphOrder())} glyphs | xH={chk['OS/2'].sxHeight} capH={chk['OS/2'].sCapHeight} "
        f"({chk['OS/2'].sxHeight/chk['OS/2'].sCapHeight:.4f}) | "
        f"l_w={l_w} a_w={a_w} o_w/h={o_w/o_h:.3f} r_w/h={r_w/r_h:.3f}"
    )


def build_family(src_path, var_dir, static_dir, is_italic=False):
    style_tag = "Italic" if is_italic else "Regular"

    # 1. Engineer full variable TTF for desktop install
    vf_ttf = TTFont(src_path)
    engineer_font(vf_ttf, is_italic=is_italic)
    if "meta" in vf_ttf:
        del vf_ttf["meta"]
    rebrand_name_table(vf_ttf, is_italic=is_italic)
    ttf_out = var_dir / f"AryanSans-{style_tag}.ttf"
    vf_ttf.save(ttf_out)
    verify_font(ttf_out, is_italic=is_italic)

    # 2. Build subsetted variable WOFF2 for web
    vf_woff2 = TTFont(src_path)
    engineer_font(vf_woff2, is_italic=is_italic)
    opts = Options()
    opts.layout_features = [
        "kern", "liga", "ccmp", "locl",
        "tnum", "lnum", "pnum", "frac", "sups", "subs", "case", "ordn",
    ]
    opts.name_IDs = ["*"]
    opts.name_legacy = True
    opts.drop_tables += ["meta"]
    opts.flavor = "woff2"

    sub = Subsetter(opts)
    sub.populate(unicodes=UNICODES)
    sub.subset(vf_woff2)
    rebrand_name_table(vf_woff2, is_italic=is_italic)

    woff2_out = var_dir / f"AryanSans-{style_tag}.woff2"
    vf_woff2.save(woff2_out)
    verify_font(woff2_out, is_italic=is_italic)

    # 3. Instantiate static desktop TTF weights (300..700)
    for w_val, w_name in STATIC_WEIGHTS:
        sf = TTFont(ttf_out)
        instantiateVariableFont(sf, {"wght": float(w_val)}, inplace=True)
        if "STAT" in sf:
            del sf["STAT"]

        # Update OS/2 and head style flags cleanly
        sf["OS/2"].usWeightClass = w_val
        fs = sf["OS/2"].fsSelection
        fs &= ~(0x01 | 0x20 | 0x40)  # clear ITALIC, BOLD, REGULAR
        if is_italic:
            fs |= 0x01
        if w_val == 700:
            fs |= 0x20
        if not is_italic and w_val != 700:
            fs |= 0x40
        sf["OS/2"].fsSelection = fs

        mac = sf["head"].macStyle
        mac &= ~(0x01 | 0x02)
        if w_val == 700:
            mac |= 0x01
        if is_italic:
            mac |= 0x02
        sf["head"].macStyle = mac

        rebrand_name_table(sf, is_italic=is_italic, weight_name=w_name, weight_val=w_val)

        if w_val == 400 and is_italic:
            fname = "AryanSans-Italic.ttf"
        else:
            fname = f"AryanSans-{w_name}{'Italic' if is_italic else ''}.ttf"
        static_out = static_dir / fname
        sf.save(static_out)
        verify_font(static_out, is_italic=is_italic, weight_val=w_val)


def main():
    parser = argparse.ArgumentParser(description="Build Aryan Sans font bundle.")
    parser.add_argument("--src-dir", type=Path, default=ROOT / "sources")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "fonts")
    args = parser.parse_args()

    var_dir = args.out_dir / "variable"
    static_dir = args.out_dir / "static"
    var_dir.mkdir(parents=True, exist_ok=True)
    static_dir.mkdir(parents=True, exist_ok=True)

    build_family(args.src_dir / "Geist-Regular-VF.ttf", var_dir, static_dir, is_italic=False)
    build_family(args.src_dir / "Geist-Italic-VF.ttf", var_dir, static_dir, is_italic=True)

    ofl_src = args.src_dir / "OFL.txt"
    if ofl_src.exists():
        shutil.copyfile(ofl_src, ROOT / "LICENSE")


if __name__ == "__main__":
    main()
