# Third-party code

Copied unchanged so the tiny-voca Arabic voice (`tinyvoca_voice.py`) runs without
extra packages. Model weights are not here: the Dockerfile downloads them into
`models/` (pinned and checksummed).

| Folder | Source | Revision | License |
|---|---|---|---|
| `tiny_voca_ar/` | `tiny_voca_ar/` in the [oddadmix/tiny-voca-arabic Space](https://huggingface.co/spaces/oddadmix/tiny-voca-arabic) | `64e3e2ae08f7553c38f280a58f05b955a0c296f4` | Apache-2.0 (`tiny_voca_ar/LICENSE`) |
| `catt_tashkeel/` | `catt_tashkeel/` in the same Space, an ONNX port of [abjadai/catt](https://github.com/abjadai/catt) | same | Apache-2.0 (`catt_tashkeel/LICENSE`) |

Models used with them:

- [oddadmix/tiny-voca-arabic](https://huggingface.co/oddadmix/tiny-voca-arabic) at
  `30da3c16a88655862a5eb815e9995e71d7eb227c`: `onnx/model.onnx`, `onnx/model.json`
  (Apache-2.0). Based on [tiny-voca](https://huggingface.co/n4ze3m/tiny-voca) by
  Muhammed Nazeem, trained from scratch on Arabic.
- CATT encoder-decoder diacritizer `ed_model_onnx.zip` from the
  [abjadai/catt v2 release](https://github.com/abjadai/catt/releases/tag/v2) (Apache-2.0).

`catt_tashkeel` can download its model on first use. Mnfz never lets it: `tinyvoca_voice.py`
passes the local paths in `models/catt-ed/` instead.

The voice is synthetic; the model card asks that listeners be told audio is generated.
