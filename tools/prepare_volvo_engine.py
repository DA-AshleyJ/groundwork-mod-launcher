"""Build 24-second excavator loops from a local cab take and optional exterior take."""
import argparse
from pathlib import Path
import subprocess

import numpy as np
from scipy import ndimage, signal

RATE = 48000


def extract(ffmpeg, source, start, speed):
    # Keep enough handles at each end for the filter and crossfade.
    args = [str(ffmpeg), "-v", "error", "-ss", str(start), "-i", str(source),
            "-t", str(28*speed), "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"]
    data = np.frombuffer(subprocess.check_output(args), "<f4")
    if data.size < int(27*RATE*speed):
        raise ValueError(f"Short audio take at {start}s in {source}")
    return signal.resample_poly(data, 100, round(speed*100))[:27*RATE]


def level(x, cutoff, top, stationary=False):
    # Limit short impacts independently of the continuous motor. Preserve
    # changes in speed and the hydraulic sound without repeating a rock hit.
    x = signal.sosfilt(signal.butter(3, [cutoff, top], fs=RATE, btype="bandpass", output="sos"), x)
    _, _, spectrum = signal.stft(x, fs=RATE, nperseg=2048, noverlap=1536)
    mag = np.abs(spectrum)
    limit = np.maximum(np.median(mag, axis=1, keepdims=True)*4, 1.e-7)
    if stationary:
        # Remove periodic metal impacts from the exterior pass at idle.
        # Keep the engine cadence while de-emphasising broadband transients.
        median = np.median(mag, axis=1, keepdims=True)
        bed = ndimage.uniform_filter1d(mag, 7, axis=0)
        weight = np.clip((np.arange(len(mag))[:, None]-5)/12, 0., 1.)
        suppression = np.minimum(1., (median+1.e-8)/(bed+1.e-8))
        spectrum *= (1.-weight) + weight*suppression
        limit = np.maximum(median*1.9, 1.e-7)
    spectrum *= np.minimum(1., limit/(mag+1.e-9))
    _, x = signal.istft(spectrum, fs=RATE, nperseg=2048, noverlap=1536)
    return x / np.std(x)


def finish(mix, rms=.19, travel=False):
    # A two-second equal-power blend forms one continuous 24 second loop.
    clip = mix[RATE//2:RATE//2+26*RATE]
    fade = np.sin(np.linspace(0, np.pi*.5, 2*RATE))
    loop = np.concatenate((clip[:2*RATE]*fade + clip[-2*RATE:]*fade[::-1], clip[2*RATE:-2*RATE]))
    power = ndimage.uniform_filter1d(loop**2, size=RATE//6, mode="wrap")
    loop /= np.sqrt(power+(.75 if travel else .06)*np.mean(power))
    x = .84*np.tanh(rms*loop/.84)
    assert x.size == 24*RATE
    return np.rint(x*32767).astype("<i2")


def travel_layer(x):
    # Reject sustained engine harmonics while keeping impacts and squeaks.
    x = signal.sosfilt(signal.butter(3, [245, 8500], fs=RATE, btype="bandpass", output="sos"), x)
    _, _, spectrum = signal.stft(x, fs=RATE, nperseg=2048, noverlap=1536)
    mag = np.abs(spectrum)
    floor = np.median(mag, axis=1, keepdims=True)
    ratio = mag/(floor+1.e-8)
    activity = ndimage.gaussian_filter(ratio, sigma=(4., 1.2))
    weight = .22+.78*np.clip((activity-1.)/2.2, 0., 1.)
    # Apply a fixed reduction to the strongest engine resonances.
    weight *= np.minimum(1., 1.5*ndimage.median_filter(floor, size=(17,1))/(floor+1.e-8))
    _, x = signal.istft(spectrum*weight, fs=RATE, nperseg=2048, noverlap=1536)
    return finish(x, .31, travel=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cab", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--inspection", type=Path)
    parser.add_argument("--loading", type=Path)
    parser.add_argument("--working", type=Path)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    def take(path, start, speed=1.):
        return extract(args.ffmpeg, path, start, speed)

    def save(name, pcm):
        pcm.tofile(args.output/f"ec950_{name}.pcm")

    # Use only the original in-cab recording for both base loops. Preserve
    # higher frequencies lost in the old 450 Hz cut. Recorded work starts
    # at governed speed, so slow down the steadier take for idle.
    for name, start, speed in (("idle", 345, .78), ("work", 60, 1.)):
        audio = take(args.cab, start, speed)
        motor = level(audio, 32, 7500, stationary=name=="idle")
        detail = level(audio, 410, 7200, stationary=True)
        save(name, finish(motor + .35*detail, .19 if name=="idle" else .225))

    if args.inspection:
        save("tracks", travel_layer(take(args.inspection, 84)))
        save("exterior_idle", finish(level(take(args.inspection, 22, .65), 38, 5800, stationary=True)))
    if args.working and args.loading:
        work = level(take(args.working, 2031), 46, 8400)
        air = level(take(args.loading, 165), 150, 8300, stationary=True)
        save("exterior_work", finish(work + .46*air, .225))


if __name__ == "__main__":
    main()
