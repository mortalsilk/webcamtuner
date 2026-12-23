"""One frame in flight. Process exit releases V4L2 even on a stalled read."""

import struct
import sys
import time


def main():
    import cv2

    path, w, h = sys.argv[1:]
    w, h = int(w), int(h)
    cap = None
    if path.startswith("demo:"):
        import numpy as np

        w, h = (w, h) if w else (640, 480)
        frame = np.zeros((h, w, 3), dtype=np.uint8)
        for i, col in enumerate(
            [
                (195, 207, 222),
                (84, 190, 228),
                (178, 185, 69),
                (121, 164, 45),
                (163, 87, 182),
                (92, 83, 210),
                (180, 93, 61),
            ]
        ):
            frame[:, i * w // 7 : (i + 1) * w // 7] = col
    else:
        cap = cv2.VideoCapture(path, cv2.CAP_V4L2)
        if not cap.isOpened():
            return
        if w:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
    try:
        while True:
            if cap is None:
                time.sleep(1 / 24)
                image = frame.copy()
                cv2.circle(
                    image,
                    (int(time.monotonic() * 90) % w, h // 2),
                    w // 18,
                    (255, 255, 255),
                    -1,
                )
            else:
                ok, image = cap.read()
                if not ok:
                    return
            ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 88])
            if not ok:
                return
            sys.stdout.buffer.write(struct.pack(">I", len(data)) + data.tobytes())
            sys.stdout.buffer.flush()
            if not sys.stdin.buffer.read(1):
                return
    finally:
        if cap is not None:
            cap.release()


if __name__ == "__main__":
    main()
