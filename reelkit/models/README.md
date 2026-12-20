# Model files

Not in git (large). Put them here, or point the environment variable at them.

| File | Model | Licence | Source | Env variable |
| --- | --- | --- | --- | --- |
| `birefnet-general-lite.onnx` | BiRefNet general lite (product cut-out) | MIT | rembg's download (`~/.u2net/`), also found there | `REELKIT_BIREFNET` |
| `depth_anything_v2_small.onnx` | Depth Anything V2 Small | Apache-2.0 | https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx/model.onnx | `REELKIT_DEPTH` |
| `real_esrgan_x4plus.onnx` + `real_esrgan_x4plus.data` | Real-ESRGAN x4plus, 128 px tiles | BSD-3 | Qualcomm AI Hub v0.70.0 float ONNX: https://qaihub-public-assets.s3.us-west-2.amazonaws.com/qai-hub-models/models/real_esrgan_x4plus/releases/v0.70.0/real_esrgan_x4plus-onnx-float.zip | `REELKIT_ESRGAN` |

Never use Depth Anything V2 Base, Large or Giant, or RMBG-2.0: they are CC-BY-NC (no commercial use).
