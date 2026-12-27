"""Prueba la camara: saca fotos, mide el brillo y muestra los ajustes.
Uso: herramientas\\camara_venv\\Scripts\\python.exe herramientas\\probar_camara.py [indice]"""
import sys, os, cv2, time
idx = int(sys.argv[1]) if len(sys.argv) > 1 else 0
cap = cv2.VideoCapture(idx, getattr(cv2, "CAP_" + (sys.argv[2] if len(sys.argv) > 2 else "DSHOW")))
print('abierta:', cap.isOpened())
props = {'brillo': cv2.CAP_PROP_BRIGHTNESS, 'contraste': cv2.CAP_PROP_CONTRAST,
         'saturacion': cv2.CAP_PROP_SATURATION, 'ganancia': cv2.CAP_PROP_GAIN,
         'exposicion': cv2.CAP_PROP_EXPOSURE, 'auto_exp': cv2.CAP_PROP_AUTO_EXPOSURE,
         'gamma': cv2.CAP_PROP_GAMMA, 'nitidez': cv2.CAP_PROP_SHARPNESS,
         'balance_auto': cv2.CAP_PROP_AUTO_WB, 'contraluz': cv2.CAP_PROP_BACKLIGHT,
         'ancho': cv2.CAP_PROP_FRAME_WIDTH, 'alto': cv2.CAP_PROP_FRAME_HEIGHT}
for n, p in props.items():
    print(f'  {n}: {cap.get(p)}')
for i in range(30):
    ok, f = cap.read()
    time.sleep(0.05)
print('foto ok:', ok)
if ok:
    print('brillo medio (0-255):', round(float(f.mean()), 1), ' min:', int(f.min()), ' max:', int(f.max()))
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tmp', f'camara_{idx}.jpg')
    cv2.imwrite(out, f)
    print('guardada:', out)
cap.release()
