# Third-party components

Checked 20 Dec 2026. Re-check before shipping to shops. Not legal advice.

| Component | Version / file | Source | Licence | Commercial use | Notes |
| --- | --- | --- | --- | --- | --- |
| NumPy | >=1.26 | numpy.org | BSD-3 | Yes | |
| OpenCV (headless) | >=4.9 | opencv.org | Apache-2.0 | Yes | |
| skia-python | 144.x | github.com/kyamagu/skia-python | BSD-3 | Yes | Bundles Skia (BSD-3), HarfBuzz (MIT), ICU (Unicode licence) |
| Pydantic | 2.x | pydantic.dev | MIT | Yes | |
| google-genai | 1.x | github.com/googleapis/python-genai | Apache-2.0 | Yes | Text director only. Frames are made by hand in the Gemini app and uploaded; they follow the Gemini app's terms |
| FastAPI | >=0.110 | fastapi.tiangolo.com | MIT | Yes | Web app; includes Starlette (BSD-3) |
| Uvicorn | >=0.29 | uvicorn.org | BSD-3 | Yes | |
| Jinja2 | 3.x | jinja.palletsprojects.com | BSD-3 | Yes | |
| python-multipart | >=0.0.9 | github.com/Kludex/python-multipart | Apache-2.0 | Yes | |
| Pillow | >=10 | python-pillow.org | MIT-CMU (HPND) | Yes | |
| onnxruntime | >=1.17 | onnxruntime.ai | MIT | Yes | Runs the depth model on the CPU |
| Depth Anything V2 Small (ONNX) | pinned in `reelkit/depth.py` | huggingface.co/onnx-community/depth-anything-v2-small | Apache-2.0 | Yes | Only the Small model is Apache-2.0; not committed, fetched by `python -m reelkit setup` |
| FFmpeg | system build | ffmpeg.org | LGPL / GPL with libx264 | Yes, as a server tool | Record the build flags of the server's FFmpeg |
| Poppins | Light, Regular, Medium, SemiBold, Bold, Italic | Google Fonts | OFL 1.1 | Yes | `fonts/OFL-Poppins.txt` |
| Playfair Display | variable, regular + italic | Google Fonts | OFL 1.1 | Yes | `fonts/OFL-Playfair.txt` |
| Mukta | Regular, SemiBold, Bold, ExtraBold | Google Fonts | OFL 1.1 | Yes | `fonts/OFL-Mukta.txt` |
| Baloo 2 | ExtraBold | Google Fonts | OFL 1.1 | Yes | `fonts/OFL-Baloo2.txt` |
| Rozha One | Regular | Google Fonts | OFL 1.1 | Yes | `fonts/OFL-RozhaOne.txt` |
