from xml.etree import ElementTree as ET
from fractions import Fraction
import soundfile as sf

def make(folder, data):
    rate=Fraction(data['rate'])
    assert rate in map(Fraction,['24','25','30','60','24000/1001','30000/1001','60000/1001'])
    info=sf.info(folder/'mix.wav')
    total=round(info.duration*rate)
    def time(n):
        return f'{n*rate.denominator}/{rate.numerator}s'
    def add(parent,tag,**args):
        return ET.SubElement(parent,tag,args)
    name=data['name']+' • Lyrics'
    root=ET.Element('fcpxml',version='1.9')
    res=add(root,'resources')
    add(res,'format',id='r1',frameDuration=time(1),width='1080',height='1920',colorSpace='1-1-1 (Rec. 709)')
    add(res,'effect',id='r2',name='Basic Title',uid='.../Titles.localized/Bumper:Opener.localized/Basic Title.localized/Basic Title.moti')
    event=add(add(root,'library'),'event',name=name)
    project=add(event,'project',name=name)
    seq=add(project,'sequence',format='r1',duration=time(total),tcStart='0s',tcFormat='NDF',audioLayout='stereo',audioRate='48k')
    gap=add(add(seq,'spine'),'gap',name='Gap',start='0s',offset='0s',duration=time(total))
    if data['mix']:
        asset=add(res,'asset',id='r3',name=data['name'],start='0s',duration=f'{info.frames}/{info.samplerate}s',hasAudio='1',audioSources='1',audioChannels='2',audioRate=str(info.samplerate))
        add(asset,'media-rep',kind='original-media',src=(folder/'mix.wav').resolve().as_uri())
        add(gap,'asset-clip',ref='r3',name=data['name'],lane='-1',offset='0s',start='0s',duration=time(min(total,int(info.duration*rate))),audioRole='music')
    prev=0
    for i,cue in enumerate(data['cues']):
        start=round(cue['start']*rate); end=min(total,round(cue['end']*rate))
        if start<prev or end<=start: raise ValueError(f"Check the timing around {cue['start']:.2f}s. Each word needs at least one frame.")
        prev=end
        t=add(gap,'title',ref='r2',lane='1',offset=time(start),start='0s',duration=time(end-start),name=cue['show'].split()[-1]+' • Reveal')
        key='9999/999166631/999166633/2/'
        add(t,'param',name='Flatten',key=key+'351',value='1')
        add(t,'param',name='Alignment',key=key+'354/999169573/401',value='1 (Center)')
        txt=add(t,'text')
        for j,part in enumerate([cue['show'],cue['hide']]):
            if not part: continue
            ref=f'ts{i}_{j}'
            add(txt,'text-style',ref=ref).text=part
            add(add(t,'text-style-def',id=ref),'text-style',font='Helvetica Neue',fontFace='Bold',fontSize=str(data['size']),fontColor='1 1 1 '+str(1-j),alignment='center',shadowColor='0 0 0 0' if j else '0 0 0 0.65',shadowOffset='5 315',shadowBlurRadius='6')
        add(t,'adjust-transform',position='0 0')
    return b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'+ET.tostring(root,encoding='utf-8')
