"""Local English lyric transcription. All timestamps are relative to the original mix."""
import subprocess
import numpy as np
import soundfile as sf
import torch, torchaudio as ta, whisper

torch.set_num_threads(6)

@torch.inference_mode()
def separate(folder, report):
    report(3,'Decoding audio')
    subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-i',str(folder/'input'),'-vn','-ac','2','-ar','44100','-c:a','pcm_s16le',str(folder/'mix.wav')],check=True)
    x,sr=sf.read(folder/'mix.wav',dtype='float32')
    if len(x)<sr: raise ValueError('Please use at least one second of audio.')
    report(6,'Loading Demucs')
    model=ta.pipelines.HDEMUCS_HIGH_MUSDB_PLUS.get_model().eval()
    n=sr*6
    with sf.SoundFile(folder/'vocals.wav','w',sr,2,subtype='PCM_24') as dest:
        for i in range(0,len(x),n):
            z=torch.tensor(x[max(i-sr,0):i+n+sr].T.copy())
            m=z.mean(0); std=m.std().clamp_min(1e-5)
            y=model(((z-m.mean())/std)[None])[0,model.sources.index('vocals')]*std+m.mean()
            off=min(sr,i)
            dest.write(y[:,off:off+n].T.numpy())
            report(6+40*min(i+n,len(x))/len(x),'Isolating vocals')
    assert sf.info(folder/'vocals.wav').frames==len(x)

def audio(folder):
    x,sr=sf.read(folder/'vocals.wav',dtype='float32')
    return ta.functional.resample(torch.tensor(x.mean(1)),sr,16000).numpy()

def recognize(folder,report):
    y=audio(folder)
    report(47,'Loading Whisper')
    model=whisper.load_model('small.en',device='cpu')
    # Cut near quiet valleys so a long instrumental intro cannot anchor the first word.
    energy=np.sqrt(np.mean(y[:len(y)//1600*1600].reshape(-1,1600)**2,1))
    active=np.where(np.convolve(energy,np.ones(5)/5,"same")>max(.008,np.percentile(energy,95)*.16))[0]
    if not len(active): raise ValueError('No clear vocals detected.')
    start=max(0,int(active[0])-5)
    words=[]
    while start<len(energy):
        end=len(energy)
        if end-start>300:
            end=start+235+int(np.argmin(np.convolve(energy[start+233:start+286],np.ones(5),'valid')))
        a=y[start*1600:min(start+300,end+25)*1600]
        if np.max(energy[start:end])>.009:
            result=model.transcribe(a,language='en',word_timestamps=True,temperature=0,fp16=False,condition_on_previous_text=False,hallucination_silence_threshold=None)
            for seg in result['segments']:
                for w in seg['words']:
                    t=w['word'].strip().lower().strip('.,!?–—"♪ ')
                    if start+w["start"]*10>=end or not t or w['end']<=w['start']: continue
                    words.append(dict(text=t,start=round(start/10+w['start'],3),end=round(start/10+w['end'],3),prob=round(w['probability'],3)))
        start=end
        report(48+34*start/len(energy),'Transcribing vocals')
    return words
