from engine import audio, recognize, separate, torch, ta, np
def emissions(folder,y):
    model=ta.pipelines.WAV2VEC2_ASR_BASE_960H.get_model().eval()
    data=torch.tensor(y)
    parts=[]
    with torch.inference_mode():
        for i in range(0,len(y),320000):
            z=data[max(0,i-32000):i+352000]
            p=model(((z-z.mean())/z.std().clamp_min(1e-6))[None])[0][0].log_softmax(1)
            j=min(i//320,100);parts.append(p[j:j+1000])
    return torch.cat(parts)

def align(folder, words, y, p):
    labels=ta.pipelines.WAV2VEC2_ASR_BASE_960H.get_labels()
    energy=np.sqrt((y[:len(y)//320*320].reshape(-1,320)**2).mean(1))
    out=[]
    for w in words:
        text=w['text']
        a=round(w['start']*50); b=min(len(p),round(w['end']*50))
        if b<=a:continue
        segment=energy[a:b]
        if max(segment)<.004:continue
        start=a
        threshold=max(.007,np.percentile(segment,90)*.23)
        strong=np.flatnonzero(segment>=threshold)
        if len(strong):start+=max(0,int(strong[0])-1)
        # Restrict forced alignment to the word's own Whisper window. CTC can
        # otherwise put an unrecognized sung vowel seconds into the following word.
        target=[labels.index(c) for c in text.upper() if c in labels[2:]]
        q=p[a:b]
        if target and len(q)>2*len(target):
            path,score=ta.functional.forced_align(q[None],torch.tensor([target]))
            ids=torch.where(path[0]>0)[0]
            first=a+int(ids[0])
            strength=float(score[0,ids].exp().mean())
            if strength>.14:
                start=max(start,min(first-3,a+10 if b-a<45 else b-8))
        if b-a>45 and len(strong):
            # Look for the last quiet-to-loud transition after a held note.
            quiet=np.flatnonzero(segment[:max(1,len(segment)-12)]<threshold*.6)
            if len(quiet) and quiet[-1]>6 and max(segment[quiet[-1]:])>threshold:
                start=max(start,a+int(quiet[-1])-1)
        start=min(max(start,a),b-1)
        if out and start/50-out[-1]["start"]<.059:
            if w['prob']<.3: continue
            start=round(out[-1]['start']*50)+3
        if start>=len(p)-3:continue
        out.append(dict(text=text,start=start/50,end=max((start+3)/50,b/50),review=bool(w['prob']<.6)))
    if not out: raise ValueError('No lyrics recognized. Try a vocal stem or a clearer mix.')
    return out
