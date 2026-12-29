"""Generate the original folded page / magnifier Windows icon. Build dependency: Pillow."""
from PIL import Image, ImageDraw
import sys
im=Image.new('RGBA',(512,512))
d=ImageDraw.Draw(im)
d.rounded_rectangle((12,12,500,500),109,fill='#1256d6')
d.polygon([(116,78),(289,78),(389,178),(389,428),(116,428)],fill='white')
d.polygon([(289,78),(389,178),(289,178)],fill='#8dcafe')
d.line((299,307,394,399),fill='#1256d6',width=42)
d.ellipse((157,165,339,347),fill='#1256d6')
d.ellipse((192,200,304,312),fill='#a9ddff')
im.save(sys.argv[1],format='ICO',sizes=[(x,x) for x in (16,20,24,32,40,48,64,128,256)])
