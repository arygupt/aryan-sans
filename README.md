# Aryan Sans

A custom Swiss neo-grotesque variable sans-serif typeface (`wght` 300–700, Roman + 12° Italic), derived from [Geist](https://github.com/vercel/geist-font) under the SIL Open Font License 1.1.

## Files

- `fonts/variable/` — variable web (`woff2`, subsetted) and desktop (`ttf`, full glyph set) fonts covering weights 300–700
- `fonts/static/` — static desktop `ttf` files for Light (300), Regular (400), Medium (500), SemiBold (600), and Bold (700) in Roman and Italic
- `css/aryan-sans.css` — ready-to-use `@font-face` rules
- `scripts/build.py` — reproducible `fontTools` build script

## Usage

### Web

Copy `fonts/variable/AryanSans-Regular.woff2` and `fonts/variable/AryanSans-Italic.woff2` into your static assets and declare `@font-face`:

```css
@font-face {
  font-family: 'Aryan Sans';
  font-style: normal;
  font-weight: 300 700;
  font-display: swap;
  src: url('/fonts/AryanSans-Regular.woff2') format('woff2');
}

@font-face {
  font-family: 'Aryan Sans';
  font-style: italic;
  font-weight: 300 700;
  font-display: swap;
  src: url('/fonts/AryanSans-Italic.woff2') format('woff2');
}
```

### Desktop

Install the variable `.ttf` files from `fonts/variable/` (or the static weights in `fonts/static/` for apps without variable font support).

## Optical Tuning

Built programmatically from Geist Variable in `scripts/build.py`:

- **Baked alternates**: no-tail `a` (`ss01`), straight `l` (`ss03`), and round dots (`ss08`) mapped directly into `cmap`
- **Proportions**: lowercase x-height lowered from `530` to `515` (`0.725` cap ratio, shear-preserving on italic ascenders), lowercase `r` shoulder extended `+18u`
- **Width & rhythm**: `1.016×` horizontal scaling across `glyf`, `gvar`, `hmtx`, `HVAR`, and `GPOS`, paired with `-2u` per-side sidebearing adjustment and synchronized tabular numerals
- **Weight curve**: monotonic `avar` curve mapping CSS `300–700` to stem-compensated optical weights

## Build from Source

```sh
uv run --with fonttools --with brotli python3 scripts/build.py
```

## License

Licensed under the [SIL Open Font License 1.1](LICENSE). Derived from Geist by Vercel.
