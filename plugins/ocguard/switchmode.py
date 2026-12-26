import sys,fcntl,json,subprocess as sp
def u(*args):
 return sp.check_output(['uci',*args],text=True).strip()
def change(cmd):
 if cmd not in ('tun','redir'):return False
 with open('/tmp/ocguard-trial.lock','w') as f:
  fcntl.flock(f,fcntl.LOCK_EX)
  if u('changes','openclash'):return False
  vals={'en_mode':'fake-ip-tun','operation_mode':'fake-ip','stack_type':'system'} if cmd=='tun' else {'en_mode':'redir-host','operation_mode':'redir-host'}
  if u('get','openclash.config.en_mode')==vals['en_mode']:return True
  try:
   for k,v in vals.items():u('set','openclash.config.'+k+'='+v)
   u('commit','openclash')
  except sp.CalledProcessError:
   for k in vals:sp.call(['uci','-q','revert','openclash.config.'+k])
   raise
  sp.Popen(['/etc/init.d/openclash','restart'],stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,start_new_session=True,umask=0o022)
  return True
if __name__=='__main__':
 try:ok=change(sys.argv[1])
 except Exception:ok=False
 print(json.dumps({'ok':ok}))
