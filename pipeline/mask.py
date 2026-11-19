import cv2, numpy as np, sys
K=4032/1600
crops={'9087':(95,60,1050,1360),'9088':(170,40,1075,1490)}
for f,(x0,y0,x1,y1) in crops.items():
    im=cv2.imread(f'full{f}.png').astype(np.float32)
    x0,y0,x1,y1=[int(v*K) for v in (x0,y0,x1,y1)]
    im=im[y0:y1,x0:x1]
    b,g,r=im[:,:,0],im[:,:,1],im[:,:,2]
    bg=cv2.GaussianBlur(r,(0,0),25)
    norm=r/(bg+1e-3)
    bgb=cv2.GaussianBlur(b-r,(0,0),25)
    blu=(b-r)-bgb
    np.save(f'norm{f}.npy',norm)
    ink=((norm<0.62)&(blu>6)).astype(np.uint8)*255
    ink=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones((2,2),np.uint8))
    cv2.imwrite(f'ink{f}.png',255-ink)
    cv2.imwrite(f'crop{f}.png',im.astype(np.uint8))
    print(f, ink.shape)
