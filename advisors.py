"""Limited subscription route. No API credentials or shared agent dispatch."""
import hashlib,json,re,subprocess,threading,time
from pathlib import Path
import chefs
from chefs import Blocked,Dolu

ASTRA='gpt-6.3-astra'
ORDER=(ASTRA,'claude','agy')
EN_UZUN=600000  # Karakter; Astra tek seferde yaklaşık 270 bin token okuyor.
PLANLAR=('plus','pro','team')  # Kullanımı aboneliğe dahil olanlar; kullandıkça ödenen planlar girmez.

def check_codex(env,model=ASTRA):
    """Codex'in yerini verir. Hesap, plan, kota veya kredi uygun değilse durur."""
    exe=chefs.tani('codex')
    try:return kota_bak(exe,env,model)
    except (KeyError,TypeError,ValueError,AttributeError,OSError):
        raise Blocked('Codex hesap ve kota bilgisi okunamadı. Oturum kapalı olabilir veya yeni sürüm biçimi değiştirmiştir.') from None

def hesap_sor(exe,env):
    """Hesap türü ve kalan hak; soru göndermez, kota harcamaz."""
    proc=subprocess.Popen([exe,'app-server','--stdio'],env=env,cwd=chefs.WORK,
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    timer=threading.Timer(40,proc.kill)  # Güncellemeden sonraki ilk açılış yavaştır.
    timer.start()
    def rpc(i,method,params):
        msg=dict(jsonrpc='2.0',method=method,params=params)
        if i:msg['id']=i
        proc.stdin.write((json.dumps(msg)+'\n').encode())
        proc.stdin.flush()
        if i:
            for line in proc.stdout:
                response=json.loads(line)
                if response.get('id')==i:return response['result']
            raise Blocked('Codex hesabı okunamadı')
    try:
        rpc(1,'initialize',dict(clientInfo=dict(name='junior',version='1.0')))
        rpc(0,'initialized',{})
        account=rpc(2,'account/read',dict(refreshToken=False))['account']
        usage=rpc(3,'account/rateLimits/read',{})
    finally:
        timer.cancel()
        proc.kill()
        proc.wait()
        proc.stdin.close()
        proc.stdout.close()
    return account,usage

def kota_bak(exe,env,model=ASTRA):
    cache=json.loads((Path.home()/'.codex/models_cache.json').read_bytes())
    if not any(m['slug']==model and m.get('visibility')=='list' for m in cache['models']):
        raise Blocked(f'{model} bu ChatGPT hesabının model listesinde yok')
    account,usage=hesap_sor(exe,env)
    identity=usage.get('accountId')
    if not identity:raise Blocked('Codex hesap kimliği belirsiz')
    tag=hashlib.sha256(identity.encode()).hexdigest()
    binding=chefs.ROOT/'.junior/astra-account.sha256'
    if not binding.exists():binding.write_text(tag)  # İlk kullanılan hesap bu kuruluma bağlanır.
    if binding.read_text()!=tag:raise Blocked('Codex hesabı değişti')
    if account['type']!='chatgpt' or account['planType'] not in PLANLAR:
        raise Blocked('Bu hesapta ChatGPT Plus, Pro veya Team aboneliği görünmüyor.')
    lim=usage['rateLimits']
    pencere=[lim[k] for k in ('primary','secondary') if lim.get(k)]  # Her planda ikisi birden olmayabilir.
    dolu=[q for q in pencere if q['usedPercent']>=95]
    if dolu:
        saat=max(q.get('resetsAt') or 0 for q in dolu)
        raise Dolu('ChatGPT kotan dolu'+(time.strftime(', %d.%m %H:%M gibi yenilenir',time.localtime(saat)) if saat else ''))
    if (lim['planType']!=account['planType']
        or usage.get('ordinaryUsageAllowed') is not True or lim['limitId']!='codex'
        or lim['credits'].get('hasCredits') is not False or lim['credits'].get('unlimited') is not False
        or lim['credits'].get('balance') not in (None,'0','0.00',0) or not pencere or not all(0<=q['usedPercent']<95 for q in pencere)):
        raise Blocked('GPT dahil kota veya kredi kontrolü geçmedi')
    return exe

def safe(q,web=False):
    if web:q=re.sub(r'https://\S+','',q) if not chefs.secret(q) else q  # Web açıksa kullanıcı sayfa adresi verebilir.
    return not (chefs.secret(q) or re.search(r'(?i)[\w.+-]+@[\w.-]+|\b\d{10,}\b|https?://|[a-z]:\\',q))

def advise(name,question,giris=None,web=False,efor='',dur=None):
    """giris: sorunun önüne konan yönerge. Verilmezse eski panelin düzeltme isteyen yönergesi kullanılır."""
    if not safe(question,web) or len(question)>600:raise Blocked('Paylaşım filtresi')
    if name in ('claude','agy') or name.startswith('agy/'):
        return chefs.consult(dict(action='consult',approved=True,chef=name.partition('/')[0],question=question),*([giris] if giris else []),
                             **({"web":True} if web else {}),**({"model":name,"efor":efor,"dur":dur} if web and name!='claude' else {}))
    if not name.startswith('gpt-'):raise Blocked('Bilinmeyen şef')
    return astra((giris or 'Araç kullanmadan tek kısa Türkçe düzeltme öner.')+'\n'+question,(200 if web else 100)*chefs.kat(efor),web,name,efor,dur)[:3000 if web else 1000]

def work(prompt,web=False,model=ASTRA,efor='',dur=None):
    """Kullanıcının baş şef seçtiği veya onayladığı planda iş verdiği GPT'ye giden uzun metin. Yalnızca metin döner, web dışında araçları kapalıdır."""
    if not 1<=len(prompt.strip())<=EN_UZUN:raise Blocked('Görev metni çok uzun.')
    prompt,geri=chefs.maskele(prompt)
    return geri(astra((chefs.YALNIZ_WEB if web else chefs.ARACSIZ)+prompt,chefs.is_suresi(prompt,efor),web,model,efor,dur))

def astra(prompt,seconds,web=False,model=ASTRA,efor='',dur=None):
    chefs.sira_bekle(dur)
    try:
        env=chefs.clean_env()
        args=[str(check_codex(env,model)),'exec','--ignore-user-config','--ephemeral','--no-subagents','--sandbox','read-only',
              '--disable','shell_tool','--disable','hooks','--disable','plugins','--disable','host_skills_read',
              '-c','web_search="live"' if web else 'web_search="disabled"','-c','model_provider="openai"','-c','forced_login_method="chatgpt"',
              '-c','project_doc_max_bytes=0',*(['-c',f'model_reasoning_effort="{efor}"'] if efor else []),'--model',model,'--json','-']
        events=chefs.run(args,env,prompt,seconds,dur)
        messages=[]
        for line in events.splitlines():
            event=json.loads(line)
            if event.get('type') in ('error','turn.failed'):raise Blocked('Codex danışması başarısız')
            item=event.get('item',{})
            if event.get('type')=='item.completed' and item.get('type')=='agent_message':
                messages.append(item['text'])
        if not messages:raise Blocked('GPT yanıtı alınamadı')
        return messages[-1]
    finally:
        chefs.LOCK.release()


