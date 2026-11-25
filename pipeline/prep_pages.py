# Prepare newer, higher-resolution pages: segment at the original pages' scale,
# but keep a full-resolution greyscale for outline extraction.
# PS = full-res pixels per segmentation pixel (line spacing ~175 px -> ~120 px).
import cv2, numpy as np, json, sys
SRC = sys.argv[1] if len(sys.argv) > 1 else '../src'
PAGES = {  # crop box in raw (EXIF-stripped, upright) pixels
    '9107': dict(crop=(190, 280, 3720, 2990), PS=1.45),
    '9104': dict(crop=(150, 0, 3650, 2700), PS=1.45),
}
for f, cfg in PAGES.items():
    x0, y0, x1, y1 = cfg['crop']; PS = cfg['PS']
    im = cv2.imread(f'{SRC}/up{f}.jpg', cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION).astype(np.float32)[y0:y1, x0:x1]
    b, r = im[:, :, 0], im[:, :, 2]
    norm = r / (cv2.GaussianBlur(r, (0, 0), 25) + 1e-3)
    blu = (b - r) - cv2.GaussianBlur(b - r, (0, 0), 25)
    np.save(f'normfull{f}.npy', norm.astype(np.float32))
    ink = ((norm < 0.62) & (blu > 6)).astype(np.uint8) * 255
    ink = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    small = cv2.resize(ink, None, fx=1 / PS, fy=1 / PS, interpolation=cv2.INTER_AREA)
    small = (small > 100).astype(np.uint8) * 255
    cv2.imwrite(f'ink{f}.png', 255 - small)
    cv2.imwrite(f'crop{f}.png', cv2.resize(im, None, fx=1 / PS, fy=1 / PS, interpolation=cv2.INTER_AREA).astype(np.uint8))
    np.save(f'norm{f}.npy', cv2.resize(norm, None, fx=1 / PS, fy=1 / PS, interpolation=cv2.INTER_AREA))
    print(f, small.shape)
json.dump({f: c['PS'] for f, c in PAGES.items()}, open('pagescale.json', 'w'))
