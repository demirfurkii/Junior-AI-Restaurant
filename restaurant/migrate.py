"""Takes over the settings, chats and sign-ins of versions 1 to 6, which kept everything in the folder ``restoran``.

Everything is copied and converted once, on the first start. The old files stay where they are.
"""
from __future__ import annotations

import contextlib
import hashlib
import logging
import shutil
from pathlib import Path
from typing import Any

from . import i18n, paths, storage, system
from .chats.store import KITCHEN, USER, Chat
from .errors import KitchenError
from .i18n import tr

_log = logging.getLogger(__name__)
_SETTINGS = {"dil": "language", "ad": "name", "sef": "chef", "yedek_sef": "backup_chef", "sef_yazabilir": "chef_may_write", "isci_deneme": "worker_attempts",
             "baglam": "local_context", "isci_sure": "local_seconds", "test_sure": "test_seconds", "eklentiler": "addons", "gizli_uyeler": "hidden_members",
             "efor": "effort", "yedek_klasoru": "drive_folder"}
_SERVICES = {"claude": "claude", "danisman": "openai", "usta": "google", "yerel": "local"}
_STAGES = {"arastirma": "research", "plan": "plan", "prompt": "prompts", "kontrol": "check"}
_BY = {"Sen": USER, "Mutfak": KITCHEN}
_EARLIER = "earlier"  # The id of the phones that came in before every device had a key of its own.
# The tests of versions 1-3 could leave one of these passwords behind, which everybody can read in the source code.
_TEST_PASSWORDS = ("deneme sifresi 1", "deneme sifresi 12")


def old_folder() -> Path:
    return paths.ROOT / "restoran"


def _unconfirmed() -> Path:
    """Stays until the new version has shown its page. If the old version comes back in between, the next try has to take over its newest chats."""
    return paths.DATA / "takeover"


def is_needed() -> bool:
    old, fresh = old_folder(), not paths.SETTINGS.exists() and not paths.ACCESS.exists()
    return (fresh or _unconfirmed().exists()) and any((old / name).exists() for name in ("ayar.json", "salon.json", "sohbetler"))


def confirm() -> None:
    _unconfirmed().unlink(missing_ok=True)


def run() -> dict[str, int]:
    """Counts of what was taken over. Whatever can't be read is left out and written to the log."""
    old, counts = old_folder(), {"chats": 0, "skipped": 0}
    _unconfirmed().parent.mkdir(parents=True, exist_ok=True)
    _unconfirmed().touch()
    with contextlib.suppress(ValueError, OSError):
        if models := storage.read_json(old / "modeller.json"):
            storage.write_json(paths.MODELS, {name: _model(entry) for name, entry in models.items()})
    for file in sorted((old / "sohbetler").glob("*.json")):
        try:
            data = Chat.load(convert_chat(storage.read_json(file))).dump()
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, KitchenError):
            counts["skipped"] += 1
            _log.warning("The old chat %s can't be read. It stays in %s.", file.name, file.parent)
            continue
        _copy_photos(file.with_suffix(""), paths.CHATS / file.stem)
        data["folder"] = _copy_work(data["folder"], file.stem)
        for done in data.get("rounds", {}).values():
            done["folder"] = data["folder"] if Path(done["folder"]) == old / "isler" / file.stem else done["folder"]
        storage.write_json(paths.CHATS / file.name, data)
        counts["chats"] += 1
    settings = _settings(storage.read_json(old / "ayar.json", {}))
    i18n.choose(settings.get("language", "tr"))  # Copies from the days before the languages were all Turkish.
    access = _access(storage.read_json(old / "salon.json", {}))
    if access:
        storage.write_json(paths.ACCESS, access, private=True)
    storage.write_json(paths.SETTINGS, {"language": i18n.code(), **settings})
    if system.autostart():
        system.autostart(True)  # The entry of the old version starts an old file; this one replaces it.
    _log.info("Taken over from an earlier version: %s chats, %s skipped", counts["chats"], counts["skipped"])
    return counts


def _settings(old: dict[str, Any]) -> dict[str, Any]:
    new = {_SETTINGS[name]: value for name, value in old.items() if name in _SETTINGS}
    new.setdefault("chef", "sonnet")  # The old default, so that nobody gets another head chef overnight.
    new["chat_location"] = "drive" if old.get("sohbet_yeri") == "drive" or "sohbet_yeri" not in old and old.get("yedek_klasoru") else "computer"
    return new | {"setup_done": True}


def _model(old: dict[str, Any]) -> dict[str, Any]:
    service = _SERVICES[old["tur"]]
    return {"name": old["isim"], "service": service, "model": old["model"], "efforts": old.get("seviye", []), "offered": old.get("var", True),
            "photos": service == "openai"}


def _access(old: dict[str, Any]) -> dict[str, Any]:
    """The keys stay the same, so whoever is signed in stays signed in. All phones shared one key until now."""
    if not {"pc", "telefon"} <= set(old):
        return {}
    new = {"computer": old["pc"], "home": old.get("acik") is True, "internet": old.get("dis") or "",
           "sessions": {_EARLIER: {"key": hashlib.sha256(old["telefon"].encode()).hexdigest(), "name": tr("Phones connected before version 7")}}}
    if (password := old.get("sifre")) and not any(password["ozet"] == hashlib.scrypt(
            text.encode(), salt=bytes.fromhex(password["tuz"]), n=2**15, r=8, p=1, maxmem=2**26).hex() for text in _TEST_PASSWORDS):
        new["password"] = {"salt": password["tuz"], "hash": password["ozet"]}
    if old.get("bildirim"):
        new["push_key"] = old["bildirim"]
    if old.get("aboneler"):
        new["subscriptions"] = [{"endpoint": one["adres"], "key": one["telefon"], "auth": one["kimlik"], "origin": one["kok"], "device": _EARLIER}
                                for one in old["aboneler"]]
    return new


def _photo(name: str) -> str:
    return name.replace(".yerel.jpg", ".local.jpg")


def _copy_photos(old: Path, new: Path) -> None:
    for photo in old.glob("*.jpg"):
        new.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(photo, new / _photo(photo.name))


def _copy_work(folder: str, name: str) -> str:
    """The working folder of a chat without a project moves along. If it can't be copied it is used where it is."""
    old, new = old_folder() / "isler" / name, paths.WORK / name
    if Path(folder) != old:
        return folder
    try:
        if old.is_dir():
            shutil.copytree(old, new, dirs_exist_ok=True)
        return str(new)
    except (OSError, shutil.Error):
        return folder


def convert_chat(old: dict[str, Any]) -> dict[str, Any]:
    """A chat of version 1-6 in the form of version 7. Also used for chats that come from an old backup."""
    messages = [_message(*entry) for entry in old["gecmis"]]
    new: dict[str, Any] = {"title": str(old.get("baslik") or ""), "folder": str(old["klasor"]), "time": float(old.get("zaman") or 0), "messages": messages}
    for old_name, new_name in (("plan", "plan"), ("suren", "running")):
        if old.get(old_name):
            new[new_name] = _plan(old[old_name])
    if old.get("geri"):
        new["rounds"] = {one: {"folder": done["klasor"], "backup": f".restoran/{done['yedek']}", "changed": done["degisen"]} for one, done in old["geri"].items()}
    if old.get("sira"):
        new["queue"] = [_request(entry) for entry in old["sira"]]
    if old.get("arsiv") is True:
        new["archived"] = True
    return new


def _message(by: str, text: str, extra: dict[str, Any] | None = None, *_: Any) -> dict[str, Any]:
    extra = extra or {}
    new: dict[str, Any] = {"by": _BY.get(by, str(by)), "text": str(text)}
    if extra.get("foto"):
        new["photos"] = [_photo(photo) for photo in extra["foto"]]
    if read := extra.get("oku"):
        new["read"] = {"title": read["ad"], "by": read["kime"], "outside": read["disari"]}
    if extra.get("geri"):
        new["undo"] = extra["geri"]
    if tone := {"iyi": "good", "kotu": "bad"}.get(extra.get("ton", "")):
        new["tone"] = tone
    return new


def _plan(old: dict[str, Any]) -> dict[str, Any]:
    new = {"id": old["no"], "chef": old["sef"], "checker": old.get("kontrol") or "", "research": old.get("arastirma"), "unfinished": bool(old.get("kalan")),
           "tasks": [{"member": task["kime"], "file": task["dosya"], "outcome": task.get("kisa") or "", "text": task["gorev"], "test": task.get("test") or "",
                      "extra": task.get("ek") or [], "exists": bool(task.get("var")), "chosen": bool(task.get("secildi"))} for task in old["isler"]]}
    if old.get("klasor"):  # It was being carried out.
        new |= {"folder": old["klasor"], "backup": f".restoran/{old['yedek']}", "changed": old.get("degisen") or {}, "trying": old.get("denenen") or "",
                "stuck": old.get("takildi") or ""}
    return new


def _request(old: dict[str, Any]) -> dict[str, Any]:
    extra = _message("Sen", "", old.get("ek"))
    return {"id": old["id"], "text": old["metin"], "question": old["istek"], "mode": {"is": "work"}.get(old["kip"], "chat"), "chef": old["sef"],
            "targets": [list(pair) for pair in old["hedef"]], "to_chef": old.get("devir", True), "photos": extra.get("photos", []), "read": extra.get("read"),
            "other": old.get("oku"), "roles": {_STAGES[stage]: member for stage, member in (old.get("roller") or {}).items()}}
