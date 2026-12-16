# VisualImp: Project Migration Summary

### What We Did
1. **Created `server.py`**: Built a FastAPI backend that hosts the YOLO11n object detection model.
2. **Replicated Logic**: Ported the exact bounding box, direction (left/center/right), and distance (near/far warnings) calculation logic from `inference.py`.
3. **Implemented Streaming**: Created `/stream/push` to receive frames from a phone's camera, and `/stream/output` to serve the annotated real-time MJPEG video.
4. **Designed Minimal UI**: Developed a bright, high-contrast, clean web interface (accessible at `/`) optimized for mobile accessibility testing.

### Why We Did It
* **Mobile Portability**: Enabled using the phone's physical camera as a capture device instead of feeding static local video files (`input6.mp4`).
* **Offloaded Processing**: Allowed the phone to act as a lightweight client while the computationally heavy YOLO11n inference is offloaded to the PC host over LAN.
* **MVP UI Testing**: Designed a neat, white-background UI free of technical jargon, optimized specifically as a clean canvas for testing visually impaired user experiences.
