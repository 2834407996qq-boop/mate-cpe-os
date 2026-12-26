import os,json,sys,time,re,fcntl,subprocess
from pathlib import Path
os.umask(0o077)
base=Path(__file__).resolve().parent
state=base/'state.json'
def save():
 p=state.with_suffix('.tmp')
 p.write_text(json.dumps(db,ensure_ascii=False))
 p.replace(state)
def main(op='list',key='',at=''):
 global db
 lock=(base/'lock').open('a')
 fcntl.flock(lock,fcntl.LOCK_EX)
 db=json.loads(state.read_text()) if state.exists() else {}
 jobs={}
 for p in sorted((base/'jobs').glob('*.py')):
  k=p.stem
  if not re.fullmatch('[a-zA-Z0-9_-]{1,48}',k) or p.is_symlink():continue
  j=db.setdefault(k,dict(enabled=False,at='09:00',logs=[]))
  jobs[k]=j
  if j.get('start') and not Path('/proc/'+str(j['pid'])).exists():
   j.pop('start')
   j['logs']=([time.strftime('%F %T')+' 上次执行中断']+j['logs'])[:10]
   save()
 if op=='list':return dict(ok=True,jobs=[dict(id=k,**v) for k,v in jobs.items()])
 if op=='tick':
  due=[k for k,j in jobs.items() if j['enabled'] and j['at']<=time.strftime('%H:%M') and j.get('day')!=time.strftime('%F') and not j.get('start')]
  lock.close()
  for k in due:spawn(k,'scheduled')
  return dict(ok=True)
 j=jobs[key]
 if op=='time':
  if not re.fullmatch('(?:[01][0-9]|2[0-3]):[0-5][0-9]',at):raise ValueError
  j['at']=at
 elif op in ('on','off'):j['enabled']=op=='on'
 elif op=='run':
  if j.get('start'):return dict(ok=False)
  spawn(key,'manual')
  return dict(ok=True)
 elif op in ('scheduled','manual'):
  day=time.strftime('%F')
  if j.get('start'):return
  if op=='scheduled':
   if not j['enabled'] or j.get('day')==day or j['at']>time.strftime('%H:%M'):return
   j['day']=day
  j.update(start=time.time(),pid=os.getpid())
  save()
  fcntl.flock(lock,fcntl.LOCK_UN)
  try:
   r=subprocess.run([sys.executable,str(base/'jobs'/(key+'.py'))],cwd=base,timeout=120,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   result='成功' if not r.returncode else '失败，退出码 '+str(r.returncode)
  except subprocess.TimeoutExpired:result='超时'
  except Exception:result='启动失败'
  fcntl.flock(lock,fcntl.LOCK_EX)
  db=json.loads(state.read_text())
  j=db[key]
  j.pop('start',None)
  j['logs']=([time.strftime('%F %T')+(' 自动 ' if op=='scheduled' else ' 手动 ')+result]+j['logs'])[:10]
 else:raise ValueError
 save()
 return dict(ok=True)
def spawn(k,op):
 subprocess.Popen([sys.executable,__file__,op,k],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
if __name__=='__main__':
 try:print(json.dumps(main(*sys.argv[1:]),ensure_ascii=False))
 except Exception:print('{"ok":false}')

