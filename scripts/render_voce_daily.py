"""Reusable, manifest-driven original VOCE visual essays. No publishing credentials."""
import hashlib
import json
import math
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

SERIES = {"health": "HEALTH / PREVENTIVE MEDICINE", "quantum-sdk": "QUANTUM SDK / COMPUTE", "mcp": "MCP / INTELLIGENT AGENTS"}
VISUALS = {"cells", "comparison", "flow", "network", "circuit", "hybrid", "shield", "signal", "layers", "measurement"}
REQUEST = re.compile(r"render-requests/(\d{4}-\d{2}-\d{2})-(health|quantum-sdk|mcp)-([a-z0-9][a-z0-9-]{2,48})\.json")
FONT = {"serif": "Cormorant.ttf", "sans": "Inter.ttf"}
GREEN = "#054B36"
IVORY = "#EFEAE0"

class RenderError(ValueError):
    pass

def need(ok, message):
    if not ok:
        raise RenderError(message)

def text(value, max_length, label):
    need(isinstance(value, str) and 0 < len(value.strip()) <= max_length and value == value.strip(), "Invalid "+label)
    need(not any(ord(c)<32 for c in value), "Control characters in "+label)
    return value

def canonical(link):
    need(isinstance(link,str),"Missing resource link")
    u=urlsplit(link)
    need(u.scheme=="https" and u.netloc=="voce.life" and u.path.startswith("/"),"Resource must be canonical VOCE HTTPS URL")
    return link

def validate(path, m):
    match=REQUEST.fullmatch(str(path))
    need(match is not None,"Invalid immutable render request path")
    day, series, slug=match.groups()
    need(date.fromisoformat(day).isoformat()==day,"Invalid publication date")
    need(m.get("date")==day and m.get("series")==series,"Manifest date/series mismatch")
    need(m.get("language")=="en","Only English original shorts")
    need(m.get("editorial_approved") is True and m.get("non_overlap_reviewed") is True,"Editorial and catalogue review required before render")
    for k,n in (("topic",140),("angle",300),("title",100)):
        text(m.get(k),n,k)
    link=canonical(m.get("resource_link"))
    sources=m.get("sources")
    need(isinstance(sources,list) and 1 <= len(sources) <= 6 and all(isinstance(s,str) and urlsplit(s).scheme=="https" and bool(urlsplit(s).hostname) and urlsplit(s).username is None for s in sources),"Primary HTTPS source URLs required")
    desc=m.get("description")
    need(isinstance(desc,str) and 20<=len(desc)<4500 and link in desc and all(s in desc for s in sources),"Description must contain all sources and the exact VOCE link")
    terms=m.get("match_terms")
    need(isinstance(terms,list) and 2 <= len(terms) <= 40 and all(isinstance(t,str) and 3<=len(t)<=100 for t in terms),"Distinctive multilingual non-overlap terms required")
    scenes=m.get("scenes")
    need(isinstance(scenes,list) and len(scenes)==3,"Exactly three scenes required")
    for s in scenes:
        need(isinstance(s,dict),"Invalid scene")
        text(s.get("heading"),54,"heading")
        text(s.get("caption"),72,"caption")
        text(s.get("narration"),400,"narration")
        need(s.get("visual") in VISUALS,"Unknown schematic visual")
        labels=s.get("labels")
        need(isinstance(labels,list) and 1<=len(labels)<=3,"One to three meaningful schematic labels")
        for label in labels: text(label,23,"visual label")
    script=" ".join(s["narration"] for s in scenes)
    need(60<=len(script.split())<=104,"Narration requires 60–104 words")
    need("[VOCE](/ˈvotʃe/)" in scenes[-1]["narration"] and "dot life" in scenes[-1]["narration"] and "No one left unheard" in scenes[-1]["narration"],"VOCE spoken brand, domain and signature required in last scene")
    cta=scenes[-1]["narration"].lower()
    keywords={"health":("health","research","prevention","medicine"),"quantum-sdk":("sdk","quantum","compute"),"mcp":("mcp","agent","tools")}
    need(any(word in cta for word in keywords[series]),"Last scene must invite viewers to the relevant VOCE service")
    need(m.get("made_for_kids") is False and isinstance(m.get("contains_synthetic_media"),bool),"Audience and synthetic-content decision required")
    need(m.get("history") and isinstance(m["history"],dict),"Editorial history evidence required")
    tag="daily-"+day+"-"+series+"-"+slug
    return {"file":str(path),"tag":tag,"series":series,"artifact":day+"-"+series+"-"+slug,"filename":"VOCE_"+series.replace("-","_")+"_"+slug.replace("-","_")+"_VVIC.mp4"}

def read_manifest(path):
    p=Path(path); m=json.loads(p.read_text())
    return m, validate(p,m)

def batch(changes):
    matches=[(status,path) for status,path in changes if path.startswith("render-requests/")]
    need(len(matches)<=3,"At most three new requests per batch")
    rows=[]
    for status,path in matches:
        need(status=="A","Render requests are immutable; create a new request for a new version")
        _, meta=read_manifest(path)
        rows.append(meta)
    need(len({r["series"] for r in rows})==len(rows),"Only one render request per series in a batch")
    return rows

def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def font(path, size, weight):
    from PIL import ImageFont
    f=ImageFont.truetype(path,size)
    f.set_variation_by_axes([weight if a["name"]==b"Weight" else a["default"] for a in f.get_variation_axes()])
    return f

def wrap(draw, value, f, limit, max_lines):
    lines=[]
    for word in value.split():
        need(draw.textlength(word,font=f)<=limit,"Text word exceeds safe visual width")
        if lines and draw.textlength(lines[-1]+" "+word,font=f)<=limit:
            lines[-1]+=" "+word
        else:
            lines.append(word)
    need(len(lines)<=max_lines,"Too many lines for safe visual area")
    return lines

def make_frame(m, scene, t, duration, base, dust, fonts):
    from PIL import Image, ImageDraw, ImageFilter
    w,h=720,1280
    title,body,small,brand=fonts
    im=base.copy()
    d=ImageDraw.Draw(im)
    for x,y,z,ph in dust:
        px=(x+16*t*(z+.25))%w
        py=y+8*math.sin(t*.7+ph)
        r=1+z*2
        c=int(65+z*45)
        d.ellipse((px-r,py-r,px+r,py+r),fill=(c,c+35,c+20,255))
    layer=Image.new("RGBA",(w,h)); ld=ImageDraw.Draw(layer)
    gold=(231,205,151,255); mint=(156,189,171,255); dark=(10,67,53,255)
    labels=scene["labels"]
    def center(txt,x,y,f=small,color=IVORY):
        width=ld.textlength(txt,font=f)
        need(width<480,"Visual label too wide")
        ld.text((x-width/2,y),txt,font=f,fill=color)
    def node(x,y,label):
        ld.rounded_rectangle((x-92,y-34,x+92,y+34),radius=15,fill=dark,outline=mint,width=2)
        for j,line in enumerate(wrap(ld,label,small,165,2)):
            center(line,x,y-19+j*21)
    def dot(x,y,r=6):
        ld.ellipse((x-r,y-r,x+r,y+r),fill=gold)
    def pulse(x1,y1,x2,y2,k=0):
        ld.line((x1,y1,x2,y2),fill=mint,width=3)
        q=(t*.55+k*.29)%1
        dot(x1+(x2-x1)*q,y1+(y2-y1)*q)
    vis=scene["visual"]
    if vis in ("flow","layers"):
        ys=[535] if len(labels)==1 else [440+95*i for i in range(len(labels))]
        for i,(y,label) in enumerate(zip(ys,labels)):
            ld.rounded_rectangle((100,y-34,555,y+34),radius=16,fill=dark,outline=mint,width=2)
            center(label,328,y-12,body)
            if i: pulse(328,ys[i-1]+34,328,y-34,i)
    elif vis in ("network","hybrid"):
        node(328,435,labels[0])
        n=len(labels)-1
        if n==0:
            for x in (180,476):
                pulse(328,469,x,555)
                ld.ellipse((x-34,555,x+34,623),outline=mint,width=3)
                dot(x,589,7+3*math.sin(t))
        else:
            for i,label in enumerate(labels[1:]):
                x=328 if n==1 else (203 if i==0 else 453)
                pulse(328,480,x,570,i)
                node(x,606,label)
    elif vis in ("comparison","measurement"):
        xs=[328] if len(labels)==1 else ([205,450] if len(labels)==2 else [167,328,489])
        rad=57 if len(labels)>2 else 74
        for i,(x,label) in enumerate(zip(xs,labels)):
            cy=530+6*math.sin(t+i)
            ld.ellipse((x-rad,cy-rad,x+rad,cy+rad),fill=dark,outline=mint,width=3)
            for j in range(5):
                a=t*.42+j*2*math.pi/5+i
                dot(x+(rad*.65)*math.cos(a),cy+(rad*.65)*math.sin(a),5)
            for j,line in enumerate(wrap(ld,label,small,145,2)):
                center(line,x,632+j*22)
    elif vis=="circuit":
        for i,y in enumerate((440,530,620)):
            pulse(120,y,550,y,i)
            for x in (210,390):
                ld.rounded_rectangle((x-25,y-27,x+25,y+27),radius=6,fill=dark,outline=gold,width=2)
            if i<len(labels): center(labels[i],328,y+31)
    elif vis=="shield":
        x,y=328,520
        for i in range(3):
            r=118-i*21
            ld.polygon([(x,y-r),(x+r*.82,y-r*.42),(x+r*.72,y+r*.42),(x,y+r),(x-r*.72,y+r*.42),(x-r*.82,y-r*.42)],outline=mint,fill=dark,width=3)
        ld.line((x-36,y,x-10,y+28,x+41,y-35),fill=gold,width=8)
        for i,label in enumerate(labels): center(label,328,650+i*18)
    elif vis=="signal":
        for i,label in enumerate(labels):
            y=430+i*90
            ld.rounded_rectangle((110,y-29,550,y+44),radius=12,fill=dark,outline=mint,width=2)
            pts=[(125+j,y+12+13*math.sin(j/22+t*2+i)*math.sin(j/55+.8)) for j in range(405)]
            ld.line(pts,fill=gold,width=3)
            ld.text((123,y-24),label,font=small,fill=IVORY)
    else: # cell schematic, intentionally not a microscopy image
        for i,(x,y) in enumerate(((170,450),(328,430),(473,460),(235,590),(420,600))):
            x=x+5*math.sin(t+i); y=y+5*math.cos(t+i)
            r=54 if i%2 else 63
            for k in range(14,0,-1):
                q=k/14
                ld.ellipse((x-r*q,y-r*.72*q,x+r*q,y+r*.72*q),fill=(int(133+65*(1-q)),int(54+43*(1-q)),int(67+35*(1-q)),255))
            ld.ellipse((x-r*.42,y-r*.24,x+r*.42,y+r*.24),fill=(117,52,58,255))
        for i,label in enumerate(labels): center(label,328,658+i*19)
    im=Image.alpha_composite(im,layer.filter(ImageFilter.GaussianBlur(12)))
    im=Image.alpha_composite(im,layer)
    d=ImageDraw.Draw(im); x=76
    for ch in "VOCE":
        d.text((x,150),ch,font=brand,fill=IVORY)
        x+=d.textlength(ch,font=brand)+5.5
    d.text((76,275),SERIES[m["series"]],font=small,fill=IVORY)
    d.line((76,315,585,315),fill="#92B1A2",width=1)
    for j,line in enumerate(wrap(d,scene["heading"],title,515,2)): d.text((76,745+j*57),line,font=title,fill=IVORY)
    for j,line in enumerate(wrap(d,scene["caption"],body,515,2)): d.text((76,865+j*31),line,font=body,fill=IVORY)
    d.text((76,955),"voce.life",font=body,fill=IVORY)
    d.text((76,990),"No one left unheard",font=small,fill=IVORY)
    fade=max(0,min(1,t/.3,(duration-t)/.3))
    return Image.blend(Image.new("RGBA",(w,h),GREEN),im,fade).convert("RGB")

def render(path, out):
    # Imports stay out of the validation-only path.
    from kokoro import KPipeline
    from PIL import Image
    import numpy as np
    import soundfile as sf
    m,meta=read_manifest(path)
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    w,h,fps=720,1280,25
    yy,xx=np.mgrid[0:h,0:w]
    g=np.exp(-((xx-350)**2/140000+(yy-555)**2/125000))
    base=Image.fromarray(np.stack([5+19*g,52+39*g,36+27*g],-1).astype("uint8")).convert("RGBA")
    fonts=(font(FONT["serif"],53,500),font(FONT["sans"],24,400),font(FONT["sans"],19,400),font(FONT["serif"],100,500))
    rng=np.random.default_rng(int(hashlib.sha256(meta["tag"].encode()).hexdigest()[:8],16))
    dust=rng.uniform([0,310,0,0],[720,790,1,6.283],(100,4))
    p=KPipeline(lang_code="a",repo_id="hexgrad/Kokoro-82M",trf=False,device="cpu")
    voices=[np.concatenate([np.asarray(a) for _,_,a in p(s["narration"],voice="af_heart",speed=.85)]) for s in m["scenes"]]
    raw=sum(len(a) for a in voices)/24000
    target=min(43,max(32,raw))
    tempo=raw/target
    need(.7<=tempo<=1.4,"Unexpected narration duration; revise script")
    for i,(s,audio) in enumerate(zip(m["scenes"],voices)):
        src=out/f"{i}.wav"; paced=out/f"{i}-paced.wav"; segment=out/f"{i}.mp4"
        sf.write(src,audio,24000)
        subprocess.run(["ffmpeg","-loglevel","error","-y","-i",str(src),"-af",f"atempo={tempo}","-ar","24000",str(paced)],check=True)
        samples,rate=sf.read(paced); sec=len(samples)/rate
        need(sec>0,"Empty audio")
        enc=subprocess.Popen(["ffmpeg","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s","720x1280","-r",str(fps),"-i","-","-i",str(paced),"-c:v","libx264","-preset","fast","-crf","18","-pix_fmt","yuv420p","-c:a","aac","-b:a","160k","-shortest",str(segment)],stdin=subprocess.PIPE)
        try:
            for frame in range(math.ceil(sec*fps)):
                im=make_frame(m,s,frame/fps,sec,base,dust,fonts)
                if frame==int(sec*fps/2): im.save(out/f"preview-{i}.jpg",quality=93)
                enc.stdin.write(im.tobytes())
            enc.stdin.close()
            need(enc.wait()==0,"Encoding failed")
        except BaseException:
            enc.kill();enc.wait();raise
    concat=out/"concat.txt"
    concat.write_text("".join(f"file '{i}.mp4'\n" for i in range(3)))
    media=out/meta["filename"]
    subprocess.run(["ffmpeg","-loglevel","error","-y","-f","concat","-safe","0","-i",str(concat),"-c","copy","-movflags","+faststart",str(media)],check=True)
    info=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(media)],text=True))
    duration=float(info["format"]["duration"])
    need(30<=duration<=45,"Duration gate failed")
    streams=info["streams"]
    need(any(s.get("codec_name")=="h264" and s.get("width")==720 and s.get("height")==1280 for s in streams) and any(s.get("codec_name")=="aac" for s in streams),"Encoding gate failed")
    subprocess.run(["ffmpeg","-v","error","-i",str(media),"-f","null","-"],check=True)
    vol=subprocess.run(["ffmpeg","-hide_banner","-i",str(media),"-af","volumedetect","-vn","-f","null","-"],capture_output=True,text=True,check=True).stderr
    mean=float(re.search(r"mean_volume: (-?[0-9.]+) dB",vol).group(1));peak=float(re.search(r"max_volume: (-?[0-9.]+) dB",vol).group(1))
    need(mean>-45 and peak<=0,"Audio level gate failed")
    link=canonical(m["resource_link"])
    with urlopen(Request(link,headers={"User-Agent":"VOCE-education-link-check/1.0"}),timeout=30) as response:
        need(response.status==200 and urlsplit(response.geturl()).hostname in {"voce.life","www.voce.life"},"VOCE resource link gate failed")
    evidence={"engine":"CPU Python/Pillow/NumPy / Kokoro af_heart 0.85 / FFmpeg","manifest_sha256":sha(path),"asset_sha256":sha(media),"release_tag":meta["tag"],"filename":meta["filename"],"series":meta["series"],"qa":{"duration_sec":duration,"resolution":"720x1280","codecs":"H.264/AAC","mean_audio_db":mean,"peak_audio_db":peak,"resource_link_http":200,"decode":"PASS","audio_listening":"Not established by signal check; assess audio when available"}}
    (out/"validation.json").write_text(json.dumps(info,indent=2)+"\n")
    (out/"audio-check.txt").write_text(vol)
    (out/"render-evidence.json").write_text(json.dumps(evidence,indent=2)+"\n")
    (out/"sha256.txt").write_text(evidence["asset_sha256"]+"  "+meta["filename"]+"\n")
    print(json.dumps(evidence))
    for i in range(3):
        for suffix in (".wav","-paced.wav",".mp4"): (out/f"{i}{suffix}").unlink()
    concat.unlink()

if __name__=="__main__":
    import argparse,os
    parser=argparse.ArgumentParser()
    parser.add_argument("--request");parser.add_argument("--out",default="rendered")
    parser.add_argument("--resolve",action="store_true");parser.add_argument("--validate",action="store_true")
    args=parser.parse_args()
    try:
        if args.resolve:
            before,after=os.environ["BEFORE"],os.environ["AFTER"]
            need(all(re.fullmatch(r"[0-9a-f]{40}",x) for x in (before,after)),"Bad commit SHAs")
            raw=subprocess.check_output(["git","diff","--name-status","--no-renames",before,after],text=True)
            rows=batch([tuple(line.split("\t",1)) for line in raw.splitlines() if "\t" in line])
            with open(os.environ["GITHUB_OUTPUT"],"a") as f:
                f.write("has_requests="+("true" if rows else "false")+"\n")
                f.write("matrix="+json.dumps({"include":rows},separators=(",",":"))+"\n")
        elif args.validate:
            m,meta=read_manifest(args.request);print(json.dumps(meta))
        else: render(args.request,args.out)
    except (RenderError,ValueError,KeyError,TypeError,OSError,subprocess.CalledProcessError) as exc:
        print("HOLD:",str(exc) if isinstance(exc,RenderError) else type(exc).__name__)
        raise SystemExit(1)
