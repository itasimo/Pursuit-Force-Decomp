#!/usr/bin/env python3
"""Convert every Pursuit Force audio format to WAV, keeping names and loop points.

Inputs (files or directories, searched recursively):
  .VIB + .VDB   sound banks (SFX, speech)          -> one WAV per named sound
  .eva + .vbf   vehicle engine banks                -> one WAV per engine layer
  .VAG          single Sony PS-ADPCM sounds          -> WAV
  .at3          ATRAC3plus music / briefings         -> WAV (needs ffmpeg on PATH)
  .pmf          cutscene movies: audio track only    -> WAV (needs ffmpeg on PATH)

Loop points are written as a standard RIFF 'smpl' chunk (read by Audacity,
vgmstream, most samplers and engines). A manifest.json lists every output
with its source, sample rate, loop and bank metadata.

Usage: audio2wav.py INPUT [INPUT ...] -o OUTDIR

------------------------------------------------------------------------------
File formats (all little-endian unless noted)

PS-ADPCM (VAG body): 16-byte frames of 28 mono samples.
  byte 0: shift (low nibble) | predictor (high nibble)
  byte 1: flags, values seen in this game:
          0 normal, 1 end (one more tail frame follows), 7 silent end frame,
          6 loop start, 2 inside loop, 3 loop end -> jump back to loop start
  14 bytes: 28 4-bit samples, low nibble first

.VIB  (index for .VDB)
  0x00 "VIB\\0", u32 1, u32 (always 1; probably the count of the trailing
       bank record below), u32 sound count N
  0x10 N x 52 bytes: u32 unknown, char[32] name, u32 offset, u32 size,
                     u32 sample rate, f32 volume
       (names are cut at 31 characters, so long ones lose their extension)
  then u32 count + count x 40 bytes: char[32] category, u32, f32
  then one more 40-byte record naming the bank ("Environment", "Speech",
  "Common"; not used here)

.eva  (index for .vbf, one per vehicle)
  0x00 u32 layer count N, u32 8 (header size)
  0x08 N x 200 bytes: i32 -1, u32 offset, u32 size, u32 sample rate,
                      u8 unknown (not a loop flag: every layer loops in its
                      ADPCM data), u8 1, u16 junk, ... (pitch/volume curves,
                      see docs/formats/audio.md)
  then float curve data

.VAG  0x00 "VAGp", 0x0C u32 BE data size, 0x10 u32 BE sample rate,
      0x20 char[16] name, 0x30 ADPCM data

.at3  RIFF WAVE, ATRAC3plus. 'fact' = (sample count, encoder delay);
      optional 'smpl' loop in delay-included sample positions.

.pmf  "PSMF" header, u32 BE stream offset at 0x08, then MPEG-PS. ffmpeg reads
      the H.264 video but not the audio: it is ATRAC3plus in private stream 1
      (0xBD) packets, each payload = 4-byte private header + a byte stream of
      frames, frame = 8-byte header (0F D0, u16 BE config, 4 x 00) + data.
      config: channels = (cfg >> 10) & 7, rate index = cfg >> 13
      (0 = 32000, 1 = 44100, 2 = 48000), frame size = (cfg & 0x3FF) * 8 + 8.
      The frames are rewrapped as an ATRAC3plus RIFF and decoded by ffmpeg.
"""
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

COEF = [(0, 0), (60, 0), (115, -52), (98, -55), (122, -60)]


# --------------------------------------------------------------------------
# PS-ADPCM

def decode_adpcm(data):
    """Decode PS-ADPCM. Returns (int16 samples, loop) where loop is
    (start, end) in samples (end inclusive) or None.

    Verified against the uncompressed originals the game ships next to its
    .VAG files (Data/Sounds/*/*.wav): identical length, 37-62 dB SNR.
     - every sound starts with an all-zero frame added by Sony's encoder; it is
       not part of the original audio and is dropped
     - the frame after the end-flag frame is still original audio (fade tail),
       so all frames in the given size are decoded
     - only flag 6 (loop start) / 3 (loop end) mark loops; flag 7 on a final
       frame is the encoder's silent end marker, not a loop
    """
    out = []
    h1 = h2 = 0
    loop_start = loop_end = None
    skip = 28 if data[:16] == bytes(16) else 0
    for p in range(0, len(data) - 15, 16):
        hdr, flags = data[p], data[p + 1]
        frame_start = p // 16 * 28 - skip
        if flags == 6 and loop_start is None:
            loop_start = max(0, frame_start)
        elif flags == 3 and loop_start is not None and loop_end is None:
            loop_end = frame_start + 27
        shift, pred = hdr & 0xF, min(hdr >> 4, 4)
        f0, f1 = COEF[pred]
        for b in data[p + 2:p + 16]:
            for nib in (b & 0xF, b >> 4):
                s = (nib - 16 if nib & 8 else nib) << 12
                # truncating division (not >>) matches ffmpeg's adpcm_psx bit-exactly
                s = (s >> shift) + int((h1 * f0 + h2 * f1) / 64)
                s = max(-32768, min(32767, s))
                out.append(s)
                h2, h1 = h1, s
    out = out[skip:]
    if loop_start is not None and loop_end is None:
        loop_end = len(out) - 1  # loop start without end marker: loop to the end
    loop = (loop_start, loop_end) if loop_start is not None else None
    return out, loop


# --------------------------------------------------------------------------
# WAV output

def write_wav(path, pcm, rate, channels=1, loop=None):
    """pcm: bytes of s16le interleaved, or a list of int16 (mono)."""
    if not isinstance(pcm, (bytes, bytearray)):
        pcm = struct.pack(f"<{len(pcm)}h", *pcm)
    chunks = [b"fmt " + struct.pack("<IHHIIHH", 16, 1, channels, rate,
                                    rate * 2 * channels, 2 * channels, 16)]
    if loop:
        start, end = loop
        smpl = struct.pack("<9I", 0, 0, 1000000000 // rate, 60, 0, 0, 0, 1, 0)
        smpl += struct.pack("<6I", 0, 0, start, end, 0, 0)
        chunks.append(b"smpl" + struct.pack("<I", len(smpl)) + smpl)
    chunks.append(b"data" + struct.pack("<I", len(pcm)) + pcm)
    body = b"".join(chunks)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WAVE" + body)


def safe_name(name):
    name = os.path.splitext(name.replace("\\", "/"))[0]
    return "/".join(p for p in name.split("/") if p not in ("", ".", ".."))


# --------------------------------------------------------------------------
# Format handlers. Each yields (relative output path, info dict, writer args).

def parse_vib(buf):
    magic, _one, _ncat, n = struct.unpack_from("<4sIII", buf, 0)
    if magic != b"VIB\0":
        raise ValueError("not a VIB file")
    ents = []
    for i in range(n):
        unk, name, off, size, rate, vol = struct.unpack_from("<I32sIIIf", buf, 16 + i * 52)
        ents.append(dict(name=name.split(b"\0")[0].decode("latin-1"), offset=off,
                         size=size, rate=rate, volume=round(vol, 4), unknown=unk))
    pos = 16 + n * 52
    cats = []
    if pos + 4 <= len(buf):
        (nc,) = struct.unpack_from("<I", buf, pos)
        for i in range(nc):
            o = pos + 4 + i * 40
            if o + 40 > len(buf):
                break
            name, val, f = struct.unpack_from("<32sIf", buf, o)
            cats.append(dict(name=name.split(b"\0")[0].decode("latin-1"), value=val, volume=round(f, 4)))
    return ents, cats


def handle_vib(path, rel):
    base = os.path.splitext(path)[0]
    vdb = next((base + e for e in (".VDB", ".vdb") if os.path.exists(base + e)), None)
    ents, cats = parse_vib(open(path, "rb").read())
    if not vdb:
        yield None, dict(source=rel, error="data file .VDB missing (probably inside ALL.PAK)",
                         sounds=[e["name"] for e in ents]), None
        return
    data = open(vdb, "rb").read()
    bank = os.path.splitext(rel)[0]
    for e in ents:
        samples, loop = decode_adpcm(data[e["offset"]:e["offset"] + e["size"]])
        out = f"{bank}/{safe_name(e['name'])}.wav"
        info = dict(source=rel, name=e["name"], rate=e["rate"], volume=e["volume"],
                    loop=loop, samples=len(samples))
        yield out, info, (samples, e["rate"], 1, loop)


def handle_eva(path, rel):
    base = os.path.splitext(path)[0]
    vbf = next((base + e for e in (".vbf", ".VBF") if os.path.exists(base + e)), None)
    buf = open(path, "rb").read()
    (n,) = struct.unpack_from("<I", buf, 0)
    if not vbf:
        yield None, dict(source=rel, error=".vbf missing"), None
        return
    data = open(vbf, "rb").read()
    bank = os.path.splitext(rel)[0]
    for i in range(n):
        r = 8 + i * 200
        marker, off, size, rate = struct.unpack_from("<iIII", buf, r)
        samples, loop = decode_adpcm(data[off:off + size])
        out = f"{bank}/{os.path.basename(bank)}_{i:02d}.wav"
        info = dict(source=rel, layer=i, rate=rate, eva_byte_0x10=buf[r + 16],
                    loop=loop, samples=len(samples))
        yield out, info, (samples, rate, 1, loop)


def handle_vag(path, rel):
    buf = open(path, "rb").read()
    if buf[:4] != b"VAGp":
        raise ValueError("not a VAG file")
    size, rate = struct.unpack_from(">II", buf, 0x0C)
    name = buf[0x20:0x30].split(b"\0")[0].decode("latin-1")
    samples, loop = decode_adpcm(buf[0x30:0x30 + size])
    yield os.path.splitext(rel)[0] + ".wav", dict(source=rel, name=name, rate=rate, loop=loop,
                                                  samples=len(samples)), (samples, rate, 1, loop)


def riff_chunks(buf):
    pos, out = 12, {}
    while pos + 8 <= len(buf):
        t, n = struct.unpack_from("<4sI", buf, pos)
        out[t] = buf[pos + 8:pos + 8 + n]
        pos += 8 + n + (n & 1)
    return out


def ffmpeg_pcm(path, channels):
    """Decode any ffmpeg-readable file to s16le bytes."""
    with tempfile.TemporaryDirectory() as td:
        raw = os.path.join(td, "out.raw")
        subprocess.run(["ffmpeg", "-loglevel", "fatal", "-y", "-i", path, "-f", "s16le",
                        "-ac", str(channels), raw], check=True)
        return open(raw, "rb").read()


def handle_at3(path, rel):
    if not shutil.which("ffmpeg"):
        yield None, dict(source=rel, error="ffmpeg not found; .at3 needs ffmpeg"), None
        return
    ch = riff_chunks(open(path, "rb").read())
    channels, rate = struct.unpack_from("<HI", ch[b"fmt "], 2)
    length, delay = struct.unpack_from("<II", ch[b"fact"], 0)
    loop = None
    if b"smpl" in ch:
        (nloops,) = struct.unpack_from("<I", ch[b"smpl"], 28)
        if nloops:
            ls, le = struct.unpack_from("<II", ch[b"smpl"], 36 + 8)
            # smpl positions include the encoder delay; output has it trimmed
            loop = (max(0, ls - delay), min(length - 1, le - delay))
    pcm = ffmpeg_pcm(path, channels)
    fsz = 2 * channels
    pcm = pcm[delay * fsz:(delay + length) * fsz]
    info = dict(source=rel, rate=rate, channels=channels, loop=loop, samples=len(pcm) // fsz,
                encoder_delay=delay)
    yield os.path.splitext(rel)[0] + ".wav", info, (pcm, rate, channels, loop)


ATRAC3PLUS_GUID = bytes.fromhex("bfaa23e958cb7144a119fffa01e4ce62")


def pmf_audio_frames(buf):
    """Return (config, concatenated ATRAC3plus frame data) from a PSMF movie."""
    if buf[:4] != b"PSMF":
        raise ValueError("not a PSMF file")
    p = struct.unpack_from(">I", buf, 8)[0]
    stream = bytearray()
    while p + 6 <= len(buf):
        if buf[p:p + 3] != b"\0\0\1":
            p += 1
            continue
        sid = buf[p + 3]
        if sid == 0xBA:  # MPEG-2 pack header
            p += 14 + (buf[p + 13] & 7)
            continue
        if sid == 0xB9:  # end code
            break
        (ln,) = struct.unpack_from(">H", buf, p + 4)
        if sid == 0xBD:
            pkt = buf[p + 6:p + 6 + ln]
            stream += pkt[3 + pkt[2]:][4:]
        p += 6 + ln
    frames, q, cfg = bytearray(), 0, None
    while q + 8 <= len(stream):
        if stream[q:q + 2] != b"\x0f\xd0":
            q += 1
            continue
        (cfg,) = struct.unpack_from(">H", stream, q + 2)
        size = (cfg & 0x3FF) * 8 + 8
        frames += stream[q + 8:q + 8 + size]
        q += 8 + size
    return cfg, bytes(frames)


def handle_pmf(path, rel):
    if not shutil.which("ffmpeg"):
        yield None, dict(source=rel, error="ffmpeg not found; .pmf audio needs ffmpeg"), None
        return
    cfg, frames = pmf_audio_frames(open(path, "rb").read())
    if cfg is None:
        yield None, dict(source=rel, error="no audio track"), None
        return
    channels = (cfg >> 10) & 7
    rate = {0: 32000, 1: 44100, 2: 48000}[cfg >> 13]
    block = (cfg & 0x3FF) * 8 + 8
    fmt = struct.pack("<HHIIHHHHI", 0xFFFE, channels, rate, block * rate // 2048, block, 0,
                      34, 2048, 3 if channels == 2 else 4)
    fmt += ATRAC3PLUS_GUID + struct.pack("<H", 1) + struct.pack(">H", cfg) + bytes(8)
    body = b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt
    body += b"data" + struct.pack("<I", len(frames)) + frames
    with tempfile.TemporaryDirectory() as td:
        at3 = os.path.join(td, "movie.at3")
        with open(at3, "wb") as f:
            f.write(b"RIFF" + struct.pack("<I", len(body)) + body)
        pcm = ffmpeg_pcm(at3, channels)
    info = dict(source=rel, rate=rate, channels=channels, loop=None,
                samples=len(pcm) // (2 * channels), note="audio track of a PSMF movie")
    yield os.path.splitext(rel)[0] + ".wav", info, (pcm, rate, channels, None)


HANDLERS = {".vib": handle_vib, ".eva": handle_eva, ".vag": handle_vag, ".at3": handle_at3,
            ".pmf": handle_pmf}


def collect(inputs):
    for inp in inputs:
        if os.path.isdir(inp):
            root = inp
            for d, _, fs in sorted(os.walk(inp)):
                for f in sorted(fs):
                    if os.path.splitext(f)[1].lower() in HANDLERS:
                        p = os.path.join(d, f)
                        yield p, os.path.relpath(p, root)
        elif os.path.splitext(inp)[1].lower() in HANDLERS:
            yield inp, os.path.basename(inp)
        else:
            print(f"skip {inp}: unsupported (.vbf/.VDB are read via their .eva/.VIB index)")


def main(argv):
    if "-o" not in argv or len(argv) < 3:
        print(__doc__)
        return 1
    i = argv.index("-o")
    outdir, inputs = argv[i + 1], argv[:i] + argv[i + 2:]
    manifest, written, errors = [], 0, 0
    for path, rel in collect(inputs):
        try:
            for out, info, args in HANDLERS[os.path.splitext(path)[1].lower()](path, rel):
                if out is None:
                    print(f"warn {rel}: {info['error']}")
                    errors += 1
                else:
                    write_wav(os.path.join(outdir, out), *args)
                    info["output"] = out
                    written += 1
                manifest.append(info)
        except Exception as e:  # keep going; report at the end
            print(f"FAIL {rel}: {e}")
            errors += 1
            manifest.append(dict(source=rel, error=str(e)))
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    print(f"wrote {written} WAV files to {outdir} ({errors} warnings), manifest.json included")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
