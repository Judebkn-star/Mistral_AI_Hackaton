# Assembles the Sentinelle trailer: video pieces cut to the narration, music bed underneath.
import os, subprocess

FPS = 30
A = "assets"; C = "clips"; W = "work"
os.makedirs(W, exist_ok=True)

def run(*args):
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], check=True)

# (source, start, end, target_seconds). target stretches/compresses playback speed.
def piece(src, start, end, target):
    return (src, start, end, target)

# Blocks: list of video pieces, plus the narration span [n0, n1] that starts at the block start.
BLOCKS = [
    ([piece(f"{C}/c0_time.mp4", 0, 4.8, 4.8)], None),
    ([piece(f"{A}/shot1_phone.mp4", 0, 5.05, 7.0), piece(f"{C}/c1_noise.mp4", 0, 5.6, 5.6), piece(f"{A}/shot2_alerts.mp4", 0, 5.05, 7.25)], (0, 19.05)),
    ([piece(f"{C}/c2_whatif.mp4", 0, 4.66, 4.66)], (19.05, 22.17)),
    ([piece(f"{C}/01_hero.mp4", 0, 8.76, 8.76)], (22.17, 25.33)),
    ([piece(f"{C}/03_room.mp4", 0, 7.13, 9.5), piece(f"{C}/02_tour.mp4", 7.6, 15.4, 10.3)], (25.33, 44.6)),
    ([piece(f"{C}/c3_outage.mp4", 0, 3.8, 3.8)], None),
    ([piece(f"{C}/04_incident.mp4", 0, 7.5, 7.5)], (44.6, 52.0)),
    ([piece(f"{C}/04_incident.mp4", 7.5, 21.2, 19.9)], (52.0, 71.95)),
    ([piece(f"{C}/c4_yes.mp4", 0, 4.8, 4.8)], (71.95, 75.9)),
    ([piece(f"{C}/05_phone.mp4", 1.5, 6.5, 5.0)], (75.9, 79.15)),
    ([piece(f"{C}/02_tour.mp4", 17.0, 23.4, 7.4), piece(f"{C}/06_resolved.mp4", 0, 6.13, 6.8)], (79.15, 92.9)),
    ([piece(f"{C}/02_tour.mp4", 28.4, 31.9, 3.5)], None),
    ([piece(f"{C}/c5_numbers.mp4", 0, 5.6, 5.6), piece(f"{C}/02_tour.mp4", 1.8, 7.6, 5.8), piece(f"{C}/07_dashboard.mp4", 0, 5.2, 5.2)], (92.9, 108.4)),
    ([piece(f"{C}/07_dashboard.mp4", 5.2, 12.1, 6.9)], None),
    ([piece(f"{A}/shot3_dawn.mp4", 0, 5.05, 5.05)], (108.4, 111.05)),
    ([piece(f"{C}/c6_end.mp4", 0, 9.0, 9.0)], (111.05, 117.6)),
]

parts, narr, t = [], [], 0.0
for bi, (pieces, span) in enumerate(BLOCKS):
    if span:
        narr.append((t, span[0], span[1]))
    for pi, (src, s, e, target) in enumerate(pieces):
        out = f"{W}/p{bi:02d}_{pi}.mp4"
        k = target / (e - s)
        run("-ss", str(s), "-t", str(e - s), "-i", src, "-an",
            "-vf", f"scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=0x141416,setpts={k:.4f}*PTS,fps={FPS},format=yuv420p",
            "-t", f"{target:.3f}", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", out)
        parts.append(out)
        t += target
total = t
print(f"total {total:.1f}s")

with open(f"{W}/list.txt", "w") as f:
    f.write("\n".join(f"file '{os.path.abspath(p)}'" for p in parts))
run("-f", "concat", "-safe", "0", "-i", f"{W}/list.txt", "-c", "copy", f"{W}/video.mp4")

# Narration: each span cut from the voice track and delayed to its block start. Music ducked under the voice.
inputs = ["-i", f"{W}/video.mp4", "-i", f"{A}/music.mp3"]
filt = [f"[1:a]atrim=0:{total:.2f},volume=0.32,afade=t=in:d=1.5,afade=t=out:st={total-4:.2f}:d=4[mus]"]
labels = []
for i, (at, n0, n1) in enumerate(narr):
    inputs += ["-i", f"{A}/narration.mp3"]
    filt.append(f"[{i+2}:a]atrim={n0}:{n1},asetpts=PTS-STARTPTS,adelay={int(at*1000)}|{int(at*1000)},volume=1.6[n{i}]")
    labels.append(f"[n{i}]")
filt.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0[voice]")
filt.append("[voice]asplit[v1][v2]")
filt.append("[mus][v2]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=400[ducked]")
filt.append("[ducked][v1]amix=inputs=2:normalize=0,alimiter=limit=0.95[aout]")
run(*inputs, "-filter_complex", ";".join(filt), "-map", "0:v", "-map", "[aout]",
    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.2f}", "Sentinelle_trailer.mp4")
print("Sentinelle_trailer.mp4")
