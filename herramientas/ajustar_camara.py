"""Prueba la Logitech con exposicion y ganancia bajas para ver si la imagen deja de ser blanca."""
import cv2, time
cap = cv2.VideoCapture(0, cv2.CAP_MSMF)
def foto():
    for _ in range(20):
        ok, f = cap.read(); time.sleep(0.05)
    return round(float(f.mean()), 1) if ok else None
print('normal:', foto())
for exp in (-13, -10, -8, -4):
    cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
    cap.set(cv2.CAP_PROP_EXPOSURE, exp)
    cap.set(cv2.CAP_PROP_GAIN, 0)
    cap.set(cv2.CAP_PROP_BRIGHTNESS, 60)
    print(f'exp {exp} (leida {cap.get(cv2.CAP_PROP_EXPOSURE)}), ganancia {cap.get(cv2.CAP_PROP_GAIN)}:', foto())
cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)
print('auto:', foto())
# dejar valores normales
cap.set(cv2.CAP_PROP_BRIGHTNESS, 128); cap.set(cv2.CAP_PROP_GAIN, 64)
cap.release()
