import os,time,subprocess as sp,json,socket,struct,urllib.request as U,urllib.parse as P,concurrent.futures as cf,threading
os.umask(0o077)
base='/etc/ocguard/'
tmp='/tmp/ocguard/'
os.makedirs(tmp,mode=0o700,exist_ok=True)
def run(*args,timeout=4):
 return sp.run(args,stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=timeout)
def atomic(p,s):
 with open(p+'.new','w') as f:f.write(s)
 os.replace(p+'.new',p)
def get(k):return run('uci','-q','get','openclash.config.'+k).stdout.decode().strip()
host='192.168.1.1'
raw='/etc/openclash/config/MateNAS.yaml'
live='/etc/openclash/MateNAS.yaml'
def api(path,body=None):
 req=U.Request('http://'+host+':9090/'+path,headers={'Authorization':'Bearer '+get('dashboard_password'),'Content-Type':'application/json'})
 if body is not None:req.method='PUT';req.data=json.dumps(body).encode()
 with U.urlopen(req,timeout=2) as r:return json.loads(r.read() or b'{}')
def dns():
 for domain in (b'\x03www\x05baidu\x03com',b'\x03www\x02qq\x03com'):
  try:
   if dns_query(domain):return True
  except OSError:pass
 return False
def dns_query(domain):
 with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
  s.settimeout(1.6);s.connect((host,7874))
  tag=os.urandom(2)
  s.send(tag+struct.pack('!5H',256,1,0,0,0)+domain+b'\0\0\1\0\1')
  b=s.recv(4096)
  return b[:2]==tag and b[3]&15==0 and int.from_bytes(b[6:8],'big')>0
_auth_cache={'mtime':0,'val':''}
def get_auth():
 try:
  mt=os.stat(live).st_mtime
  if _auth_cache['val'] and _auth_cache['mtime']==mt:return _auth_cache['val']
  val=run('ruby','-ryaml','-e','puts YAML.load_file(ARGV[0],aliases:true)["authentication"].first',live).stdout.decode().strip()
  if val:_auth_cache['mtime']=mt;_auth_cache['val']=val
  return val
 except Exception:return _auth_cache['val']

AI_PROBES=[
 ('codex','https://chatgpt.com/backend-api/codex/responses',{b'405',b'401',b'403',b'200'},6),
 ('antigravity','https://generativelanguage.googleapis.com/',{b'404',b'400',b'401',b'403',b'200'},6),
 ('claude','https://api.anthropic.com/v1/messages',{b'405',b'401',b'403',b'400',b'200'},6),
 ('muse','https://api.muse.ai/',{b'404',b'200',b'301',b'302',b'401',b'403',b'405'},6),
]

def probe():
 try:
  auth=get_auth()
  if not auth:return 0,0,{}
  def req(url,seconds,codes):
   try:
    r=sp.run(
     ['curl','-K','-','-s','--max-time',str(seconds),'-x','http://'+host+':7893','-o','/dev/null',
      '-w','%{http_code} %{time_appconnect} %{time_starttransfer}',url],
     input=('proxy-user = '+json.dumps(auth)+'\n').encode(),stdout=sp.PIPE,timeout=seconds+1
    )
    if r.returncode==0:
     parts=r.stdout.strip().split()
     if len(parts)>=3 and parts[0] in codes:
      tls=float(parts[1]);ttfb=float(parts[2])
      rtt=(ttfb-tls) if (ttfb>tls and tls>0) else ttfb
      return max(1,int(round(rtt*1000)))
     code=parts[0].decode() if parts else ''
     run('logger','-t','ocguard',url.split('/')[2]+' curl='+str(r.returncode)+' HTTP='+code)
   except Exception:pass
   return 0
  with cf.ThreadPoolExecutor(6) as t:
   af={k:t.submit(req,u,sec,codes) for k,u,codes,sec in AI_PROBES}
   g=t.submit(req,'https://www.gstatic.com/generate_204',5,{b'204'})
   cf.wait([g],timeout=1.5)
   b=None if g.done() and g.result() else t.submit(req,'https://www.google.com/generate_204',3.5,{b'204'})
   g_ms=g.result() or (b.result() if b else 0)
   ai_res={k:af[k].result() for k,_,_,_ in AI_PROBES}
   ok_vals=[v for v in ai_res.values() if v>0]
   ai_ms=int(round(sum(ok_vals)/len(ok_vals))) if ok_vals else 0
   return g_ms,ai_ms,ai_res
 except Exception:return 0,0,{}

def recheck(group,url):
 try:
  path='group/'+P.quote(group,safe='')+'/delay?'+P.urlencode(dict(url=url,timeout=3500))
  req=U.Request('http://'+host+':9090/'+path,headers={'Authorization':'Bearer '+get('dashboard_password')})
  with U.urlopen(req,timeout=5) as r:result=json.load(r)
  run('logger','-t','ocguard',group+' recheck ok='+str(sum(isinstance(x,int) and x>0 for x in result.values())))
 except Exception:run('logger','-t','ocguard',group+' recheck failed')

def transition(healthy,last_bad,fail,good,ms,aims):
 passed=bool(ms or aims)
 fail=0 if passed else fail+1
 good=good+1 if passed else 0
 if fail>=2:healthy=False
 if good>=(2 if not healthy and last_bad else 1):healthy=True
 delay=2 if not healthy or fail==1 else (30 if ms and aims else 8)
 if fail>=5:delay=10
 return healthy,fail,good,delay
def ip(*args):return run('ipset',*args).returncode==0
def gate(allow):
 if not ip('create','oc_healthy','hash:net','timeout','45','-exist'):return False
 if not allow:ip('flush','oc_healthy')
 ok=True
 present=set()
 for table,chain in [('nat','openclash_dns_redirect'),('nat','openclash'),('mangle','openclash')]:
  def fw(*a):return run('iptables','-w','2','-t',table,*a)
  rules=fw('-S',chain).stdout.decode().splitlines()
  if len(rules)<2:continue
  present.add((table,chain))
  if 'oc_healthy' not in rules[1]:
   if fw('-I',chain,'1','-m','set','!','--match-set','oc_healthy','src','-j','RETURN').returncode:ok=False
 ok=ok and ('nat','openclash_dns_redirect') in present and (('mangle' if tun_live else 'nat'),'openclash') in present
 if ok and allow:return ip('add','oc_healthy','192.168.1.0/24','timeout','45','-exist')
 ip('flush','oc_healthy')
 return ok
def mode():return 'direct' if os.path.exists(base+'direct') else 'smart'
tun_live=False
from resilience import Recovery
def main():
 global tun_live
 auto=Recovery(api,get,atomic)
 pool=cf.ThreadPoolExecutor(3);checks={};p={}
 ai_misses=0;aims=None;ai_probes={};retry=False; task=None; nexttest=0; fail=0;good=0;ms=None;last=0;healthy=False;msg='';groups=[];dnsok=False;last_bad=False
 try:
  prev=json.load(open(tmp+'state'))
  if prev['active'] and 0<=time.time()-prev['time']<20 and prev['fail']<2:
   healthy=True;fail=prev['fail'];ms=prev['ms'];aims=prev['aims'];ai_probes=prev.get('ai_probes',{});last=prev['last']
 except Exception:pass
 while True:
  try:
   now=time.time()
   cmd=''
   if os.path.exists(tmp+'action'):
    os.replace(tmp+'action',tmp+'working')
    cmd=open(tmp+'working').read().strip()
    if cmd in ('autoon','autooff'):
     if cmd=='autooff':atomic(base+'no-autofix','1')
     elif os.path.exists(base+'no-autofix'):os.unlink(base+'no-autofix')
     auto.log('已开启自动自愈' if cmd=='autoon' else '已关闭自动自愈')
     cmd=''
    if cmd:retry=cmd=='recover'
    if cmd=='direct':atomic(base+'direct','1');gate(False)
    if cmd=='smart' and mode()=='direct':os.unlink(base+'direct')
    if cmd in ['smart','test','recover']:nexttest=0
   engine='等待内核';core=False;dnsok=False;count=0;ready=0;total=0
   try:
    cfg=api('configs')
    tun=cfg.get('tun') or {}
    name=tun.get('device') or 'utun'
    tun_live=bool(tun.get('enable'))
    up=os.path.exists('/sys/class/net/'+name+'/tun_flags')
    fake=get('en_mode').startswith('fake-ip')
    with open(live) as f:
     for line in f:
      if line.strip().startswith('enhanced-mode:'):
       fake='fake-ip' in line;break
    engine=('Fake-IP' if fake else 'Redir-Host')+(' · TUN '+str(tun.get('stack',''))+('' if up else '（接口未就绪）') if tun_live else ' · TUN 关闭')
    p=api('proxies')['proxies'];core=not tun_live or up
    count=sum(1 for v in p.values() if 'all' not in v and v.get('type') not in ('Direct','Reject','Pass','RejectDrop','Compatible','Dns'))
    groups=[dict(name=n,now=v['now'],items=v['all']) for n,v in p.items() if v['type']=='Selector' and n!='GLOBAL']
    groups.sort(key=lambda g:(-len(g['items']),g['name']))
    if cmd.startswith('pick:'):
     _,i,j=cmd.split(':');g=groups[int(i)];choice=g['items'][int(j)]
     api('proxies/'+P.quote(g['name'],safe=''),{'name':choice})
     g['now']=choice;nexttest=0;msg='已切换线路'
    dnsok=dns()
    providers=api('providers/rules')['providers']
    total=len(providers);ready=sum(bool(x['ruleCount']) for x in providers.values())
   except Exception:
    if cmd.startswith('pick:'):msg='切换失败，请重试'
   sample=bool(task and task.done())
   if sample:
    ms,aims,ai_probes=task.result();ai_misses=0 if aims else ai_misses+1;task=None;last=int(now)
    ai_ok=sum(1 for v in ai_probes.values() if v>0)
    passed=bool(ms or aims)
    try:
     path=tmp+'probe-history'
     rows=open(path).readlines()[-1999:] if os.path.exists(path) else []
     atomic(path,''.join(rows)+time.strftime('%F %T')+' Google=%d AI=%d(%d/%d) DNS=%s\n'%(ms,aims,ai_ok,len(AI_PROBES),dnsok))
    except OSError:pass
    if retry:
     if aims and core and dnsok:
      if mode()=='direct':os.unlink(base+'direct')
      healthy=True;msg='AI 服务可达，已恢复智能分流'
     else:msg='恢复未通过，保留当前模式'
     retry=False
    run('logger','-t','ocguard','Google=%dms AI=%dms(%d/%d) DNS=%s mode=%s'%(ms,aims,ai_ok,len(AI_PROBES),dnsok,mode()))
    was=healthy
    healthy,fail,good,delay=transition(healthy,last_bad,fail,good,ms,aims)
    if was!=healthy:run('logger','-t','ocguard','health transition '+str(healthy))
    if core and dnsok and mode()=='smart':
     for key,ok,url in [('AI服务',aims,'https://chatgpt.com/cdn-cgi/trace'),('谷歌服务',ms,'https://www.gstatic.com/generate_204')]:
      if ok:continue
      name=next((n for n in p if key in n and p[n]['type']=='Selector'),'')
      for _ in range(4):
       v=p.get(name,{})
       if v.get('type')!='Selector':break
       name=v.get('now','')
      if v.get('type') in ('Fallback','URLTest') and 0<len(v.get('all',[]))<=60 and now-checks.get(name,0)>30:
       checks[name]=now;pool.submit(recheck,name,url)
    if mode()=='smart' and not os.path.exists(base+'no-autofix'):
     delay=min(delay,15 if ms and ai_probes.get('codex') else (3 if fail<5 else 10))
    nexttest=now+delay
   if not core or not dnsok:
    if retry:retry=False;msg="内核或 DNS 异常，请稍后重试"
    healthy=False;good=0;nexttest=0
   if not healthy and last: last_bad=True
   if not last:last_bad=False
   if core and not task and now>=nexttest and not auto.busy:task=pool.submit(probe)
   try:
    if auto.tick(p,core,dnsok,sample,ms,ai_probes,mode()=='smart',pool):
     nexttest=0
   except Exception as exc:print("autofix",type(exc).__name__,flush=True)
   on=healthy and core and dnsok and mode()=='smart'
   installed=gate(on)
   if on and installed and ready==total and total and ms and os.path.isfile(raw) and get("config_path")==raw:
    if not os.path.exists(base+'good.yaml') or os.stat(raw).st_mtime>os.stat(base+'good.yaml').st_mtime:
     atomic(base+'good.yaml',open(raw).read())
   status=dict(autofix=auto.status(),engine=engine,ai_misses=ai_misses,aims=aims,ai_probes=ai_probes,ai_ok=sum(1 for v in ai_probes.values() if v>0),ai_total=len(AI_PROBES),retry=retry,time=int(now),core=core,dns=dnsok,mode=mode(),active=on and installed,guard=installed,ms=ms,last=last,testing=bool(task),fail=fail,groups=groups,count=count,total=total,ready=ready,notice=msg,scope=get('lan_ac_white_ips'),updated=int(os.stat(raw).st_mtime) if os.path.exists(raw) else 0)
   atomic(tmp+'state',json.dumps(status,ensure_ascii=False))
  except Exception as e:print(type(e).__name__,flush=True)
  for _ in range(20):
   if (auto.busy and auto.busy[0].done()) or os.path.exists(tmp+'action') or (task and task.done()) or (not task and not auto.busy and core and time.time()>=nexttest):break
   time.sleep(.25)
main()
