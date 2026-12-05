# Turns a screencast folder (frames + stamps.json) into a 1280x720/30fps clip at real speed.
import json, subprocess, sys, os
seg, out = sys.argv[1], sys.argv[2]
d = json.load(open(os.path.join(seg, "stamps.json")))
st = d["stamps"]
lines = []
for i, (f, t) in enumerate(st):
    # last frame holds until the recorded wall time, so static screens keep their length
    nxt = st[i + 1][1] if i + 1 < len(st) else max(t + 0.1, st[0][1] + d.get("wall", 0))
    lines += [f"file '{os.path.abspath(os.path.join(seg, f))}'", f"duration {max(nxt - t, 0.001):.4f}"]
lines.append(f"file '{os.path.abspath(os.path.join(seg, st[-1][0]))}'")
lst = out + ".txt"; open(lst, "w").write("\n".join(lines))
phone = "phone" in seg
card = "card_frames" in seg
vf = "scale=1280:720" if card else ("crop=390:520:0:170,scale=-2:720,pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=0x141416" if phone
      else "scale=1280:720")
subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                "-vf", vf + ",fps=30,format=yuv420p", "-c:v", "libx264", "-crf", "18", out], check=True)
print(out)
