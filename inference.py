from ultralytics import YOLO
import cv2
import math

# -----------------------------
# Load YOLOv11 Nano
# -----------------------------
model = YOLO("yolo11n.pt")

# -----------------------------
# Input and Output
# -----------------------------
input_video = "input6.mp4"
output_video = "output6.mp4"

cap = cv2.VideoCapture(input_video)

width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
fps = cap.get(cv2.CAP_PROP_FPS)

fourcc = cv2.VideoWriter_fourcc(*'mp4v')
out = cv2.VideoWriter(output_video, fourcc, fps, (width, height))

print("Processing video...")

while True:

    ret, frame = cap.read()

    if not ret:
        break

    results = model(frame, verbose=False)

    frame_center = width / 2

    for box in results[0].boxes:

        cls = int(box.cls)
        label = model.names[cls]
        confidence = float(box.conf)

        x1, y1, x2, y2 = map(int, box.xyxy[0])

        box_width = x2 - x1
        box_height = y2 - y1

        area = box_width * box_height

        center_x = (x1 + x2) / 2

        # -----------------------------
        # Direction
        # -----------------------------
        if center_x < width / 3:
            direction = "LEFT"
        elif center_x < 2 * width / 3:
            direction = "CENTER"
        else:
            direction = "RIGHT"

        # -----------------------------
        # Approximate Distance
        # -----------------------------
        if area > 90000:
            distance = "VERY NEAR"
            color = (0, 0, 255)

        elif area > 40000:
            distance = "NEAR"
            color = (0, 140, 255)

        elif area > 15000:
            distance = "MEDIUM"
            color = (0, 255, 255)

        else:
            distance = "FAR"
            color = (0, 255, 0)

        # -----------------------------
        # Draw Bounding Box
        # -----------------------------
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)

        text = f"{label} {confidence:.2f}"

        cv2.putText(
            frame,
            text,
            (x1, y1 - 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            color,
            2
        )

        cv2.putText(
            frame,
            direction,
            (x1, y1 - 20),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            color,
            2
        )

        cv2.putText(
            frame,
            distance,
            (x1, y2 + 20),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            color,
            2
        )

        # -----------------------------
        # Warning
        # -----------------------------
        if distance in ["VERY NEAR", "NEAR"]:

            cv2.putText(
                frame,
                f"WARNING: {label} AHEAD",
                (30, 40),
                cv2.FONT_HERSHEY_DUPLEX,
                1,
                (0, 0, 255),
                3
            )

    out.write(frame)

cap.release()
out.release()

print("Done!")
print("Saved as output.mp4")