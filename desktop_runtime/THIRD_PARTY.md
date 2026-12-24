# Mnfz Desktop components

The Mnfz source and build scripts are available at https://github.com/al-rayis/mnfz.
The application code and HTML are also included in this installation. This preview includes open-source dependencies with separate terms. See the distribution metadata and license files under runtime, the PDF.js license under pdfjs, and the notices and licenses in third_party.

- Python from https://www.python.org/ and https://github.com/astral-sh/python-build-standalone
- PDF.js from https://github.com/mozilla/pdf.js/tree/v4.10.38
- PyMuPDF and MuPDF from https://github.com/pymupdf/PyMuPDF and https://mupdf.com/releases/ (AGPLv3)
- Piper from https://github.com/OHF-Voice/piper1-gpl/tree/v1.4.2 (GPLv3), including eSpeak NG from https://github.com/espeak-ng/espeak-ng
- Piper voices from https://huggingface.co/rhasspy/piper-voices (en_US-lessac-medium and ar_JO-kareem-medium). See the included model cards for dataset attribution.
- TinyVoca and CATT are documented in third_party/README.md.
- FFmpeg supplied by https://github.com/imageio/imageio-ffmpeg/tree/v0.6.0 with upstream sources at https://ffmpeg.org/releases/ and build information at https://github.com/imageio/imageio-binaries
- Qwen3-TTS from Alibaba Qwen Team, https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base (Apache 2.0, license text in third_party/tiny_voca_ar/LICENSE)
- Mac uses the MLX Community 4-bit conversion with MLX Audio from https://github.com/Blaizzy/mlx-audio
- Windows uses the Q8 ONNX conversion and Python runner by QWEN TTS Studio (iNdioNicarao), https://huggingface.co/iNdioNicarao/Qwen3-TTS-12Hz-0.6B-Base-ONNX/tree/37f43776bd9e2f1ddd48e3cfda77ff017db9b054 (Apache 2.0). Windows uses Microsoft WebView2 and the Microsoft Visual C++ runtime.

Only clone a voice you have permission to use. Speech produced by Mnfz is synthetic.
# Model card for lessac (medium)

* Language: en_US (English, United States)
* Speakers: 1
* Quality: medium
* Samplerate: 22,050Hz

## Dataset

* URL: https://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/
* License: https://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/license.html

## Training

Trained from scratch.
# Model card for kareem (medium)

* Language: ar_JO (Arabic, Jordan)
* Speakers: 1
* Quality: medium
* Samplerate: 22,050Hz

## Dataset

* URL: https://github.com/AliMokhammad/arabicttstrain/
* License: See URL

## Training

Finetuned from the rdh base model (medium quality; nl_BE, one Flemish speaker, CC0), with MRD and SDP.

Default inference settings are noise_scale 0.5 and noise_w 0.333.

Requires Piper 1.5 or higher.
