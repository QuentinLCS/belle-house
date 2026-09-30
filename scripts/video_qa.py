"""Deterministic video/audio signal checks. Does not listen or approve delivery."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
from export_media import probe


def inspect(path, master):
    path,master=Path(path),Path(master)
    info,original=probe(path),probe(master)
    if info['kind']!='video' or original['kind']!='video':
        raise ValueError('Video input and original required')
    result=subprocess.run(['ffmpeg','-hide_banner','-nostdin','-xerror','-i',str(path),
        '-map','0:v:0','-map','0:a:0','-af','astats=metadata=1:reset=0',
        '-f','null','-'],capture_output=True,text=True)
    def metric(name):
        matches=re.findall(re.escape(name)+r':\s*([-+\w.]+)',result.stderr)
        return float(matches[-1]) if matches else None
    peak,rms=metric('Peak level dB'),metric('RMS level dB')
    finite=peak is not None and rms is not None and math.isfinite(peak) and math.isfinite(rms)
    checks={'video_decode_complete':result.returncode==0,'audio_decode_complete':result.returncode==0,
        'audio_present':info['audio'],'audio_non_silent':finite and rms>-60,
        'audio_no_clipping':finite and peak<-.1 and metric('Number of NaNs')==0 and metric('Number of Infs')==0,
        'native_resolution':all(x<=y for x,y in zip(info['size'],original['size']))}
    return {'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'file':str(path),
        'source_sha256':hashlib.sha256(master.read_bytes()).hexdigest(),'info':info,
        'checks':checks,'audio_metrics':{'peak_dbfs':peak,'rms_dbfs':rms},
        'listened':False,'normal_speed_playback_perceived':False,
        'limitation':'Signal checks do not establish sound identity, synchronization, taste or perceptual smoothness.'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('video',type=Path)
    p.add_argument('--master',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=inspect(a.video,a.master);a.output.write_text(json.dumps(r,indent=2)+'\n')
    print(json.dumps({'checks':r['checks'],'report':str(a.output)}))
