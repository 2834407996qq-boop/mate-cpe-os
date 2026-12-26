import os,sys,time,json,fcntl,subprocess as sp,re
from pathlib import Path
os.umask(0o077)
root=Path('/etc/matemode')
prev=root/'original.json'
notice=Path('/tmp/mate-mode-note')
lock=open('/tmp/mate-mode-lock','a')
def cmd(*args,strict=False):
 r=sp.run(args,timeout=30,stdout=sp.PIPE,stderr=sp.DEVNULL,text=True)
 if strict:r.check_returncode()
 return r.stdout.strip()
def get(k):return cmd('uci','-q','get',k)
def router():return get('network.wan.ifname')=='matewan'
def cable():
 out=cmd('ip','netns','exec','mateup','ip','-o','link','show','eth0') if Path('/var/run/netns/mateup').exists() else ''
 out=out or cmd('ip','-o','link','show','eth0')
 if 'LOWER_UP' in out:return True
 if re.search(r'[<,]UP[,>]',out):return False
 return None
def status():
 r=router()
 try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);busy=False
 except BlockingIOError:busy=True
 wan=''
 if r:
  s=cmd('ip','netns','exec','mateup','ip','-4','-o','addr','show','eth0')
  m=re.search(r'inet ([0-9.]+)',s)
  if m:wan=m[1]
 route=cmd('ip','-4','route','show','default')
 link=cable()
 return dict(router=r,busy=busy,cable=link,ip=wan,online=bool(('dev matewan' in route and wan and link) if r else 'dev eth1' in route),note=notice.read_text() if notice.exists() else '')
keys=['network.lan.ifname','network.lan.bridge_empty','network.lan.macaddr','network.4_1_2.auto','network.4_1_2v6.auto','qmodem.4_1_2.enable_dial']
def change(r):
 if r:
  backup={k:get(k) for k in keys}
  if backup[keys[0]]!='eth0' or get('network.wan') or get('network.lan.type')!='bridge' or not get('network.4_1_2') or not get('network.4_1_2v6') or not get('qmodem.4_1_2'):raise ValueError('网络配置与预期不符，未切换')
  tmp=prev.with_suffix('.tmp');tmp.write_text(json.dumps(backup));tmp.replace(prev)
  mac=Path('/sys/class/net/br-lan/address').read_text().strip()
  edits=dict(zip(keys,['','1',mac,'0','0','0']))
  edits.update({'network.wan':'interface','network.wan.proto':'static','network.wan.ifname':'matewan','network.wan.ipaddr':'172.31.254.2','network.wan.netmask':'255.255.255.252','network.wan.gateway':'172.31.254.1','network.wan.metric':'5','network.wan.peerdns':'0'})
 else:
  edits=json.loads(prev.read_text())
  if set(edits)!=set(keys):raise ValueError('无法读取原始配置')
  edits['network.wan']=''
 for k,v in edits.items():
  if v:cmd('uci','set',k+'='+v,strict=True)
  elif get(k):cmd('uci','delete',k,strict=True)
 for cfg in ['network','qmodem']:cmd('uci','commit',cfg,strict=True)
def work(r):
 time.sleep(1)
 try:
  if not r:
   if cable() is True:raise ValueError('请先拔下上级网线')
   cmd('/etc/init.d/matewire','stop')
   cmd('/etc/matemode/wire','clean',strict=True)
  change(r)
  if r:
   cmd('/etc/init.d/qmodem_network','reload')
   for name in ['4_1_2v6','4_1_2']:cmd('ifdown',name)
  cmd('ubus','call','network','reload',strict=True)
  if r:
   for _ in range(20):
    if not Path('/sys/class/net/eth0/master').exists():break
    time.sleep(.5)
   if Path('/sys/class/net/eth0/master').exists():raise ValueError('网口未脱离 LAN，请勿接上级网线')
   cmd('/etc/init.d/matewire','restart',strict=True)
   time.sleep(3)
   if not cmd('ip','netns','exec','mateup','ip','link','show','eth0'):raise ValueError('WAN 未就绪，请拔线后切回 5G')
   if 'dev eth1' in cmd('ip','route','show','default'):raise ValueError('蜂窝路由仍在，请检查拨号状态')
   notice.write_text('网口已隔离，可接入上级路由器的 LAN 口。')
  else:
   cmd('/etc/init.d/qmodem_network','reload')
   cmd('ifup','4_1_2')
   cmd('ifup','4_1_2v6')
   time.sleep(3)
   if not Path('/sys/class/net/br-lan/brif/eth0').exists():raise ValueError('网口尚未加入 LAN，请检查网络配置')
   notice.write_text('已恢复 5G 拨号，等待运营商分配地址。')
 except Exception as e:
  notice.write_text(str(e) if isinstance(e,ValueError) else '切换未完成，请拔掉网线并检查网络设置。')
  cmd('logger','-t','mate-mode',notice.read_text())
def request(r):
 try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 except BlockingIOError:return '正在切换，请稍候'
 if router()==r:return '当前已选择此模式'
 if any(cmd('uci','changes',k) for k in ['network','qmodem']):return '请先处理 LuCI 中未保存的网络设置'
 if not Path('/sys/class/net/br-lan/brif/wlan0').exists():return 'Wi-Fi 未就绪，已取消切换'
 if not r and cable() is True:return '切回前请拔掉上级网线，避免 DHCP 冲突'
 if r and not Path('/sys/class/net/br-lan/brif/eth0').exists():return '未找到 LAN 网口，请检查接线'
 if r and (get('network.wan') or get('network.lan.ifname')!='eth0'):return '网口配置发生变化，未切换'
 notice.write_text('正在切换，请保持 Wi-Fi 连接…')
 sp.Popen([sys.executable,__file__,'apply',str(int(r)),str(lock.fileno())],pass_fds=(lock.fileno(),),start_new_session=True,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
 return ''
if __name__=='__main__':
 op=sys.argv[1]
 if op=='apply':
  os.fstat(int(sys.argv[3]));work(sys.argv[2]=='1')
 elif op=='status':print(json.dumps(status()))
 elif op in ('router','cpe'):print(json.dumps(dict(error=request(op=='router'))))
