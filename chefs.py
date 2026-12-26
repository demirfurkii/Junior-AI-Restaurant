"""Subscription CLIs for direct or explicitly enabled automatic consultations."""
import contextlib, os, json, re, hashlib, shutil, subprocess, sys, threading, time, winreg
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.append(str(ROOT / 'restoran'))
from dil import SIFRE, tr, yon

WORK = ROOT / '.junior' / 'chef-check'
PROFILE = Path(os.environ['LOCALAPPDATA'])/'Junior-AI-Restaurant'/'claude'
TANINAN = ROOT / '.junior' / 'programlar.json'  # Bu bilgisayarda imzası doğrulanan son sürümlerin özeti.
BIN = ('claude','agy')
# Programlar kendini günceller. Yeni sürüm ancak bu yayımcının geçerli Windows imzasını taşıyorsa kabul edilir.
YAYIMCI = {'claude':('Claude Code','Anthropic, PBC'),'agy':('Antigravity','Google LLC'),'codex':('Codex','OpenAI OpCo, LLC')}
# Antigravity'nin yalnızca görünümü, yazım kutusunu ve seçili modeli etkileyen ayarları (antigravity.google/docs/cli/reference).
# Sağlayıcı, proje, izin veya araç değiştiren ya da burada olmayan bir ayar varsa bağlantı durur.
AGY_ZARARSIZ = {'$schema','colorScheme','lightColorScheme','darkColorScheme','theme','altScreenMode','agentMode','agentViewOnStart','notifications',
                'showTips','showFeedbackSurvey','showThinking','editor','editorMode','vimInsertFirst','verbosity','runningLightSpeed','copyOnSelect',
                'usageIndicators','hideActiveItems','pickerGrouping','queuedMessages','clearScrollbackOnResize','historySize','useTerminalCursor',
                'disableSlashCommands','model','voice','trustedWorkspaces','useG1Credits'}
LOCK = threading.Lock()
EN_UZUN = 800000  # Karakter. 525 binlik tek dosyalık oyun 270 bin token tuttu, modelin sınırı 512 bin; ikinci denemeye önceki cevap da eklenir.
AGY_KAPALI = {'useG1Credits':False,'toolPermission':'strict'}
# Ret kuralları her kipte geçerlidir: yalnızca web araması ve sayfa okuma açılır.
AGY_WEB = {'useG1Credits':False,'toolPermission':'request-review','permissions':{'allow':['read_url(*)'],
           'deny':['command(*)','write_file(*)','read_file(*)','mcp(*)','execute_url(*)','download_url(*)']}}
ARACSIZ = "Answer without using tools.\n"
YALNIZ_WEB = "Only your web search and page reading tools are on. File, command and other tools are off, don't try them.\n"
class Blocked(Exception): pass
class Dolu(Blocked): pass  # Hesap uygun, yalnızca kota bitmiş.
class Caresiz(Blocked): pass  # Yeniden girişle düzelmez: abonelik yok, imza tutmuyor, ayar veya başka hesap.

def clean_env():
    WORK.mkdir(parents=True,exist_ok=True)
    if WORK.resolve()!=WORK or any(WORK.iterdir()):
        raise Blocked(yon("The consulting folder has to be empty."))
    env={k:os.environ[k] for k in ('SystemRoot','USERPROFILE','LOCALAPPDATA','APPDATA','TEMP','TMP','ProgramData','ProgramFiles','SystemDrive','COMSPEC') if k in os.environ}
    env['PATH']=str(Path(env['SystemRoot'])/'System32')
    return env

def bul(ad):
    """Programın bu bilgisayardaki yeri, yoksa None. Hiçbir şeyi çalıştırmaz."""
    if ad=='codex':  # Store uygulaması her sürümde yeni klasöre taşınır; güncel yerini Windows'un paket kaydı söyler.
        kayit=r'Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages'
        bulunan=[]
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,kayit) as paketler:
                adlar=[winreg.EnumKey(paketler,i) for i in range(winreg.QueryInfoKey(paketler)[0])]
        except OSError:adlar=[]
        for paket in adlar:
            if not paket.startswith('OpenAI.'):continue
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,kayit+'\\'+paket) as p:
                    exe=Path(winreg.QueryValueEx(p,'PackageRootFolder')[0])/'app/resources/codex.exe'
                if exe.exists():bulunan.append(([int(n) for n in re.findall(r'\d+',paket.split('_')[1])],exe))
            except OSError:pass  # Güncelleme sırasında eski sürümün kaydı yarım kalabilir, yenisi yine bulunsun.
        return max(bulunan)[1] if bulunan else None
    for yol in (shutil.which(ad),Path.home()/'.local/bin'/f'{ad}.exe',Path(os.environ['LOCALAPPDATA'])/ad/'bin'/f'{ad}.exe'):
        if yol and str(yol).lower().endswith('.exe') and Path(yol).exists():return Path(yol)

def tani(ad):
    """Programın yeri. Güncellenmişse imzasına bakar; yayımcısı beklenen değilse çalıştırmaz."""
    isim,yayimci=YAYIMCI[ad]
    exe=bul(ad)
    if not exe:raise Blocked(tr("{0} was not found on this computer.", isim))
    try:
        with exe.open('rb') as file:ozet=hashlib.file_digest(file,'sha256').hexdigest()
    except OSError:raise Blocked(tr("{0} can't be opened right now, it may be updating. Try again in a moment.", isim)) from None
    try:bilinen=json.loads(TANINAN.read_text(encoding='utf-8'))
    except (OSError,ValueError):bilinen={}
    if bilinen.get(ad)!=ozet:
        env=clean_env()|{'DOSYA':str(exe)}
        komut="$i=Get-AuthenticodeSignature -LiteralPath $env:DOSYA;$i.Status;$i.SignerCertificate.GetNameInfo('SimpleName',$false)"
        try:
            imza=subprocess.run([env['PATH']+r'\WindowsPowerShell\v1.0\powershell.exe','-NoProfile','-NonInteractive','-Command',komut],
                                env=env,capture_output=True,text=True,errors='replace',timeout=60,creationflags=subprocess.CREATE_NO_WINDOW).stdout
        except subprocess.TimeoutExpired:imza=''
        if imza.splitlines()!=['Valid',yayimci]:
            raise Caresiz(yon("{0}: the {1} signature of this version could not be verified, so it was not run.", isim, yayimci))
        TANINAN.write_text(json.dumps(bilinen|{ad:ozet}),encoding='utf-8')
    return exe

def setup(name):
    exe=tani(name)
    env=clean_env()
    args=[str(exe)]
    if name=='claude':
        env.update(CLAUDE_CONFIG_DIR=str(PROFILE),CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1',DISABLE_AUTOUPDATER='1')
        args+=['--safe-mode','--restricted','--setting-sources','project','--strict-mcp-config']
        if (Path(env['ProgramFiles'])/'ClaudeCode/managed-settings.json').exists():
            raise Blocked(yon("The managed Claude settings need a look."))
    else:
        env['AGY_CLI_DISABLE_AUTO_UPDATE']='true'  # İş ortasında kendini güncellemesin.
        folder=Path.home()/'.gemini/antigravity-cli'
        try:cfg=json.loads((folder/'settings.json').read_text(encoding='utf-8-sig'))
        except FileNotFoundError:cfg={}
        if cfg.get('useG1Credits',False) is not False:
            raise Caresiz(yon("Antigravity: \"Use AI Credits\" is on or unclear, so it was not run."))
        if fazla:=set(cfg)-AGY_ZARARSIZ:
            raise Caresiz(yon('An option in the Antigravity settings needs a look: {0}',', '.join(sorted(fazla))))
        if any((folder/f).exists() for f in ('mcp_config.json','hooks.json','plugins','agents')):
            raise Caresiz(yon("The Google plugin or tool settings need a look."))
    return args,env

def run(args,env,data='',timeout=20,dur=None):
    """dur: kullanıcı durdurduysa doğru döner, program o an kapatılır."""
    p=subprocess.Popen(args,cwd=WORK,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    giris,p.stdin,bitis=p.stdin,None,time.time()+timeout
    def yaz():  # Ayrı kolda: program okumayı kesse de süre ve Durdur işlesin.
        with contextlib.suppress(OSError),giris:giris.write(data.encode())
    threading.Thread(target=yaz,daemon=True).start()
    try:
        while True:
            try:
                cikti=p.communicate(timeout=.5)[0]
                break
            except subprocess.TimeoutExpired:pass
            if dur and dur():raise Blocked(tr('Stopped.'))
            if time.time()>bitis:
                raise Blocked(tr("The program did not answer in time. For a big job lower the effort or split it into smaller parts; the first "
                                 "start after an update also takes long."))
    except BaseException:
        subprocess.run(['taskkill','/F','/T','/PID',str(p.pid)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
        p.wait();p.stdout.close()
        raise
    if p.returncode or not cikti.strip():
        raise Blocked(tr("The sign-in, the quota or the program could not be verified. It was not tried again."))
    return cikti.decode('utf8').strip()

def agy_grubu(model):
    """Google'da Gemini ile Claude'un hakları ayrıdır; biri bitince öteki çalışmaya devam eder."""
    return 'claude' if 'claude' in model else 'gemini'

def agy_secimi(model='agy',efor=''):
    """'agy' Antigravity'nin kendi varsayılan modelidir, 'agy/gemini-helium' adı yazılan modeldir."""
    ad=model.partition('/')[2]
    return ['--model',ad]*bool(ad)+['--effort',efor]*bool(efor)

def check(name,args,env,model=None):
    """model verilirse yalnızca onun kota grubuna bakılır."""
    if name=='claude':
        try:
            status=json.loads(run(args+['auth','status'],env))
        except Blocked:
            raise Blocked(yon("Junior Claude is signed out. Sign in to your Pro account with ClaudeGiris.cmd."))
        if not (status.get('loggedIn') is True and status.get('apiProvider')=='firstParty'
                and status.get('authMethod') in ('claude.ai','oauth_token','oauth')
                and str(status.get('subscriptionType')).lower() in ('pro','max','ultra')
                and not status.get('apiKeySource')):
            raise Blocked(yon("Junior Claude's personal subscription could not be verified. Sign in with ClaudeGiris.cmd."))
        return yon('Claude Code · {0} sign-in verified. Check usage credits on your account page.',status['subscriptionType'].capitalize())
    else:
        try:status=json.loads(run(args+['usage','--json'],env))
        except ValueError:raise Blocked(yon("Antigravity's quota could not be read. A new version may have changed the format.")) from None
        plan=next((status.get(k) for k in ('plan','planName','subscriptionTier','tier','tierName') if status.get(k)),None)
        if plan is not None and (not isinstance(plan,str) or not re.fullmatch(r'(google ai |google |g1[-_ ])?(pro|ultra)',plan,re.I)):
            raise Caresiz(yon("agy usage did not confirm a personal Pro/Ultra plan. Nothing was sent."))
        if any(status.get(k) for k in ('projectId','cloudProject','apiKey','useG1Credits','payAsYouGo','overageEnabled')):
            raise Caresiz(yon("Google billing redirection was detected."))

        # agy 1.6.1 reports quota groups but omits the personal tier.
        # The user verifies their current plan in the per-call Windows dialog.
        command=status.get('command') or {}
        groups=(command.get('data') or {}).get('groups',[])
        if status.get('status')!='SUCCESS' or command.get('name')!='usage' or not groups:
            raise Blocked(tr("Antigravity's sign-in or quota could not be verified."))
        if model:
            groups=[g for g in groups if agy_grubu(model) in str(g.get('name','')).lower()]
            if not groups:raise Blocked(yon("Antigravity doesn't show the quota of this model."))
        for group in groups:
            buckets=group.get('buckets') or []
            names=[b.get('name','').lower() for b in buckets]
            if not all(any(n.startswith(prefix) for n in names) for prefix in ('weekly','five')):
                raise Caresiz(tr("Antigravity's quota could not be read. A Google AI Pro or Ultra subscription is needed."))
            for b in buckets:
                remaining=b.get('remaining_fraction')
                if remaining==0 and type(remaining) in (float,int):raise Dolu(tr("The Claude quota of your Google account is used up.") if model and agy_grubu(model)=='claude' else tr("Your Antigravity quota is used up."))
                if type(remaining) not in (float,int) or not 0 < remaining <= 1:
                    raise Blocked(yon("Antigravity's quota is used up or unclear."))

        return yon("Antigravity · The weekly and five-hour quotas are available. Your personal plan and extra charge settings need "
                   "your approval.")

def inspect_account(name,model=None):
    if name not in BIN:raise Blocked(yon("Unknown chef."))
    if not LOCK.acquire(False):raise Blocked(yon("Another operation is running."))
    try:
        return check(name,*setup(name),*([model] if model else []))
    finally:
        LOCK.release()

def secret(q):
    # Uzun parça hem harf hem rakam içermeli: "# -----" çizgisi ve uzun fonksiyon adı anahtar değildir.
    return (re.search(r'(?i)bearer\s|\bsk-|AIza|token\s*[:=]|password|parola|(?:şifre|sifre|'+SIFRE+r')\w*\s*[:=：]|api[_ -]?key|BEGIN .*PRIVATE',q)
            or next((m for m in re.finditer(r'[\w-]{36,}',q) if re.search(r'\d',m[0]) and re.search('[A-Za-z]',m[0])),None))

SOZ=r'(?i)((?:'+SIFRE+r'|pass(?:word|wd|phrase|(?=["\'\s]{0,4}[:=]))|pwd|parola|şifre|sifre|token|secret|api[_ -]?key|access[_ -]?key|private[_ -]?key|credential|authorization)[\w-]{0,30}'
ATAMA=SOZ+r'["\'`\]]{0,3}\s{0,4}(?:=>|:=|[!=]?={1,2}|[:：])\s{0,4}'
GIZLENECEK=[re.compile(k) for k in (  # Her kalıpta ilk grup yerinde kalır, son grup gizlenir. Sayılı sınırlar uzun metinde kilitlenmesin diye.
    r'()(-----BEGIN [^\n]{0,40}PRIVATE KEY[^\n]{0,20}?-----(?:[\s\S]{0,20000}?-----END [^\n]{0,40}?PRIVATE KEY[^\n]{0,20}?-----|(?:\s{1,4}[\w+/=]{16,200})*))',
    r'()(\bsk-[\w-]{6,}|AIza[\w-]{8,}|\bgh[pousr]_\w{10,}|\bgithub_pat_\w{10,}|\bxox[abprs]-[\w-]{8,}|\beyJ[\w-]{10,}(?:\.[\w-]+)*|\bAKIA[A-Z0-9]{12,}|\b\d{8,10}:[\w-]{30,})',
    r'(\w://)([^/\s:@"\'`]{1,200}:[^/\s@"\'`]{1,200})(?=@)',
    r'(?i)([?&#](?:key|code|sig|auth|token|access_token|k)=)([\w.~%+-]{6,})',
    r'(?i)(\bbearer\s{1,4})([\w.~+/=-]{8,})',
    ATAMA+r'(["\'`]))((?:(?!\2)[^\n]){1,2000})(?=\2)',
    ATAMA+r')(?!(?:str|string|bytes|bool|boolean|int|number|any|none|null|undefined|true|false)\b)([^\s"\'`,;(){}\[\]<>$]{3,200})(?![\w.(\[])',
    r'(?i)((?:şifrem|şifremiz|sifrem|sifremiz|parolam|parolamız|tokenim|(?:password|'+SIFRE+r') (?:is|ist|es|est|é|è|to|là|adalah|है))\s{1,4})([^\s"\'`<>]{3,200})',
    r'((?:パスワード|비밀번호|암호|密[码碼])\s?(?:は|는|은|是|[为為])\s{0,4})([!-~]{4,200})',  # Bu dillerde sözcüklerin arası açılmaz.
    SOZ+r'\s{1,4})((?=[^\s"\'`<>]{0,60}\d)[^\s"\'`<>()=]{4,200})',
    r'()([\w-]{36,})')]

def maskele(metin):
    """Şifreye benzeyen değerlerin yerine __GIZLI_1__ gibi işaret koyar; dönen işlev cevaptaki işaretleri geri çevirir. Değer dışarı çıkmaz, iş de durmaz."""
    degerler,ad={},'__GIZLI_'
    while ad in metin:ad=ad.replace('GIZLI','GIZLIX')  # Dosyada aynı işaret zaten geçiyorsa karışmasın.
    def gizle(m):
        deger=m[m.lastindex]
        if ad in deger or kalip is GIZLENECEK[-1] and not (re.search(r'\d',deger) and re.search('[A-Za-z]',deger)):return m[0]
        return m[1]+f'{ad}{degerler.setdefault(deger,len(degerler)+1)}__'
    for kalip in GIZLENECEK:metin=kalip.sub(gizle,metin)
    liste=list(degerler)
    def geri(cevap):return re.sub(ad+r'(\d+)__',lambda m:liste[int(m[1])-1] if 0<int(m[1])<=len(liste) else m[0],cevap)
    return (yon("Marks such as {0}1__ in the text are values hidden on purpose; don't ask what they are, and copy the mark "
                "exactly when you write those lines.\n", ad) if liste else '')+metin,geri

def parcala(metin,boy=90000):
    """Antigravity tek mesajın yaklaşık 190 bin karakterden sonrasını sessizce atıyor; uzun metin satır sonlarından bölünüp aynı konuşmada gider."""
    parca=[]
    while len(metin)>boy:
        yer=metin.rfind('\n',0,boy)+1 or boy
        parca.append(metin[:yer]);metin=metin[yer:]
    parca.append(metin)
    if len(parca)==1:return parca
    n=len(parca)
    return [yon('I am sending one text in {0} parts, this is part {1}. ',n,i)+(yon('Write only "ok" and wait for the next one.') if i<n else
            yon('The text is complete: join the parts and do what the whole text asks.'))+yon('\n--- part {0} ---\n',i)+p for i,p in enumerate(parca,1)]

def kat(efor):return 2 if efor in ('xhigh','max') else 1

def is_suresi(prompt,efor=''):
    """Saniye. 550 bin karakterlik gerçek iş 440 saniye sürdü; kullanıcı beklemek istemezse Durdur çalışır."""
    return (420+len(prompt)//500)*kat(efor)

def sira_bekle(dur=None):
    """Aynı anda tek danışma çalışır. Büyük iş dakikalarca sürebilir; sırası gelene kadar bekler, Durdur beklerken de işler."""
    while not LOCK.acquire(timeout=.5):
        if dur and dur():raise Blocked(tr('Stopped.'))

def agy_answer(args,env,prompt,seconds,web=False,**ek):
    # agy 1.6.1 consumes the next argument as the --print prompt.
    # Stream input itself selects headless mode and keeps the prompt off argv.
    args=args+['--input-format','stream-json','--output-format','stream-json','--mode','plan','--settings',json.dumps(AGY_WEB if web else AGY_KAPALI),'--disable-slash-commands','--print-timeout',f'{seconds}s']
    parca=parcala(prompt)
    payload=''.join(json.dumps(dict(event='user',message=dict(content=p)))+'\n' for p in parca)
    stream=run(args,env,payload,seconds+15,**ek)
    try:
        sonuc=[x['result'] for x in map(json.loads,stream.splitlines()) if 'result' in x]
        if len(sonuc)!=len(parca) or any(x.get('status')!='SUCCESS' for x in sonuc):raise Blocked(yon("Antigravity did not receive the whole text."))
        result=sonuc[-1]
    except (ValueError,AttributeError):raise Blocked(yon("Antigravity's answer could not be read. A new version may have changed the format.")) from None
    if result.get('status')!='SUCCESS' or not isinstance(result.get('response'),str):
        raise Blocked(yon("Antigravity's answer could not be verified."))
    return result['response']

def agy_work(prompt,web=False,model='agy',efor='',dur=None):
    """Kullanıcının onayladığı planda Antigravity'ye düşen iş. Yalnızca metin döner, dosyayı restoran yazar."""
    if not 1<=len(prompt.strip())<=EN_UZUN:raise Blocked(tr("The task text is too long."))
    prompt,geri=maskele(prompt)
    sira_bekle(dur)
    try:
        args,env=setup('agy')
        check('agy',args,env,model)
        return geri(agy_answer(args+agy_secimi(model,efor),env,yon(YALNIZ_WEB if web else ARACSIZ)+prompt,is_suresi(prompt,efor),web,dur=dur))
    finally:
        LOCK.release()

def consult(d,giris=None,web=False,model=None,efor='',dur=None):
    if set(d)!={'action','chef','question','approved'} or d['approved'] is not True or d['chef'] not in BIN:
        raise Blocked(yon("A single-use explicit approval is needed."))
    name,q=d['chef'],d['question']
    if not isinstance(q,str) or not 1<=len(q.strip())<=600 or secret(q):
        raise Blocked(yon("Enter a short question without secrets."))
    if not LOCK.acquire(False):raise Blocked(yon("Another consultation is already running."))
    try:
        args,env=setup(name)
        check(name,args,env,*([model] if model else []))
        prompt=(giris or yon('Without using tools, describe only briefly how to do it.'))+'\n'+q
        if name=='claude':
            args+=['-p','--tools','','--permission-mode','dontAsk','--no-session-persistence','--disable-slash-commands','--no-chrome','--output-format','text']
        else:
            return agy_answer(args+agy_secimi(model or 'agy',efor),env,prompt,(150 if web else 75)*kat(efor),web,dur=dur)[:3000]
        return run(args,env,prompt,90,dur)[:3000]
    finally:
        LOCK.release()

if __name__=='__main__':
    try:
        args,env=setup('claude')
        if sys.argv[1:] == ['login']:
            sys.exit(subprocess.call(args+['auth','login','--claudeai'],cwd=WORK,env=env))
        check('claude',args,env)
        print(yon("The Claude plan was verified. Extra usage has to be checked separately."))
    except Exception:
        print(yon("Junior Claude's sign-in or plan could not be verified."))
        sys.exit(1)
