"""a_jpg.py - convierte los PNG finales en JPG de entrega (calidad 95, sin submuestreo de color).

Uso: python a_jpg.py <carpeta_png> <carpeta_jpg>
heroe.png -> estudio_heroe.jpg ; heroe_noche.png -> noche_heroe.jpg"""
import os
import sys
from PIL import Image


def main():
    src, dst = sys.argv[1], sys.argv[2]
    os.makedirs(dst, exist_ok=True)
    for f in sorted(os.listdir(src)):
        if not f.endswith('.png'):
            continue
        base = f[:-4]
        name = 'noche_' + base[:-6] if base.endswith('_noche') else 'estudio_' + base
        im = Image.open(os.path.join(src, f)).convert('RGB')
        out = os.path.join(dst, name + '.jpg')
        im.save(out, 'JPEG', quality=95, subsampling=0, optimize=True)
        print('%-28s %dx%d  %.0f KB' % (name + '.jpg', im.width, im.height, os.path.getsize(out) / 1024))


if __name__ == '__main__':
    main()
