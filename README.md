# Robot Bread

A friendly little kitchen robot, dusted head to toe in flour, proudly
hoisting a comically lopsided sourdough over its head. The loaf leans,
sags over the edge of the tray, and sheds crumbs — the robot, beaming,
has planted a tiny victory flag in it anyway.

## How it works

`main.py` is a self-contained procedural illustration written against the
Python standard library only (no Pillow, no network, no assets). It
rasterises the scene by hand — scanline-filled ellipses, polygons and
Catmull-Rom blobs — at 2x supersampling, box-downsamples to 1024x1024,
and encodes the PNG with `zlib`/`struct`. A fixed random seed makes the
output byte-identical on every run.

## Run

```sh
python3 main.py
```

Writes `entry.png` (1024x1024) to `$MAKEFUN_OUTPUT_DIR` when that
environment variable is set, otherwise beside `main.py`.

## License

MIT — see `LICENSE`.
