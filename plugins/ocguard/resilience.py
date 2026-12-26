"""Bounded, opt-out recovery for MateNAS. Called by ocguard's main loop."""
import fcntl,os,time,json,socket,subprocess as sp,urllib.parse as P,concurrent.futures as cf
from pathlib import Path

ROOT=Path('/etc/ocguard')
TMP=Path('/tmp/ocguard')
OFF=ROOT/'no-autofix'
PROFILE='/etc/openclash/config/MateNAS.yaml'
AI='🤖 AI服务'
GOOGLE='📢 谷歌服务'
MAIN='节点选择'
AG='🤖 AI优选'
FG='故障转移'
def wan():
    try:
        routes=sp.check_output(['ip','-4','route','show','default'],timeout=2).decode().splitlines()
        dev=next(x.split(' dev ')[1].split()[0] for x in routes if ' dev ' in x)
        if dev.startswith(('tun','utun','br-lan','lo')):return False
        for addr in [('223.5.5.5',443),('119.29.29.29',53)]:
            try:
                with socket.socket() as s:
                    s.settimeout(1.4)
                    s.setsockopt(socket.SOL_SOCKET,25,dev.encode())
                    s.connect(addr)
                    return True
            except OSError:pass
    except Exception:pass
    return False

def resolved(p,key):
    for _ in range(8):
        child=p.get(key,{}).get('now')
        if not child:return key
        key=child
    return None

def targets(p,lane):
    if lane=='AI':
        if p.get(AI,{}).get('now')!=AG:return
        names=['🧠 AI自动']+list(p.get('🧠 AI自动',{}).get('all',[]))
        names+=['🇯🇵 日本节点','🇺🇸 美国节点','🇹🇼 台湾节点','🇸🇬 新加坡节点']
        names=[k for k in names if p.get(k,{}).get('type')!='Selector' or
               p[k].get('now') in p.get(AG,{}).get('all',[])]
        return AI,AG,names
    if p.get(GOOGLE,{}).get('now')==MAIN and p.get(MAIN,{}).get('now')==FG:
        names=p.get(FG,{}).get('all',[])
        return MAIN,FG,sorted(names,key=lambda n:not p.get(n,{}).get('alive',False))

class Recovery:
    def __init__(self,api,get,atomic):
        self.api,self.get,self.atomic=api,get,atomic
        self.busy=None
        self.bad={}
        self.since={}
        self.timeout={}
        self.healthy_since=None
        self.ready_at=time.monotonic()+45
        try:self.db=json.loads((TMP/'autofix.json').read_text())
        except Exception:self.db={'events':[],'overrides':{},'restart':0,'locked':False}
    def log(self,msg):
        self.db['events']=([dict(at=int(time.time()),text=msg)]+self.db['events'])[:16]
        self.save()
    def save(self):
        self.atomic(str(TMP/'autofix.json'),json.dumps(self.db))
    def status(self):
        return dict(supported=self.get('config_path')==PROFILE,enabled=not OFF.exists(),busy=self.busy is not None,events=self.db['events'],temporary=list(self.db['overrides']))
    def allowed(self):
        return (not OFF.exists() and not (ROOT/'direct').exists() and
                not (TMP/'action').exists() and self.get('enable')=='1' and
                self.get('config_path')==PROFILE)
    def probe_node(self,name,lane):
        url,code=('https://chatgpt.com/cdn-cgi/trace',200) if lane=='AI' else ('https://www.gstatic.com/generate_204',204)
        try:
            q=P.urlencode(dict(url=url,expected=code,timeout=1700))
            return self.api('proxies/'+P.quote(name,safe='')+'/delay?'+q).get('delay') or 0
        except Exception:return 0
    def choose(self,lane,p,restore):
        if not self.allowed() or not wan():return 'blocked'
        if restore:
            group,old,new=restore
            return (group,new,old) if self.probe_node(old,lane) else None
        item=targets(p,lane)
        if not item:return 'manual'
        group,old,names=item
        current=resolved(p,group)
        eligible=[n for n in names if n in p[group]['all'] and n in p and
                  resolved(p,n) not in (current,None,'DIRECT','REJECT')]
        if not eligible:return None
        with cf.ThreadPoolExecutor(4) as pool:
            for i in (0,4,8):
                chunk=eligible[i:i+4]
                scores=[(ms,n) for ms,n in zip(pool.map(lambda n:self.probe_node(n,lane),chunk),chunk) if ms]
                if scores:return group,old,min(scores)[1]
    def finish(self,now,p,core,dns):
        with open('/tmp/ocguard-heal.lock','a') as manual, open('/tmp/ocguard-trial.lock','a') as mode:
            try:
                for lock in (manual,mode):fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                self.busy=None
                return
            return self.apply(now,p,core,dns)
    def apply(self,now,p,core,dns):
        job,lane,restore=self.busy
        self.busy=None
        try:
            result=job.result()
            if not self.allowed():return
            if result=='blocked':
                self.log('上游连通性未确认，暂停换线与重启')
                self.timeout[lane]=now+35
                return
            if lane in ('内核','DNS'):
                if (core if lane=='内核' else dns) or not result:return
                if self.db['locked'] or time.time()-self.db['restart']<1800:return
                if lane=='内核' and sp.run(['pidof','clash_meta'],stdout=sp.DEVNULL).returncode==0:
                    try:
                        self.api('configs')
                    except Exception as exc:
                        if getattr(exc,'code',0) in (401,403):
                            self.log('控制接口认证失败，请检查配置');return
                    else:
                        self.log('内核 API 可达，请检查 TUN 或配置');return
                if not Path('/etc/openclash/MateNAS.yaml').exists():
                    # API credentials or a transient TUN failure can look like a dead core.
                    self.log('运行配置缺失，暂不重启')
                    return
                if os.path.exists('/tmp/lock/openclash.lock') or not self.allowed():return
                self.db.update(locked=True,restart=time.time())
                self.log(lane+'持续无响应，上游可达，尝试重启分流内核')
                sp.Popen(['/etc/init.d/openclash','restart'],stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,start_new_session=True,umask=0o022)
                return
            if not core or not dns:return
            if result=='manual':
                self.log(lane+' 未使用默认自动组，保留手动线路')
                self.timeout[lane]=now+120
                return
            if not result:
                if not restore:self.log(lane+' 暂无通过检测的备用线路')
                return
            group,old,new=result
            if not restore and not self.bad.get(lane):return
            if not restore and self.since.get(lane,now)>now-1:return
            if restore and self.bad.get(lane) and self.bad[lane]<2:return
            path='proxies/'+P.quote(group,safe='')
            if self.api(path).get('now')!=old or not self.allowed():return
            if group==MAIN and self.api('proxies/'+P.quote(GOOGLE,safe='')).get('now')!=MAIN:return
            if not restore:
                live=self.api('proxies')['proxies']
                plan=targets(live,lane)
                if not plan or new not in plan[2] or resolved(live,group)==resolved(live,new):return
            if not self.allowed():return
            self.api(path,{'name':new})
            if self.api(path).get('now')!=new:
                self.log(lane+' 切换未确认');return
            if restore:self.db['overrides'].pop(lane,None)
            else:self.db['overrides'][lane]=[group,old,new]
            self.timeout[lane]=now+(45 if restore else 150)
            self.log(lane+(' 已切回自动组，等待复测' if restore else ' 临时切到已测通的备用线路，等待复测'))
            return True
        except Exception as e:self.log(lane+' 操作未确认 '+type(e).__name__)
    def tick(self,p,core,dns,sample,ms,ai,smart,pool):
        now=time.monotonic()
        enabled=not OFF.exists() and smart
        if self.busy and self.busy[0].done() and not sample:
            if enabled:
                if self.finish(now,p,core,dns):return True
            else:self.busy=None
        if not enabled:
            self.bad.clear();self.since.clear()
            return
        if core and dns and sample and ms and ai.get('codex'):
            if self.healthy_since is None:self.healthy_since=now
            if self.db['locked'] and now-self.healthy_since>=180:
                self.db['locked']=False;self.save()
        elif not core or not dns or (sample and not (ms and ai.get('codex'))):self.healthy_since=None
        for lane,ok in [('内核',core),('DNS',dns or not core),('常规',ms),('AI',ai.get('codex'))]:
            local=lane in ('内核','DNS')
            if not local and not (core and dns and sample):continue
            if ok:
                if self.bad.get(lane,0)>=2:self.log('%s 探测恢复 · %d 秒'%(lane,now-self.since[lane]))
                self.bad[lane]=0;self.since.pop(lane,None)
            else:
                self.since.setdefault(lane,now)
                self.bad[lane]=self.bad.get(lane,0)+1
                if self.bad[lane]==2:self.log(lane+' 连续探测异常')
        if self.busy:return
        if not core or not dns:
            lane='DNS' if core else '内核'
            if (now>=self.ready_at and now-self.since.get(lane,now)>=45 and now>=self.timeout.get(lane,0)
                    and not self.db['locked'] and time.time()-self.db['restart']>1800 and self.allowed()):
                self.timeout[lane]=now+90
                self.busy=(pool.submit(wan),lane,None)
            return
        for lane in ('常规','AI'):
            override=self.db['overrides'].get(lane)
            if override and p.get(override[0],{}).get('now')!=override[2]:
                self.db['overrides'].pop(lane);self.save();continue
            count=self.bad.get(lane,0)
            if not override and count<(3 if lane=='AI' and ms else 2):continue
            if now<self.timeout.get(lane,0) and not (override and count==2 and sample):continue
            if not self.allowed():continue
            self.timeout[lane]=now+40
            self.busy=(pool.submit(self.choose,lane,p,override),lane,override)
            break
