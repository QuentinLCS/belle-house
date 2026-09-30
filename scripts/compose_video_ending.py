#!/usr/bin/env python3
"""Finish full-frame crops with a shared fade to a standalone identity card; no inset photo."""
import argparse,json,re,subprocess,math
from pathlib import Path
from PIL import Image,ImageDraw,ImageColor
from compose_image_set import font,logo_image,paste_logo,PROFILES
from export_media import probe,sha
import brand_logos

def contrast(a,b):
 def luminance(color):
  rgb=[v/255 for v in ImageColor.getrgb(color)]
  linear=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in rgb]
  return sum(v*w for v,w in zip(linear,[.2126,.7152,.0722]))
 light,dark=sorted([luminance(a),luminance(b)],reverse=True)
 return (light+.05)/(dark+.05)

def logo_ink(background,requested='auto'):
 if requested=='auto':return max(['#000000','#FFFFFF'],key=lambda c:contrast(c,background))
 if requested.upper() not in {'#000000','#FFFFFF'}:raise ValueError('Logo colour must be auto, #000000 or #FFFFFF')
 if contrast(requested,background)<4.5:raise ValueError('Logo colour has insufficient contrast against the identity background')
 return requested.upper()

def card(size,name,brand,logo_path,background,logo_color='auto',subtitle='',subtitle_scale=.48,subtitle_gap_em=.22):
 W,H=size;im=Image.new('RGBA',(W,H),background);d=ImageDraw.Draw(im)
 ink=logo_ink(background,logo_color)
 text_color=brand_color=ink
 size=min(W*.075,H*.10)
 while d.textlength(name,font=font(size,serif=True))>W*.82 and size>18:size-=1
 if d.textlength(name,font=font(size,serif=True))>W*.82:raise ValueError('Perfume name needs a reviewed multiline layout')
 d.text((W*.5,H*.5),name,font=font(size,serif=True),fill=text_color,anchor='mm')
 title_box=d.textbbox((W*.5,H*.5),name,font=font(size,serif=True),anchor='mm')
 subtitle_box=None;subtitle_size=None
 if subtitle:
  if not 0<subtitle_scale<1 or not 0<=subtitle_gap_em<1:raise ValueError('Invalid subtitle proportions')
  subtitle_size=max(14,round(size*subtitle_scale))
  while d.textlength(subtitle,font=font(subtitle_size))>W*.82 and subtitle_size>14:subtitle_size-=1
  if d.textlength(subtitle,font=font(subtitle_size))>W*.82:raise ValueError('Perfume subtitle needs a reviewed multiline layout')
  subtitle_y=title_box[3]+max(6,round(size*subtitle_gap_em))
  d.text((W*.5,subtitle_y),subtitle,font=font(subtitle_size),fill=text_color,anchor='mt')
  subtitle_box=d.textbbox((W*.5,subtitle_y),subtitle,font=font(subtitle_size),anchor='mt')
  if subtitle_box[3]>=H*.63:raise ValueError('Perfume subtitle overlaps the logo area')
 logo=logo_image(logo_path,color=ink);width=min(W*.24,H*.25);layer=logo.copy();layer.thumbnail((round(width),round(width)),Image.Resampling.LANCZOS)
 logo_x,logo_y=round((W-layer.width)/2),round(H*.65)
 im.alpha_composite(layer,(logo_x,logo_y))
 visible=layer.getchannel('A').getbbox()
 store_top=logo_y+visible[1]
 text_bottom=(subtitle_box or title_box)[3]
 balanced_gap=store_top-text_bottom
 brand_layer=Image.new('RGBA',(W,H),(0,0,0,0))
 brand_receipt=brand_logos.paste(brand_layer,brand,(W*.25,H*.335,W*.5,H*.085),ink)
 shift=round(title_box[1]-balanced_gap-brand_receipt['bounds'][3])
 if brand_receipt['bounds'][1]+shift<0:raise ValueError('Balanced identity spacing exceeds canvas')
 im.alpha_composite(brand_layer,(0,shift))
 brand_receipt['bounds']=[v+shift if i in (1,3) else v for i,v in enumerate(brand_receipt['bounds'])]

 im.info['identity_layout']={'title':name,'subtitle':subtitle,'title_font_size':size,'subtitle_font_size':subtitle_size,'title_bounds':title_box,'subtitle_bounds':subtitle_box,'brand_logo':brand_receipt,'brand_to_identity_gap':title_box[1]-brand_receipt['bounds'][3],'identity_to_store_gap':balanced_gap}
 return im

def ending_timing(source_duration, hold, transition, extend, video_format='short'):
 if not all(math.isfinite(v) for v in [source_duration,hold,transition,extend]):raise ValueError('Ending timing must be finite')
 if not 0<transition<hold or extend<0:raise ValueError('Invalid ending or extension duration')
 duration=source_duration+extend
 if duration<=hold:raise ValueError('Ending would replace the entire scene')
 if hold-transition<extend:raise ValueError('Extension must be fully covered by the identity card')
 # Output is 24 fps. Do not accept a nominal value that exceeds eight seconds.
 encoded_duration=math.ceil(duration*24-1e-5)/24
 if video_format=='short':
  if not 4<=encoded_duration<=8:raise ValueError('Longer ending would exceed the short-video limit; shorten the source or ending extension')
 elif video_format=='feature':
  if not 10<=encoded_duration<=30:raise ValueError('Feature export must remain between 10 and 30 seconds')
 else:raise ValueError('Unknown video format')
 return duration,duration-hold


def compose(manifest,output,name,brand,logo_path,background='#E8DDCA',hold=None,transition=None,logo_color='auto',extend=None,video_format='short',subtitle=''):
 policy=json.loads((Path(__file__).resolve().parents[1]/'config/workflow.json').read_text())['video_format_policy']['ending']
 hold=policy['feature_hold_seconds' if video_format=='feature' else 'short_hold_seconds'] if hold is None else hold
 transition=policy['transition_seconds'] if transition is None else transition
 extend=policy['extension_seconds'] if extend is None else extend
 if not re.fullmatch(r'#[0-9a-fA-F]{6}',background):raise ValueError('Invalid background')
 ink=logo_ink(background,logo_color)
 manifest=Path(manifest);source=json.loads(manifest.read_text());output=Path(output)
 if output.exists():raise ValueError('Choose a new output revision')
 if not 0<transition<hold:raise ValueError('Transition must be shorter than ending')
 output.mkdir(parents=True);records=[]
 for entry in source['exports']:
  if entry.get('ending'):raise ValueError('Use clean crops, not an already finished video')
  if entry.get('overlay'):raise ValueError('Use clean full-frame crops without pre-existing overlays')
  g=entry['geometry']
  if g['fit']!='crop' or g['offset']!=[0,0] or g['scaled_content_size']!=g['output_size']:raise ValueError('Moving scene must fill the entire canvas')
  video=manifest.parent/entry['filename']
  if sha(video)!=entry['output_sha256']:raise ValueError('Source crop changed')
  meta=probe(video);source_duration=meta['duration']
  duration,start=ending_timing(source_duration,hold,transition,extend,video_format)
  png=output/(entry['profile']+'-identity.png')
  identity=card(meta['size'],name,brand,logo_path,background,ink,subtitle,policy.get('subtitle_scale',.48),policy.get('subtitle_gap_em',.22))
  identity.save(png)
  dest=output/entry['filename']
  filters=f'[1:v]format=rgba,fade=t=in:st={start}:d={transition}:alpha=1[card];[0:v]tpad=stop_mode=clone:stop_duration={extend}[scene];[scene][card]overlay=0:0:shortest=1:format=auto[out]'
  audio_args=['-af',f'afade=t=out:st={max(0,source_duration-.45)}:d=0.45,apad=pad_dur={extend}'] if meta.get('audio') else []
  subprocess.run(['ffmpeg','-v','error','-nostdin','-n','-i',str(video),'-loop','1','-framerate','24','-i',str(png),'-filter_complex',filters,'-map','[out]','-map','0:a:0?','-t',str(duration),'-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-r','24','-c:a','aac',*audio_args,'-movflags','+faststart',str(dest)],check=True)
  actual=probe(dest)
  if actual['size']!=meta['size'] or abs(actual['duration']-duration)>.05:raise ValueError('Output geometry/duration changed')
  records.append({**entry,'input_crop_sha256':sha(video),'output_sha256':sha(dest),'output_info':actual,'ending':{'mode':'standalone_identity_card','name':name,'brand':brand,'brand_logo':identity.info['identity_layout']['brand_logo'],'logo_sha256':sha(logo_path),'logo_color':ink,'logo_color_mode':logo_color,'logo_contrast_ratio':round(contrast(ink,background),3),'card_sha256':sha(png),'background':background,'fade_start_seconds':start,'fade_duration_seconds':transition,'card_hold_seconds':hold-transition,'ending_total_seconds':hold,'extension_seconds':extend,'source_duration_seconds':source_duration,'video_format':video_format,'audio_tail':'original audio faded naturally, silent extension; no synthetic stretching','name_anchor':[.5,.5],'brand_anchor':[.5,.38],'logo_top':.65,'no_photo_on_card':True},'approved_for_delivery':False})
  records[-1]['ending'].update(subtitle=subtitle,identity_layout=identity.info['identity_layout'])
 result={'schema_version':1,'source_export_manifest_sha256':sha(manifest),'new_model_calls':0,'delivery_approval':False,'exports':records}
 (output/'manifest.json').write_text(json.dumps(result,indent=2)+'\n');return {'exports':len(records),'output':str(output),'new_model_calls':0}

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('manifest',type=Path);p.add_argument('output',type=Path);p.add_argument('--name',required=True);p.add_argument('--brand',required=True);p.add_argument('--subtitle',default='',help='Verified variant/subtitle; rendered smaller directly below the main perfume name');p.add_argument('--logo',type=Path,required=True);p.add_argument('--background',default='#E8DDCA');p.add_argument('--logo-color',default='auto',help='auto selects black/white for contrast; or #000000 / #FFFFFF');p.add_argument('--hold',type=float,help='Total ending including transition; defaults from workflow config');p.add_argument('--transition',type=float);p.add_argument('--extend',type=float,help='Added identity-card time, no extra generated footage');p.add_argument('--video-format',choices=['short','feature'],default='short');a=p.parse_args()
 print(json.dumps(compose(a.manifest,a.output,a.name,a.brand,a.logo,a.background,a.hold,a.transition,a.logo_color,a.extend,a.video_format,a.subtitle)))
if __name__=='__main__':main()
