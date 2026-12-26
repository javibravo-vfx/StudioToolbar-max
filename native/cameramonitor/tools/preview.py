"""Draws what the plug-in would draw (the same list of items from src/) over a stand-in image. preview.py <test binary> <out.png>"""
import subprocess, sys
from PIL import Image, ImageDraw, ImageFont
INK = [(32,36,43),(0,0,0),(244,244,244),(200,205,209),(79,196,106),(240,185,74),(153,153,153)]
def view(binary, W, H, aspect, framing, plate):
    im = Image.new("RGB", (W, H), (0, 0, 0)); iw, ih = (W, round(W/aspect)) if W/aspect <= H else (round(H*aspect), H)
    s = max(iw/plate.width, ih/plate.height); p = plate.resize((round(plate.width*s), round(plate.height*s)))
    l, t = (p.width-iw)//2, (p.height-ih)//2; im.paste(p.crop((l, t, l+iw, t+ih)), ((W-iw)//2, (H-ih)//2)); d = ImageDraw.Draw(im)
    for row in subprocess.run([binary, "dump", str(W), str(H), str(aspect), str(framing)], capture_output=True, text=True, check=True).stdout.splitlines():
        k, x0, y0, x1, y1, ink, pt, bold, text = row.split("\t"); x0, y0, x1, y1 = map(float, (x0, y0, x1, y1)); c = INK[int(ink)]
        if k == "0": d.rectangle((round(x0), round(y0), round(x1)-1, round(y1)-1), fill=c)
        elif k == "1": d.line((x0, y0, x1, y1), fill=c)
        else: d.text((x0, y0), text.replace("~", "°"), fill=c, anchor="ls", font=ImageFont.truetype("LiberationSans-Bold.ttf" if bold == "1" else "LiberationSans-Regular.ttf", round(int(pt)*96/72)))
    return im
if __name__ == "__main__":
    plate = Image.open(sys.argv[3]).convert("RGB")
    rows = [view(sys.argv[1], 1600, 900, 16/9, 0, plate), view(sys.argv[1], 1600, 900, 2.39, 0, plate), view(sys.argv[1], 1600, 1060, 16/9, 0, plate)]
    c = Image.new("RGB", (1640, sum(i.height + 20 for i in rows) + 20), (68, 68, 68)); y = 20
    for i in rows: c.paste(i, (20, y)); y += i.height + 20
    c.save(sys.argv[2])
