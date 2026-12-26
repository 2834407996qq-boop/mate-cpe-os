import devices,os,json,subprocess as sp,time,re,threading,urllib.request as u
os.umask(0o077)
def save(path,d):
 with open(path+'.new','w') as f:json.dump(d,f)
 os.replace(path+'.new',path)
def read(path):
 try:return json.load(open(path))
 except:return {}
tmp='/tmp/oc-meter'
file='/etc/ocguard/daily.json'
quota=read(tmp).get('quota',{})
def poll():
 global quota
 while True:
  try:
   url=devices.run('uci','get','openclash.matenas.address')
   if not url.startswith('https://'):raise ValueError()
   with u.urlopen(u.Request(url,headers={'User-Agent':'clash.meta'}),timeout=9) as r:
    a={k:int(v) for k,v in re.findall(r'(upload|download|total|expire)\s*=\s*(\d+)',r.headers['subscription-userinfo'])}
    quota=dict(total=a['total'],used=a['upload']+a['download'],ts=int(time.time()))
   time.sleep(900)
  except Exception:time.sleep(300)
threading.Thread(target=poll,daemon=True).start()
def tc(s):return devices.run('tc',*s.split())
day=read(file)
if read(tmp).get('time',0)>day.get('time',0):day=read(tmp)
rows=day.get('rows',{})
ids=read('/tmp/meter-ids');prev={};tick=0;last=time.monotonic();saved=0
while True:
 try:
  now=time.time();dt=time.monotonic()-last;last=time.monotonic()
  if time.strftime('%F')!=day.get('date'):
   rows={};day=dict(date=time.strftime('%F'),start=int(now));tick=0
  if tick%5==0:
   if 'clsact' not in tc('qdisc show dev br-lan'):
    tc('qdisc add dev br-lan clsact')
    ids.clear();prev.clear()
    for d,x in [('ingress','dst'),('egress','src')]:
     tc(f'filter add dev br-lan {d} pref 50 protocol ip u32 match ip {x} 192.168.1.0/24 action pass')
   for mac,r in devices.devices().items():
    rows.setdefault(mac,dict(up=0,down=0)).update(name=r['name'],ip=r['ip'])
    if mac not in ids:
     idx=len(ids)*2+1000
     for i,(d,x) in enumerate([('ingress','src'),('egress','dst')]):
      tc(f'filter add dev br-lan {d} pref {idx+i} protocol all u32 match ether {x} {mac} action continue')
     ids[mac]=idx;save('/tmp/meter-ids',ids)
  stats=tc('-s filter show dev br-lan ingress')+'\n'+tc('-s filter show dev br-lan egress')
  counts={};idx=0
  for line in stats.splitlines():
   if ' pref ' in line:idx=int(line.split(' pref ')[1].split()[0])
   if 'Sent ' in line:counts[idx]=int(line.split('Sent ')[1].split()[0])
  for m,r in rows.items():
   for i,k in enumerate(['up','down']):
    j=ids.get(m,-3)+i
    val=counts.get(j,0);delta=max(0,val-prev.get(j,val))
    r[k]+=delta;r[k+'s']=round(delta/max(dt,0.1))
  prev=counts
  day.update(rows=rows,time=int(now),quota=quota)
  save(tmp,day)
  if now-saved>900:save(file,day);saved=now
  tick+=1
 except Exception as e:print(type(e).__name__,flush=True)
 time.sleep(2)
