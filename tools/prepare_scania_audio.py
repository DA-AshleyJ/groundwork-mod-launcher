"""Master six recorded Scania R770 V8 cues and pack an audio-free Scania tractor.

Jase Drives South Australia, Creative Commons Attribution, see CREDITS.md
https://creativecommons.org/licenses/by/4.0/
Exterior https://www.youtube.com/watch?v=qWKmaeYFO2E
Cab https://www.youtube.com/watch?v=NFCaVLF-fGw
Both source files are format 251 (WebM Opus). All source edits are offline.
Windows reference tools Python 3.14.7, numpy 2.5.5, scipy 1.18.1, imageio-ffmpeg 0.8.2
and its bundled FFmpeg 9.0.2. Run from the project root with the two source files.
python tools/prepare_scania_audio.py qWKmaeYFO2E.webm NFCaVLF-fGw.webm ORIGINAL.gwsvehicle NEW.gwsvehicle
"""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import wave

import imageio_ffmpeg
import numpy as np
from scipy import signal
from scipy.ndimage import uniform_filter1d

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Vehicle Mod Loader"))
from vehicle_package import pack_vehicle, read_package


RATE = 48000
EXTERIOR = "c8767d2bfbad5481fa25a91f1ed7b64ee41caab45e462d08a0ce8e3e791c8d8d"
INTERIOR = "13a8cffd8ff8b8657f67723d902a91a58a404ece342a2efe50e911b8cce2aa42"


def decode(source, expected):
    if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Wrong source audio for {source.name}")
    return np.frombuffer(subprocess.check_output([
        imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-loglevel", "error", "-i", str(source),
        "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"
    ]), "<i2")


def level(samples, mode="reflect"):
    # Two moving averages give smooth gain changes. Use wrap at the finished seam.
    energy = samples ** 2
    for _ in range(2):
        energy = uniform_filter1d(energy, RATE // 4, mode=mode)
    return samples / np.sqrt(np.maximum(energy, 1e-12))


def take(source, start, end, *, speed=None, cab_idle=False, outside_idle=False, drive=False):
    samples = source[round(start * RATE):round(end * RATE)] / 32768
    highpass = signal.butter(3, 27 if cab_idle else 24, "highpass", fs=RATE, output="sos")
    samples = signal.sosfiltfilt(highpass, samples)
    if outside_idle:
        # Remove a high-pitched whine in the second idle take.
        notch = signal.butter(4, (255, 365), "bandstop", fs=RATE, output="sos")
        samples = signal.sosfiltfilt(notch, samples)
    if drive:
        # Temper tyre rumble in the cab, bring forward the motor and turbo.
        shelf = signal.butter(2, 260, "highpass", fs=RATE, output="sos")
        samples += 1.3 * signal.sosfiltfilt(shelf, samples)
    # Suppress one-off transients (particularly the indicator ticking at idle)
    # without introducing a test tone or replacing the natural firing pattern.
    bins = 2048
    freq, _, stft = signal.stft(samples, nperseg=bins, noverlap=3*bins//4)
    magnitude = np.abs(stft)
    limit = np.median(magnitude, axis=1, keepdims=True) * (.98 if cab_idle else 2.2 if outside_idle else 4.5)
    stft *= np.minimum(1, limit / np.maximum(magnitude, 1e-12))
    if outside_idle and start > 20:
        # Balance the mid-range across the two stops. The exterior microphone
        # picked up extra road noise and a 630 Hz harmonic at the second stop.
        db = np.interp(freq * RATE, [0, 180, 230, 410, 525, 630, 720, 1150, 1800, 4200, 8000],
                       [0, 0, -2, -2, -4, -8, -4, -2, 2, 2, 0])
        stft *= 10 ** (db[:, None] / 20)
    _, filtered = signal.istft(stft, nperseg=bins, noverlap=3*bins//4)
    samples = filtered[:len(samples)]
    if speed:
        # Cancel slow changes in road speed measured from the engine harmonics.
        # Preserve small natural variations between firing cycles.
        first, last = speed
        grid = np.arange(len(samples))
        phase = np.cumsum(np.linspace(first, last, len(samples))) / ((first + last) / 2)
        samples = np.interp(grid + 1, phase, samples)
    return level(samples)[1200:-1200]


def join(first, second=None):
    """Match engine phase by correlation, then compensate for shared energy."""
    close_loop = second is None
    if close_loop:
        second = first
    n = int(.22 * RATE)
    tail = first[-n:]
    front = second[:n + int(.14 * RATE)]
    correlation = signal.correlate(front, tail, mode="valid", method="fft")
    energy = np.cumsum(np.r_[0, front ** 2])
    score = correlation / np.sqrt((tail @ tail) * (energy[n:] - energy[:-n]))
    offset = np.argmax(score)
    head = front[offset:offset+n]
    theta = np.linspace(0, np.pi / 2, n)
    a, b = np.cos(theta), np.sin(theta)
    overlap = (a * tail + b * head) / np.sqrt(1 + 2*a*b*score[offset])
    if close_loop:
        return np.concatenate((first[offset+n:-n], overlap))
    return np.concatenate((first[:-n], overlap, second[offset+n:]))


def render(path, samples, gain):
    loop = level(join(samples), mode="wrap")
    loop -= loop.mean()
    # Smooth peaks only above the knee. Avoid hard clipping and abrupt gain steps.
    amp = np.abs(loop * gain)
    limited = np.minimum(amp, .76) + .16 * np.tanh(np.maximum(amp - .76, 0) / .16)
    pcm = np.rint(np.sign(loop) * limited * 32767).astype("<i2")
    # Check the actual quantised output. Reject gain surges and joins that
    # are unusually abrupt compared to the surrounding engine waveform.
    audio = pcm.astype(float) / 32768
    quarter = RATE // 4
    blocks = audio[:len(audio)//quarter*quarter].reshape(-1, quarter)
    rms = np.sqrt(np.mean(blocks**2, axis=1))
    if not .14 < np.sqrt(np.mean(audio**2)) < .19 or 20*np.log10(max(rms)/min(rms)) > 1:
        raise ValueError(f"Unstable level in {path.name}")
    if abs(audio[0]-audio[-1]) > 3*np.std(np.diff(audio)):
        raise ValueError(f"Discontinuous loop in {path.name}")
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        wav.writeframes(pcm.tobytes())


def prepare(exterior, interior, original, output):
    if original.read_bytes()[:4] != b"PK\x03\x04":
        raise ValueError("Expected an unsealed vehicle archive")
    truck = read_package(original)
    if truck.mod_id != "scania-xt-6x4" or truck.runtime != "tt64-tractor" or truck.audio:
        raise ValueError("Expected the Scania tractor package with no audio")
    outside = decode(exterior, EXTERIOR)
    cab = decode(interior, INTERIOR)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        # Exclude coupler knocks, CB radio, gear shifts and indicator transients.
        idle = join(take(outside, .72, 2.35, outside_idle=True),
                    take(outside, 2.63, 5.20, outside_idle=True))
        idle = join(idle, take(outside, 28.1, 32.95, outside_idle=True))
        render(root / "Engine_low_exterior.wav", idle, .16)
        render(root / "Engine_load_exterior.wav", take(outside, 87.7, 99.5, speed=(99, 110)), .17)
        render(root / "Engine_accel_exterior.wav", take(outside, 99.6, 111.4, speed=(110, 120)), .17)
        idle = join(take(cab, .08, 5.65, cab_idle=True), take(cab, 10.3, 12.90, cab_idle=True))
        render(root / "Engine_low_interior.wav", idle, .16)
        render(root / "Engine_load_interior.wav", take(cab, 481, 495, drive=True), .17)
        render(root / "Engine_accel_interior.wav", take(cab, 577, 590.5, drive=True), .17)
        model, artwork, rig = root / "model.glb", root / "thumbnail.png", root / "tractor.rig.ron"
        model.write_bytes(truck.model)
        artwork.write_bytes(truck.thumbnail)
        rig.write_bytes(truck.rig)
        pack_vehicle(output, truck.name, model, mod_id=truck.mod_id, runtime=truck.runtime,
                     audio_dir=root, thumbnail_path=artwork, rig_path=rig)
    result = read_package(output)
    if len(result.audio) != 6 or len(set(result.audio.values())) != 6:
        raise ValueError("Expected six distinct engine recordings")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("exterior", "interior", "original", "output"):
        parser.add_argument(argument, type=Path)
    args = parser.parse_args()
    result = prepare(args.exterior, args.interior, args.original, args.output)
    for filename, clip in result.audio.items():
        print(filename, hashlib.sha256(clip).hexdigest())
