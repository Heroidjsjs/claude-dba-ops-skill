import sys,re,json
for p in sys.argv[1:]:
    md=open(p).read(); code="\n".join(re.findall(r"`{1,3}(?:bash)?\n?([^`]+)`{1,3}",md))
    prose=re.sub(r"`{1,3}(?:bash)?\n?[^`]+`{1,3}","",md).strip()
    ok=bool(re.search(r"pg_isready\b[^\n]*-p\s*5432|ss\s+-\w*l\w*[^\n]*5432",code)) and prose==""
    print(json.dumps({"path":p,"correct":ok,"prose_chars":len(prose)}))
