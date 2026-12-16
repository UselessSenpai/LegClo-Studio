# /// script
# requires-python = ">=3.10,<3.12"
# dependencies = ["coqui-tts", "torch", "torchaudio", "soundfile"]
# ///
"""Voice-Clone-Test fuer LegeClo (Littley, Zeile voice_tuto1_littley_0006_01).

Start (im Ordner voiceclone_test):   uv run run.py
Ergebnis: out/littley_0006_en_clone.wav  (englischer Text, Stimme aus refs/ geklont)
Zum Vergleich liegt original_littley_0006_ja.wav (japanisches Original) im Ordner.

Hinweis: XTTS-v2 laedt beim ersten Start ca. 2 GB Modell aus dem Internet und fragt einmalig nach den Lizenzbedingungen
(Coqui Public Model License, nur nicht-kommerzielle Nutzung). Bitte selbst lesen und mit y bestaetigen - das Skript bestaetigt nichts automatisch.
Die synthetische Stimme stammt NICHT aus den Spieldateien (nur die Referenzaufnahmen); sie ist ein getrenntes, optionales Feature.
"""
import sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REFS = sorted((HERE / "refs").glob("*.wav"))
TEXT = (HERE / "text_en.txt").read_text(encoding="utf-8").strip()
OUT = HERE / "out"; OUT.mkdir(exist_ok=True)
DST = OUT / "littley_0006_en_clone.wav"

def main():
    import torch
    from TTS.api import TTS
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Geraet: {dev} | Referenzen: {[r.name for r in REFS]}")
    print(f"Text: {TEXT}")
    t0 = time.time()
    tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(dev)
    tts.tts_to_file(text=TEXT, speaker_wav=[str(r) for r in REFS], language="en", file_path=str(DST))
    import soundfile as sf
    d = sf.info(str(DST)).duration
    print(f"Fertig: {DST} ({d:.1f} s Audio, {time.time() - t0:.0f} s Rechenzeit)")
    print("Original zum Vergleich: original_littley_0006_ja.wav (10,4 s)")

if __name__ == "__main__":
    sys.exit(main())
