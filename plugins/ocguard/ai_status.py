import json,subprocess as sp,urllib.request as u,time,devices
def api(path):
 req=u.Request('http://192.168.1.1:9090/'+path,headers={'Authorization':'Bearer '+pwd})
 with u.urlopen(req,timeout=3) as r:return json.load(r)
try:
 pwd=devices.run('uci','get','openclash.config.dashboard_password')
 p=api('proxies')['proxies']
 g=next(n for n in p if 'AI服务' in n and p[n]['type']=='Selector')
 selected=p[g]['now']
 fixed='all' not in p[selected] and selected not in ('DIRECT','REJECT','PASS')
 leaf=selected
 for _ in range(8):
  if not p.get(leaf,{}).get('now'):break
  leaf=p[leaf]['now']
 def clock(t):
  import calendar
  try:
   ts=calendar.timegm(time.strptime(t[:19],'%Y-%m-%dT%H:%M:%S'))
   if t[-6:-5] in ('+','-'):
    ts-=(1 if t[-6]=='+' else -1)*(int(t[-5:-3])*3600+int(t[-2:])*60)
   return time.strftime('%H:%M',time.localtime(ts))
  except Exception:return '—'
 def note(n,ai=True):
  v=p.get(n,{})
  if n in ('DIRECT','REJECT','PASS'):return n
  if ai:
   a=((v.get('extra') or {}).get('https://chatgpt.com/cdn-cgi/trace') or {}).get('history') or []
   label='ChatGPT'
  else:
   a=v.get('history') or []
   label='通用'
  if not a:return n+' · 暂无'+label+'探测'
  h=a[-1];ms=h.get('delay')
  return n+' · '+label+(' '+str(ms)+' ms' if ms else ' 探测失败')+' ('+clock(h['time'])+')'
 recent={}
 live={k:[] for k in devices.ips()};others={k:[] for k in live}
 rows=[]
 for x in api('connections').get('connections') or []:
  m=x['metadata'];ip=m['sourceIP']
  if ip not in live:continue
  h=m.get('host','').lower();c=x['chains'] or ['未知'];node=c[0]
  ai=g in c or any(h==d or h.endswith('.'+d) for d in ['chatgpt.com','openai.com','oaistatic.com','oaiusercontent.com','claude.ai','anthropic.com','gemini.google.com','chatgpt.livekit.cloud'])
  if ai:
   if node not in live[ip]:live[ip].append(node)
   recent.setdefault((ip,node),[]).append(x.get('start',''))
   rows.append((h,c,x['download'],x['upload']))
  elif node not in ('DIRECT','REJECT','PASS','未知') and node not in others[ip]:others[ip].append(node)
 detail={}
 for k,v in live.items():
  desc=['AI 新连接 · '+note(leaf)]
  for n in sorted(v,key=lambda x:max(recent[k,x]),reverse=True):
   ts=recent[k,n]
   desc.append('已建 '+str(len(ts))+' 条 · '+('同上' if n==leaf else n)+' · 最近建立 '+clock(max(ts)))
  if fixed and any(n!=leaf for n in v):desc.insert(0,'⚠ 有连接未走固定节点')
  if others[k]:desc.append('其他 · '+note(others[k][0],False)+(' 等 '+str(len(others[k]))+' 条线路' if len(others[k])>1 else ''))
  detail[k]=desc
 print(json.dumps(dict(ok=True,detail=detail,lines=[('AI 固定节点 · ' if fixed else ('AI 故障转移 · ' if selected=='🤖 AI优选' else 'AI 动态选路 · '))+note(leaf)],total=len(rows),websocket=sum(h=='ws.chatgpt.com' for h,*_ in rows),ai=sum(g in c for h,c,d,b in rows),both=sum(d>0 and b>0 for h,c,d,b in rows))))
except Exception:print('{"ok":false}')
