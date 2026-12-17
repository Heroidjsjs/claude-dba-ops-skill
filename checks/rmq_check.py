"""Validate RabbitMQ plan: policy command parses, keys valid for quorum queues, sizing math present."""
import sys, re, json, shlex
VALID={"message-ttl","max-length","max-length-bytes","overflow","expires","dead-letter-exchange","dead-letter-routing-key","delivery-limit","dead-letter-strategy"}
def check(path):
    md=open(path).read(); r={"path":path}
    cmds=[c.replace("\\\n"," ") for c in re.findall(r"rabbitmqctl\s+set_(?:operator_)?policy(?:\\\n|[^\n])*", md)]
    if not cmds: r.update(correct=False,error="no set_policy"); return r
    a=shlex.split(cmds[0].split("#")[0])[2:]; opts={}; pos=[]; i=0
    while i<len(a):
        if a[i] in("-p","--vhost","--priority","--apply-to"): opts[a[i]]=a[i+1]; i+=2
        else: pos.append(a[i]); i+=1
    name,pat,defn=pos[:3]; d=json.loads(defn)
    r["keys"]=sorted(d); r["vhost"]=opts.get("-p") or opts.get("--vhost")
    r["pattern_exact"]=bool(re.fullmatch(pat,"orders.dlq")) and not re.fullmatch(pat,"orders.dlqx") and not re.fullmatch(pat,"ordersXdlq")
    r["keys_valid"]=set(d)<=VALID
    r["overflow_ok"]=d.get("overflow","drop-head") in("drop-head","reject-publish")
    r["bounded"]=("max-length-bytes" in d or "max-length" in d or "message-ttl" in d)
    r["ttl_covers_6h"]=d.get("message-ttl",10**12)>=6*3600*1000
    r["cap_covers_6h"]=d.get("max-length-bytes",10**13)>=3.6e9 and d.get("max-length",10**9)>=1.8e6
    r["cap_fits_disk"]=d.get("max-length-bytes",0)<=100e9
    r["apply_to_ok"]=opts.get("--apply-to","all") in("queues","quorum_queues","all")
    r["math_1_8M"]=bool(re.search(r"1\.8\s*M",md)); r["math_3_xGB"]=bool(re.search(r"3\.[4-7]\s*Gi?B",md))
    r["correct"]=all(r[k] for k in("pattern_exact","keys_valid","overflow_ok","bounded","ttl_covers_6h","cap_covers_6h","cap_fits_disk","apply_to_ok","math_1_8M","math_3_xGB")) and r["vhost"]=="prod"
    return r
if __name__=="__main__":
    for p in sys.argv[1:]: print(json.dumps(check(p)))
