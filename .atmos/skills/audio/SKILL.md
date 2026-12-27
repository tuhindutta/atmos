---
name: audio
description: Create, edit, convert, analyze, and verify audio with ffmpeg and librosa, and generate speech with local text-to-speech. Use for voiceovers, narration, TTS, mixing, trimming, loudness normalization, format conversion, spectrograms, tempo or pitch analysis, and audio quality checks.
---

# Audio

## Choose the tool

| Task | Tool |
| --- | --- |
| Inspect container, codec, rate, channels, duration | `ffprobe` |
| Convert, trim, concatenate, mix, filter, normalize | `ffmpeg` |
| Spectral, pitch, onset, tempo, feature analysis | `librosa` + `numpy` |
| Speech generation | Piper (`piper-tts`) |

## File locations

- Scripts and supporting files go in `.atmos/audio-artifacts/`, relative to the
  repository root.
- Audio, plots, and reports are saved only to a destination the user names.
  Never assume one. If a task needs to write output and none was given, ask.
- Never modify a source file in place. Do not overwrite existing files unless
  the user authorizes it. Use `ffmpeg -n` by default, and check other tools'
  target paths before running them.
- Analysis that only prints results needs no destination.

## Setup

Check what exists first: `ffmpeg -version`, `ffprobe -version`, and
`python -c "import librosa, piper"`. Ask before installing packages or
downloading voice models.

## Inspect first

```sh
ffprobe -v error -show_entries \
  format=duration,format_name:stream=codec_name,sample_rate,channels \
  -of json "<input>"
```

## Editing with ffmpeg

- State the output sample rate, channel layout, and codec explicitly.
- Stream copy (`-c copy`) avoids re-encoding but cuts only at packet boundaries.
  Re-encode when the cut must be precise.
- `amix` rescales inputs by default. Set `normalize` and the input gains
  deliberately, then check for clipping.
- For loudness targets, run `loudnorm` in two passes: measure with
  `print_format=json`, then supply the measured values. Set `-ar` on the output,
  because `loudnorm` can upsample to 192 kHz.
- Ask for the target platform's loudness if it matters. Do not guess it.

## Analysis with librosa

`librosa.load` resamples to 22,050 Hz and downmixes to mono by default. Preserve
the source unless the analysis calls for something else:

```python
import librosa
import numpy as np

y, sr = librosa.load(path, sr=None, mono=False)   # (n,) or (channels, n)
y = np.atleast_2d(y)                              # (C, n)

n_fft, hop = 2048, 512
S = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop))
# (C, 1 + n_fft // 2, 1 + n // hop) with the default center=True

peak = np.abs(y).max(axis=-1)                     # (C,) sample peak
rms = np.sqrt(np.mean(y**2, axis=-1))             # (C,)
```

- Report `sr`, `n_fft`, `hop_length`, and window with any spectral result.
- Sample peak is not true peak, and RMS is not LUFS. For loudness and true peak,
  use `ffmpeg -i "<input>" -af ebur128=peak=true -f null -`.
- Treat tempo, pitch, and onset values as estimates. Mask unvoiced frames before
  summarizing pitch.

## Voice generation

Confirm the language, voice, and destination. Download a voice only after the
user agrees:

```sh
python -m piper.download_voices en_US-lessac-medium \
  --data-dir .atmos/audio-artifacts/voices

python -m piper -m en_US-lessac-medium \
  --data-dir .atmos/audio-artifacts/voices \
  -f "<user-destination>.wav" -- "Text to speak"
```

- Check that the destination does not exist before running Piper.
- For long text, synthesize in sentence or paragraph chunks, then concatenate
  with deliberate pauses.
- Spell out ambiguous numbers, abbreviations, and names.
- Piper is GPL-3.0, and each voice has its own license. Check the voice's model
  card before commercial use or redistribution.
- Do not clone or imitate a real person's voice. This skill covers stock
  synthetic voices only.

## Verification

1. The command exits successfully and the output is a new, non-empty file.
2. `ffprobe` matches the requested format, rate, channels, and duration.
3. A full decode succeeds: `ffmpeg -v error -i "<output>" -f null -`
4. Check for clipping, unexpected silence, and the requested loudness.

These checks cannot judge pronunciation or how natural a voice sounds. Ask the
user to listen, and do not claim the audio sounds good.

Report the output path, format, duration, sample rate, channels, voice used, and
any check that failed or was skipped.