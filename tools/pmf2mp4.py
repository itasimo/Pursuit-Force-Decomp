#!/usr/bin/env python3
"""Convert Pursuit Force cutscenes (.pmf) to MP4.

The H.264 video (480x272, 29.97 fps) is copied without re-encoding. ffmpeg
cannot decode the PSMF ATRAC3plus audio track, so the audio is taken from the
WAV that audio2wav.py already wrote (out/audio/USRDIR/MOVIES/<name>.wav) and
encoded to AAC. Without that WAV the MP4 is silent.

.pmf: "PSMF" header, u32 BE offset of the MPEG-PS stream at 0x08.

Usage: pmf2mp4.py MOVIE.pmf [...] -o OUTDIR [--audio AUDIODIR]
"""
import os
import shutil
import struct
import subprocess
import sys


def main(argv):
    if "-o" not in argv or not shutil.which("ffmpeg"):
        print(__doc__ if "-o" not in argv else "ffmpeg not found on PATH")
        return 1
    args = list(argv)
    i = args.index("-o")
    outdir = args[i + 1]
    del args[i:i + 2]
    audiodir = os.path.join("out", "audio", "USRDIR", "MOVIES")
    if "--audio" in args:
        i = args.index("--audio")
        audiodir = args[i + 1]
        del args[i:i + 2]
    os.makedirs(outdir, exist_ok=True)
    fails = 0
    for src in args:
        name = os.path.splitext(os.path.basename(src))[0]
        with open(src, "rb") as f:
            head = f.read(12)
        if head[:4] != b"PSMF":
            print(f"{src}: not a PSMF file")
            fails += 1
            continue
        skip = struct.unpack_from(">I", head, 8)[0]
        wav = os.path.join(audiodir, name + ".wav")
        cmd = ["ffmpeg", "-loglevel", "error", "-y",
               "-skip_initial_bytes", str(skip), "-f", "mpeg", "-i", src]
        if os.path.exists(wav):
            cmd += ["-i", wav, "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "128k"]
        else:
            cmd += ["-map", "0:v:0"]
        cmd += ["-c:v", "copy", "-movflags", "+faststart", os.path.join(outdir, name + ".mp4")]
        r = subprocess.run(cmd)
        print(f"{name}: {'ok' if r.returncode == 0 else 'FAILED'}{'' if os.path.exists(wav) else ' (no audio wav)'}")
        fails += r.returncode != 0
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
