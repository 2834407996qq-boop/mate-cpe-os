import subprocess as sp,sys,os,json,time,fcntl,re
def run(*args):
 return sp.check_output(args,stderr=sp.DEVNULL,timeout=3).decode().strip()
key='openclash.config.lan_ac_white_macs'
dummy='00:00:00:00:00:01'
def devices():
 rows={}
 for line in open('/tmp/dhcp.leases'):
  a=line.split()
  if len(a)<4 or not a[2].startswith('192.168.1.') or (int(a[0]) and int(a[0])<time.time()):continue
  mac=a[1].lower()
  if re.fullmatch('([0-9a-f]{2}:){5}[0-9a-f]{2}',mac):
   rows[mac]=dict(mac=mac,ip=a[2],name=a[3] if a[3]!='*' else '未命名设备')
 return rows
def selected():
 return set(run('uci','get',key).lower().split())-{dummy}
def ips():
 chosen=selected()
 return [v['ip'] for k,v in devices().items() if k in chosen]
def main():
 lock=open('/tmp/ocguard/devlock','w')
 fcntl.flock(lock,fcntl.LOCK_EX)
 rows=devices();chosen=selected()
 if len(sys.argv)>1:
  cmd,mac=sys.argv[1].split(',')
  assert cmd in ('on','off') and mac in (set(rows)|chosen) and mac!=dummy
  assert not run('uci','changes','openclash') and run('uci','get','openclash.config.lan_ac_mode')=='1'
  new=chosen|{mac} if cmd=='on' else chosen-{mac}
  if new!=chosen:
   try:
    run('uci','delete',key)
    for m in sorted(new or {dummy}):run('uci','add_list',key+'='+m)
    run('ipset','add' if cmd=='on' else 'del','lan_ac_white_macs',mac,'-exist')
    run('uci','commit','openclash')
   except Exception:
    run('uci','revert',key)
    run('ipset','del' if cmd=='on' else 'add','lan_ac_white_macs',mac,'-exist')
    raise
   chosen=new
 for m in chosen-set(rows):rows[m]=dict(mac=m,name='离线设备 · '+m[-5:],ip='无租约')
 active=set(run('ipset','list','lan_ac_white_macs').lower().split())
 for m,v in rows.items():v.update(on=m in chosen,applied=m in active)
 a=list(map(int,open('/proc/stat').readline().split()[1:9]))
 cpu=[sum(a),a[3]+a[4]]
 path='/tmp/ocguard/cpu'
 try:old=json.load(open(path))
 except:old=[0,0]
 delta=cpu[0]-old[0]
 pct=round(100*(1-(cpu[1]-old[1])/delta),1) if delta>0 else 0
 json.dump(cpu,open(path,'w'))
 mem={l.split(':')[0]:int(l.split()[1]) for l in open('/proc/meminfo')}
 total=mem['MemTotal'];used=total-mem['MemAvailable']
 print(json.dumps(dict(ok=True,cpu=max(0,min(100,pct)),mem=round(100*used/total,1),used=round(used/1024),total=round(total/1024),rows=sorted(rows.values(),key=lambda v:v['ip']))))
if __name__=='__main__':
 try:main()
 except Exception:print('{"ok":false}')
