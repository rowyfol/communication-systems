import numpy as np, pandas as pd, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import pathlib, json, base64, re
R=pathlib.Path.home()/'workspace/reviews/communication-systems/results'
OUT=pathlib.Path(__file__).parent/'figures'; OUT.mkdir(exist_ok=True)
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,
 'axes.grid':True,'grid.alpha':.25,'figure.dpi':200,'savefig.bbox':'tight'})
C=['#2e7d6b','#d98e4a','#7a6fb0','#c05a6e']
def save(fig,name): fig.savefig(OUT/name); plt.close(fig); print(name)
rng=np.random.default_rng(7)
# title background: extract jpeg from optimized svg
svg=(pathlib.Path.home()/'workspace/your_files/p006-presentation/public/bg-1.svg').read_text()
m=re.search(r'base64,([A-Za-z0-9+/=]+)',svg)
(OUT/'title-bg.jpg').write_bytes(base64.b64decode(m.group(1)))
# 1 architecture
fig,ax=plt.subplots(figsize=(9,2.6)); ax.axis('off')
boxes=['IQ file','Welch PSD\ncount peaks','Mix + filter\nper source','CFO + timing\nfit','Average per\nsymbol','Classify\n(3 methods)','Report:\ncarrier, BW,\nmodulation, bits']
for i,b in enumerate(boxes):
    ax.add_patch(FancyBboxPatch((i*1.42,.35),1.25,.55,boxstyle='round,pad=0.04',fc=['#dcebe2','#f6e3c8','#e3def2','#f3d9de'][i%4],ec='#555'))
    ax.text(i*1.42+.625,.625,b,ha='center',va='center',fontsize=8)
    if i<6: ax.annotate('',xy=((i+1)*1.42-.03,.625),xytext=(i*1.42+1.28,.625),arrowprops=dict(arrowstyle='->'))
ax.set_xlim(-.1,10); ax.set_ylim(0,1.2); save(fig,'fig01-architecture.png')
# 2 constellations sim
const={'BPSK':np.array([-1,1],complex),'QPSK':np.exp(1j*(np.pi/4+np.arange(4)*np.pi/2)),
'8-PSK':np.exp(1j*np.arange(8)*np.pi/4),
'16-QAM':np.array([x+1j*y for x in(-3,-1,1,3) for y in(-3,-1,1,3)],complex)/np.sqrt(10)}
fig,axes=plt.subplots(2,4,figsize=(8.6,4.2))
for col,(name,pts) in enumerate(const.items()):
 for row,noise in enumerate((.03,.22)):
  ax=axes[row,col]; idx=rng.integers(0,len(pts),500)
  z=pts[idx]+noise*(rng.normal(size=500)+1j*rng.normal(size=500))/np.sqrt(2)
  ax.scatter(z.real,z.imag,s=3,alpha=.5,color=C[col]); ax.scatter(pts.real,pts.imag,s=80,facecolors='none',edgecolors='red')
  ax.set_xlim(-1.6,1.6);ax.set_ylim(-1.6,1.6);ax.set_xticks([]);ax.set_yticks([]);ax.set_aspect('equal')
  if row==0: ax.set_title(name)
axes[0,0].set_ylabel('clean');axes[1,0].set_ylabel('noisy');save(fig,'fig02-constellations.png')
# 3 pulse + sinc
fig,ax=plt.subplots(1,2,figsize=(8.6,3))
sym=np.array([1,-1,-1,1,1]); ax[0].step(np.arange(5*8),np.repeat(sym,8),where='post');ax[0].set_xlabel('sample');ax[0].set_ylabel('symbol value');ax[0].set_title('Rectangular pulse (repeat)')
f=np.linspace(-4,4,800); ax[1].plot(f,20*np.log10(np.abs(np.sinc(f))+1e-4));ax[1].set_ylim(-50,5);ax[1].set_xlabel('f / Rs');ax[1].set_ylabel('dB');ax[1].set_title('Its spectrum: sinc, nulls at multiples of Rs')
save(fig,'fig03-pulse.png')
# 4 PSD sim
f=np.linspace(-2,2,1600)
def psd(snr):
 floor=10**(-snr/10);y=np.full_like(f,floor)
 for c in (-1.05,.12,1.18): y+=np.sinc((f-c)/.0625)**2*.9
 return 10*np.log10(y/(1+floor))+rng.normal(0,.35,f.size)
fig,ax=plt.subplots(figsize=(8.6,3.4));ax.plot(f,psd(15),label='15 dB SNR');ax.plot(f,psd(-9),label='-9 dB SNR')
for c in (-1.05,.12,1.18): ax.axvline(c,color='gray',ls=':')
ax.set_xlabel('frequency offset (MHz)');ax.set_ylabel('PSD (dB, relative)');ax.legend(frameon=False);save(fig,'fig04-psd.png')
# 5 Welch variance
fig,ax=plt.subplots(figsize=(8.6,3.2));x=np.arange(400)
base=np.exp(-((x-200)/40)**2)*8
ax.plot(x,base+rng.normal(0,2.2,400),alpha=.6,label='one FFT (noisy estimate)')
ax.plot(x,base+rng.normal(0,2.2/np.sqrt(31),400),lw=2,label='Welch average, 31 segments')
ax.set_xlabel('frequency bin');ax.set_ylabel('power (dB, illustrative)');ax.legend(frameon=False);save(fig,'fig05-welch.png')
# 6 threshold diagram
fig,ax=plt.subplots(figsize=(8.6,3.4));y=psd(12);ax.plot(f,y)
ax.axhline(-14,color=C[1],ls='--',label='robust floor (35th percentile)')
ax.axhline(-8,color=C[3],ls='--',label='floor + 6 dB threshold')
for c in (-1.05,.12,1.18): ax.plot(c,0,'v',color='k')
ax.set_xlabel('frequency offset (MHz)');ax.set_ylabel('integrated PSD (dB)');ax.legend(frameon=False,fontsize=8);save(fig,'fig06-threshold.png')
# 7 filter mask
fig,ax=plt.subplots(figsize=(8.6,3.2));ff=np.linspace(-1.5,1.5,600)
mask=np.where(np.abs(ff)<.325,1,np.where(np.abs(ff)>.45,0,.5*(1+np.cos(np.pi*(np.abs(ff)-.325)/.125))))
ax.plot(ff,mask,lw=2);ax.fill_between(ff,mask,alpha=.2);ax.set_xlabel('frequency after mixing (MHz)');ax.set_ylabel('mask gain')
ax.set_title('Cosine-tapered mask, cutoff 2.6 Rs = 325 kHz');save(fig,'fig07-mask.png')
# 8 CFO spin
fig,ax=plt.subplots(1,2,figsize=(7.6,3.6),sharex=True,sharey=True)
pts=const['QPSK'];idx=rng.integers(0,4,800);t=np.arange(800)
z=pts[idx]*np.exp(1j*2*np.pi*.004*t)+.05*(rng.normal(size=800)+1j*rng.normal(size=800))
ax[0].scatter(z.real,z.imag,s=3,alpha=.5);ax[0].set_title('residual CFO: cloud spins into a ring')
z2=z*np.exp(-1j*2*np.pi*.004*t);ax[1].scatter(z2.real,z2.imag,s=3,alpha=.5,color=C[0]);ax[1].set_title('after correction: QPSK again')
for a in ax: a.set_aspect('equal');a.set_xlim(-1.6,1.6);a.set_ylim(-1.6,1.6)
save(fig,'fig08-cfo.png')
# 9 timing
fig,ax=plt.subplots(figsize=(8.6,3.2));sym=rng.choice([-1,1],12);wave=np.repeat(sym,32)+rng.normal(0,.25,384)
ax.plot(wave,alpha=.7,label='samples');ax.step(np.arange(0,384,32),sym,where='post',lw=2,label='true symbols')
for b in range(0,384,32): ax.axvline(b,color='gray',ls=':',alpha=.6)
ax.set_xlabel('sample');ax.set_title('Boundaries every 32 samples; average inside each block');ax.legend(frameon=False);save(fig,'fig09-timing.png')
# 10 moment features sim
feats={}
for name,pts in const.items():
 idx=rng.integers(0,len(pts),20000);z=pts[idx]+.12*(rng.normal(size=20000)+1j*rng.normal(size=20000))
 z=z/np.sqrt(np.mean(np.abs(z)**2));mag=np.abs(z);ph=z/np.maximum(mag,1e-8)
 feats[name]=[np.mean(mag**4),np.mean(mag**6)]+[abs(np.mean(ph**k)) for k in (2,4,8,16)]
fig,ax=plt.subplots(figsize=(8.6,3.6));labels=['E|z|^4','E|z|^6','|E e^{j2t}|','|E e^{j4t}|','|E e^{j8t}|','|E e^{j16t}|']
x=np.arange(6);w=.19
for i,(n,v) in enumerate(feats.items()): ax.bar(x+(i-1.5)*w,v,w,label=n,color=C[i])
ax.set_xticks(x,labels,fontsize=8);ax.set_ylabel('feature value');ax.legend(frameon=False,ncol=4,fontsize=8);save(fig,'fig10-features.png')
# real results
S=pd.read_csv(R/'summary.csv')
svm=S[S.classifier=='svm']
# 11 exact count CI
fig,ax=plt.subplots(figsize=(8.6,3.6))
ax.plot(svm.snr_db,svm.source_count_exact_mean,'o-',color=C[0])
ax.fill_between(svm.snr_db,svm.source_count_exact_ci_low,svm.source_count_exact_ci_high,alpha=.2,color=C[0],label='Wilson 95% interval')
ax.set_xlabel('SNR (dB)');ax.set_ylabel('exact source-count rate');ax.set_ylim(-.03,1.05);ax.legend(frameon=False);save(fig,'fig11-count.png')
# 12 F1 all
fig,ax=plt.subplots(figsize=(8.6,3.6))
for i,cl in enumerate(['constellation','glrt','svm']):
 d=S[S.classifier==cl];ax.plot(d.snr_db,d.modulation_macro_f1_mean,'o-',color=C[i],label=cl)
 ax.fill_between(d.snr_db,d.modulation_macro_f1_ci_low,d.modulation_macro_f1_ci_high,alpha=.15,color=C[i])
ax.set_xlabel('SNR (dB)');ax.set_ylabel('modulation macro-F1');ax.legend(frameon=False);save(fig,'fig12-f1.png')
# 13 carrier RMSE
fig,ax=plt.subplots(figsize=(8.6,3.4));d=svm.dropna(subset=['carrier_rmse_hz_mean'])
ax.semilogy(d.snr_db,d.carrier_rmse_hz_mean,'o-',color=C[2]);ax.set_xlabel('SNR (dB)');ax.set_ylabel('carrier RMSE (Hz, log)');save(fig,'fig13-carrier-rmse.png')
# 14 BW + NMSE
fig,ax=plt.subplots(figsize=(8.6,3.4));d=svm.dropna(subset=['bandwidth_rmse_hz_mean'])
ax.plot(d.snr_db,d.bandwidth_rmse_hz_mean/1000,'o-',color=C[1],label='bandwidth RMSE (kHz)')
ax2=ax.twinx();ax2.plot(d.snr_db,d.nmse_mean,'s-',color=C[3],label='NMSE');ax2.set_ylabel('NMSE');ax2.grid(False)
ax.set_xlabel('SNR (dB)');ax.set_ylabel('bandwidth RMSE (kHz)')
h1,l1=ax.get_legend_handles_labels();h2,l2=ax2.get_legend_handles_labels();ax.legend(h1+h2,l1+l2,frameon=False,fontsize=8)
save(fig,'fig14-bw-nmse.png')
# 15 time
fig,ax=plt.subplots(figsize=(8.6,3.4))
for i,cl in enumerate(['constellation','glrt','svm']):
 d=S[S.classifier==cl];ax.plot(d.snr_db,d.processing_time_s_mean,'o-',color=C[i],label=cl)
ax.set_xlabel('SNR (dB)');ax.set_ylabel('processing time (s/capture)');ax.legend(frameon=False);save(fig,'fig15-time.png')
# 16 sensitivity
sens=pd.read_csv(R/'sensitivity/sensitivity_summary.csv')
params=['interference_to_signal_db','samples_per_symbol','source_count','symbol_count','snr_db']
titles={'interference_to_signal_db':'interference (dB)','samples_per_symbol':'samples/symbol','source_count':'source count','symbol_count':'symbols/capture','snr_db':'SNR (dB)'}
fig,axes=plt.subplots(1,5,figsize=(10,3),sharey=True)
for ax,pname in zip(axes,params):
 d=sens[(sens.parameter==pname)&(sens.classifier=='constellation')].sort_values('value')
 ax.plot(d.value,d.modulation_macro_f1_mean,'o-',color=C[0],label='F1')
 ax.plot(d.value,d.source_count_exact_mean,'s--',color=C[1],label='exact count')
 ax.set_xlabel(titles[pname],fontsize=8);ax.tick_params(labelsize=7)
axes[0].set_ylabel('rate');axes[0].legend(frameon=False,fontsize=7);save(fig,'fig16-sensitivity.png')
# 17 threshold calibration
cal=json.load(open(R/'threshold_calibration.json'))['summary']
fig,ax=plt.subplots(figsize=(7.6,3.2));ax.plot([c['peak_threshold_db'] for c in cal],[c['source_count_mae'] for c in cal],'o-')
ax.axvline(6,color=C[3],ls='--',label='selected 6 dB');ax.set_xlabel('peak threshold (dB)');ax.set_ylabel('source-count MAE (calibration)')
ax.legend(frameon=False);save(fig,'fig17-calibration.png')
# 18 full-range comparison
means=S.groupby('classifier').modulation_macro_f1_mean.mean()
fig,ax=plt.subplots(figsize=(7.6,3.4));ax.bar(['constellation\nfit','GLRT','SVM'],[means['constellation'],means['glrt'],means['svm']],color=C[:3])
for i,v in enumerate([means['constellation'],means['glrt'],means['svm']]): ax.text(i,v+.015,f'{v:.3f}',ha='center')
ax.set_ylabel('trial-averaged macro-F1, -15..27 dB');ax.set_ylim(0,.75);save(fig,'fig18-comparison.png')
print('full-range F1',dict(means.round(4)))
print(S[S.snr_db>=6].groupby('classifier').modulation_macro_f1_mean.mean().round(4).to_dict())
