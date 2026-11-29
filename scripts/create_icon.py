"""Generate a hue-map app icon using only the Python standard library."""
import colorsys
import math
from pathlib import Path
import struct
import zlib

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'web'


def pixel(x,y,size):
    x,y=(x/size-.5)*2,(y/size-.5)*2
    # Rounded graphite tile, leaving a transparent edge.
    qx,qy=max(abs(x)-.59,0),max(abs(y)-.59,0)
    if math.hypot(qx,qy)>.34:return (0,0,0,0)
    color=(36,43,39)
    radius=math.hypot(x,y)
    if radius<.77:
        hue=(math.atan2(y,x)/(2*math.pi))%1
        color=tuple(round(c*255) for c in colorsys.hsv_to_rgb(hue,min(1,radius/.77),1))
    # White selection ring gives the wheel a familiar color-picker appearance.
    selector=math.hypot(x-.39,y+.29)
    if .073<selector<.116:color=(255,255,255)
    elif .116<=selector<.13:color=tuple(round(v*.62) for v in color)
    return (*color,255)


def png(size):
    rows=[]
    for y in range(size):
        row=bytearray([0])
        for x in range(size):
            samples=[pixel(x+dx,y+dy,size) for dx,dy in ((.25,.25),(.75,.25),(.25,.75),(.75,.75))]
            alpha=sum(c[3] for c in samples)
            rgb=[round(sum(c[k]*c[3] for c in samples)/alpha) if alpha else 0 for k in range(3)]
            row.extend((*rgb,round(alpha/4)))
        rows.append(row)
    def chunk(name,data):
        return struct.pack('>I',len(data))+name+data+struct.pack('>I',zlib.crc32(name+data)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',size,size,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(b''.join(rows),9))+chunk(b'IEND',b'')


def main():
    sizes=(16,24,32,48,64,128,256)
    images=[png(size) for size in sizes]
    offset=6+16*len(sizes);entries=[]
    for size,data in zip(sizes,images):
        entries.append(struct.pack('<BBBBHHII',size%256,size%256,0,0,1,32,len(data),offset));offset+=len(data)
    (OUT/'lightbar-hue.ico').write_bytes(struct.pack('<HHH',0,1,len(sizes))+b''.join(entries)+b''.join(images))
    (OUT/'lightbar-hue.png').write_bytes(images[-1])
    print('Created hue-map PNG and Windows ICO (16–256 px).')

if __name__=='__main__':main()
