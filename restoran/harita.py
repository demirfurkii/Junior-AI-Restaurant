"""graphify kod haritasını şefe araç olarak sunar (MCP, stdio): python harita.py PROJE HARITA_KLASORU

Harita bilgisayarda çıkarılır, projeye hiçbir şey yazılmaz ve hiçbir yapay zekâ servisi çağrılmaz.
"""
import json
import subprocess
import sys
from pathlib import Path

from dil import yon

KOMUTLAR = ["def", "outline", "callers", "callees", "tests", "importers", "query"]
ARAC = {
    "name": "ara",
    "description": yon("Searches the project's code map; much cheaper than reading files, use this first. "
                       "def NAME: where it is defined. outline FILE: classes and functions in the file, with line numbers. "
                       "callers NAME: who calls it. callees NAME: what it calls. tests NAME: which tests try it. "
                       "importers FILE: who imports it. query QUESTION: broad search (with the names used in the code)."),
    "inputSchema": {"type": "object", "additionalProperties": False, "required": ["komut", "ad"], "properties": {
        "komut": {"type": "string", "enum": KOMUTLAR}, "ad": {"type": "string", "maxLength": 200}}},
    "annotations": {"readOnlyHint": True},
}


def graphify(cikti, *arg):
    # Projede değil harita klasöründe çalışır: projedeki json.py gibi bir dosya kitaplık yerine yüklenmesin.
    s = subprocess.run([sys.executable, "-X", "utf8", "-m", "graphify", *arg], cwd=cikti, stdin=subprocess.DEVNULL,
                       capture_output=True, encoding="utf-8", errors="replace", timeout=90,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return s.returncode, (s.stdout or s.stderr).strip()


def ara(proje, cikti, arg, taze):
    komut, ad = arg.get("komut"), str(arg.get("ad") or "").strip()
    if komut not in KOMUTLAR or not ad or ad.startswith("-") or len(ad) > 200 or "\n" in ad:
        raise ValueError(yon("Invalid search."))
    if not taze:  # Değişen dosya yoksa bir saniye sürer.
        Path(cikti).mkdir(parents=True, exist_ok=True)
        kod, metin = graphify(cikti, "extract", proje, "--code-only", "--no-cluster", "--out", cikti)
        if kod:
            raise ValueError(yon("The map could not be made, use Grep. ") + metin[-300:])
        taze.append(True)
    return graphify(cikti, komut, ad, "--graph", f"{cikti}/graphify-out/graph.json")[1][:8000] or yon("No results.")


def yanit(istek, proje, cikti, taze):
    yontem = istek.get("method")
    if yontem == "initialize":
        return {"protocolVersion": istek["params"]["protocolVersion"], "capabilities": {"tools": {}},
                "serverInfo": {"name": "graphify", "version": "1"}}
    if yontem == "ping":
        return {}
    if yontem == "tools/list":
        return {"tools": [ARAC]}
    if yontem == "tools/call":
        try:
            return {"content": [{"type": "text", "text": ara(proje, cikti, istek["params"].get("arguments") or {}, taze)}]}
        except (ValueError, OSError, subprocess.TimeoutExpired) as hata:
            return {"isError": True, "content": [{"type": "text", "text": str(hata)[:500]}]}
    raise KeyError(yontem)


def main():
    proje, cikti, taze = sys.argv[1], sys.argv[2], []
    for satir in sys.stdin.buffer:
        istek = json.loads(satir)
        if "id" not in istek:
            continue
        try:
            cevap = {"result": yanit(istek, proje, cikti, taze)}
        except (KeyError, TypeError, AttributeError):
            cevap = {"error": {"code": -32601, "message": "Not supported"}}
        print(json.dumps({"jsonrpc": "2.0", "id": istek["id"], **cevap}), flush=True)


if __name__ == "__main__":
    main()
