"""Re-encode the supplied artwork without metadata and create our reminder tone."""
import math
import struct
import wave
from pathlib import Path
from PIL import Image


def main():
    target = Path('desktop_clock/assets')
    target.mkdir(parents=True, exist_ok=True)
    source = Path('gpt娘.png')
    if not source.exists():
        source = target / 'mascot.png'
    with Image.open(source) as original:
        original.load()
        clean = Image.frombytes('RGB', original.size, original.convert('RGB').tobytes())
        clean.save(target / 'mascot.png', format='PNG', optimize=True)
    rate = 22050
    with wave.open(str(target / 'reminder.wav'), 'wb') as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        samples = []
        for i in range(rate * 2):
            t = i / rate
            phase = t % 1.0
            envelope = max(0.0, 1 - phase / 0.55) if phase < 0.55 else 0
            signal = math.sin(2 * math.pi * (660 if t < 1 else 880) * t)
            samples.append(struct.pack('<h', int(signal * envelope * 6500)))
        output.writeframes(b''.join(samples))
    print('Prepared metadata-free mascot and locally generated sound.')


if __name__ == '__main__':
    main()
