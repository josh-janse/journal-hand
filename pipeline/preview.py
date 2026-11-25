import base64, sys, html
W=sys.argv[1]
font=base64.b64encode(open(f'{W}/fonts/JournalHand-Regular.otf','rb').read()).decode()
img1=base64.b64encode(open('cmp1.jpg','rb').read()).decode()
img2=base64.b64encode(open('cmp2.jpg','rb').read()).decode()
img3=base64.b64encode(open('cmp3.jpg','rb').read()).decode()
from fontTools.ttLib import TTFont
have=set(chr(c) for c in TTFont(f'{W}/fonts/JournalHand-Regular.otf').getBestCmap() if c!=32)
allc='abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,;:!?-"\'()&/'
cells=''.join(f'<div class="c{"" if ch in have else " miss"}"><span class="g">{html.escape(ch)}</span><span class="k">{html.escape(ch)}</span></div>' for ch in allc)
missing=' '.join(ch for ch in allc if ch not in have)
tpl=open('preview_tpl.html').read()
page=(tpl.replace('%FONT%',font).replace('%IMG1%',img1).replace('%IMG2%',img2).replace('%IMG3%',img3)
      .replace('%CELLS%',cells).replace('%MISSING%',html.escape(missing)).replace('%N%',str(len(have))))
if not missing:
    page=page.replace('Dashed = not on these pages yet: ','Every character above is drawn from the journal pages.')
open(f'{W}/preview.html','w').write(page)
print('chars',len(have),'missing',missing)
