import os,socket,time,struct,subprocess as sp,json,re,sys
from pathlib import Path
base=Path('/etc/matead')
tmp=Path('/tmp/matead')
ip='192.168.1.204'
mac=Path('/etc/ocguard/phone.mac').read_text().strip().upper()
assert re.fullmatch('([0-9A-F]{2}:){5}[0-9A-F]{2}',mac)
def run(*a):
 return sp.run(a,stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=3)
def dns(host,tcp=False):
 tag=os.urandom(2)
 req=tag+struct.pack('!5H',256,1,0,0,0)+b''.join(bytes([len(w)])+w.encode() for w in host.split('.'))+b'\x00\x00\x01\x00\x01'
 with socket.socket(socket.AF_INET,socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM) as s:
  s.settimeout(1.5);s.connect(('192.168.1.1',5307))
  if tcp:
   s.sendall(struct.pack('!H',len(req))+req)
   n=struct.unpack('!H',s.recv(2,socket.MSG_WAITALL))[0];r=s.recv(n,socket.MSG_WAITALL)
  else:s.send(req);r=s.recv(4096)
  if r[:2]!=tag:raise ValueError()
  return r[3]&15,int.from_bytes(r[6:8],'big')
def rule(proto):
 return ['-i','br-lan','-s',ip,'-p',proto,'--dport','53','-m','mac','--mac-source',mac,'-m','set','--match-set','matead_ok','src','-m','set','--match-set','oc_healthy','src','-m','set','--match-set','lan_ac_white_macs','src','-j','REDIRECT','--to-ports','5307']
def fw(*a):return run('iptables','-w','2','-t','nat',*a)
def clear():
 run('ipset','flush','matead_ok')
def watch():
 if run('ipset','create','matead_ok','hash:ip','timeout','12','-exist').returncode:raise ValueError()
 while True:
  status='旁路 · 过滤服务不可用'
  try:
   if (base/'off').exists():status='已关闭'
   elif (tmp/'pause').exists() and time.time()-(tmp/'pause').stat().st_mtime<300:status='暂停中'
   elif run('ipset','test','oc_healthy',ip).returncode or run('ipset','test','lan_ac_white_macs',mac).returncode:status='旁路 · 设备未启用智能分流'
   elif dns('mobads.baidu.com')[0]==3 and dns('www.baidu.com',True)[1]>0:
    rules=fw('-S','PREROUTING').stdout.decode().splitlines()[1:3]
    if len(rules)!=2 or not all('matead_ok' in x for x in rules):
     for proto in ['udp','tcp']:
      args=rule(proto)
      if not fw('-C','PREROUTING',*args).returncode:fw('-D','PREROUTING',*args)
      if fw('-I','PREROUTING','1',*args).returncode:raise ValueError()
    if not run('ipset','add','matead_ok',ip,'timeout','12','-exist').returncode:status='过滤中'
  except Exception:pass
  if status!='过滤中':clear()
  (tmp/'state').write_text(status)
  time.sleep(4)
if __name__=='__main__':watch()
