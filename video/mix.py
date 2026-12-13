"""Original instrumental bed, shortcut foley, and locally generated Kokoro narration."""
import wave
from pathlib import Path
import numpy as np

root = Path(__file__).resolve().parent
rate = 24000
bed = np.zeros(rate * 27)
voice = np.zeros_like(bed)
seconds = np.arange(len(bed)) / rate
rng = np.random.default_rng(27)


def place(track, start, audio):
    offset = round(start * rate)
    window = track[offset:offset + len(audio)]
    window += audio[:len(window)]


def note(start, pitch, amp, length, attack=.009):
    t = np.arange(round(length * rate)) / rate
    w = 2 * np.pi * 440 * 2 ** ((pitch - 69) / 12) * t
    env = np.minimum(t / attack, 1) * np.exp(-4 * t / length) * np.minimum(1, (length-t)*25)
    place(bed, start, amp * env * (np.sin(w + .28*np.sin(w*2)*env) + .18*np.sin(2.002*w)))


for bar, chord in enumerate([[38,57,61,64,66], [42,57,61,64,68], [35,54,57,61,66],
                              [31,54,57,59,62], [38,57,61,64,66], [33,55,59,61,64],
                              [35,54,57,61,66], [31,54,57,59,62], [38,57,61,64,66]]):
    offset = 3 * bar
    note(offset, chord[0], .072, 3.8, .06)
    for i, p in enumerate(chord[1:]):
        note(offset + i*.024, p, .024, 3.7, .28)
    for step, idx in enumerate([1, 3, 4, 2, 3, 4, 2, 3]):
        note(offset + step*.375, chord[idx]+12, .026 if step%2==0 else .013, 1.14)
    if bar in (1, 2, 5, 6):
        for step in (0, .75, 1.5, 2.25):
            t = np.arange(6000) / rate
            place(bed, offset+step, .068*np.sin(2*np.pi*(54*t-1.5*np.exp(-38*t)))*np.exp(-20*t))
for start in (8.16, 10.17, 10.31, 21.4):
    t = np.arange(2000) / rate
    place(bed, start, (.1*rng.normal(size=t.shape)+.19*np.sin(2*np.pi*411*t))*np.exp(-90*t))
for start in (3.5, 10.5, 23):
    for j,p in enumerate([74,81,85]):
        note(start+.08*j, p,.044,.8)

for i, start in enumerate([.18,3.65,7.66,11.16,15.94,19.68,23.19]):
    with wave.open(str(root / f"line{i}.wav")) as f:
        assert f.getframerate()==rate
        x = np.frombuffer(f.readframes(f.getnframes()), dtype='<i2') / 32768.
    place(voice, start, x * (.135 / np.sqrt(np.mean(x*x))))
    if i == 3:
        with wave.open(str(root / "sample.wav"),"wb") as out:
            out.setparams((1, 2, rate, 0, "NONE", ""))
            out.writeframes((x*.9/np.max(abs(x))*32767).astype('<i2').tobytes())

bed *= np.interp(seconds,[0,10.65,11,15.4,15.85,25.8,26.99],[.6,.6,.06,.06,.6,.6,0])
with wave.open(str(root / "mix.wav"),"wb") as out:
    out.setparams((1, 2, rate, 0, "NONE", ""))
    out.writeframes((np.tanh(voice+bed)*30000).astype('<i2').tobytes())
