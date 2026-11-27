# Exit Zero

Source for [exit-zero.dev](https://exit-zero.dev) — measured notes on tools that
report success and are wrong.

Every page states how its claim was measured and links the source. Nothing is
published that could let anyone attack a system they do not own.

## Build

```
python build.py            # writes ./docs
python build.py --servir   # writes ./docs and serves it on :8000
```

Python 3.9+, standard library only. No dependencies, no build toolchain.

- `contenido/*.md` — the pages. Header keys: `titulo`, `descripcion`, `fecha`,
  `slug`, and `tipo: pagina` to keep a page out of the index.
- `config.json` — site name, domain, AdSense ids.
- `docs/` — generated output, served by GitHub Pages. Do not edit by hand.
