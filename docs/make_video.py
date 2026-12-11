"""Build the Pool Lab demo video from the two captured frames (no screen recorder here).

30 seconds, 1280x630, slow push-in on each frame, captions burned in.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
FR = HERE / "frames"
OUT = HERE / "poollab-demo.mp4"
FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"

CAPTIONS = [
    (0.0, 7.6, "Pool Lab — one written rule, 30 Solana pools"),
    (7.6, 15.0, "Median cost drag 9.5pp: that part is a fee bill, not a call"),
    (15.0, 22.4, "22 of 30 pools: the rule beat holding — barely, after fees"),
    (22.4, 30.0, "Every number recomputed from the snapshot — verify.py PASS"),
]


def seg(img: Path, dur: float, tag: str) -> Path:
    out = HERE / f"_seg_{tag}.mp4"
    vf = (
        "scale=1280:-2,"
        "zoompan=z='min(zoom+0.0006,1.08)':d=%d:s=1280x630:fps=25,"
        "format=yuv420p" % int(dur * 25)
    )
    cmd = ["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(img), "-t", str(dur),
           "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", str(out)]
    subprocess.run(cmd, check=True)
    return out


def main() -> int:
    segs = [seg(FR / "a.png", 15.0, "a"), seg(FR / "b.png", 15.0, "b")]
    lst = HERE / "_concat.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in segs))
    base = HERE / "_base.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
                    "-i", str(lst), "-c", "copy", str(base)], check=True)

    filters = []
    for start, end, text in CAPTIONS:
        safe = text.replace(":", r"\:").replace("'", r"\'").replace("%", r"\%")
        filters.append(
            f"drawtext=fontfile={FONT}:text='{safe}':fontcolor=white:fontsize=30:"
            f"x=(w-text_w)/2:y=h-72:box=1:boxcolor=black@0.65:boxborderw=16:"
            f"enable='between(t,{start},{end})'"
        )
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(base), "-vf", ",".join(filters),
           "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", str(OUT)]
    subprocess.run(cmd, check=True)
    for f in [*segs, lst, base]:
        Path(f).unlink(missing_ok=True)
    print(OUT, OUT.stat().st_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
