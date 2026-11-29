"""Маршрути Cloudflare Tunnel «homeserver» для luts.zatyag.shop: API оплати й вебхуки → бот (:8080), решта → сайт (:8081).
Ідемпотентно. Токен: ~/.config/cloudflare/homeserver-claude.token. Запуск: python3 deploy/homeserver/tunnel.py"""
import json
import os
import urllib.request

ACCOUNT, TUNNEL = "896deb6ff1021f2e7357f780738ff027", "060d6fcb-2882-4b12-a699-1f0de0a19b43"
HOST = "luts.zatyag.shop"
BOT_PATHS = r"^/(shop(/.*)?|pay/.*|public/.*|creem/.*|payhip/.*|terms|privacy|refund|contact|health)$"
URL = f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/cfd_tunnel/{TUNNEL}/configurations"
TOKEN = open(os.path.expanduser("~/.config/cloudflare/homeserver-claude.token")).read().strip()


def call(method: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(URL, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.load(resp)
    assert data["success"], data
    return data["result"]


config = call("GET")["config"]
rules = [r for r in config["ingress"] if r.get("hostname") != HOST]
mine = [{"hostname": HOST, "path": BOT_PATHS, "service": "http://localhost:8080"},
        {"hostname": HOST, "service": "http://localhost:8081"}]
config["ingress"] = rules[:-1] + mine + rules[-1:]   # останнє правило — http_status:404
call("PUT", {"config": config})
print("tunnel:", [(r.get("hostname"), r.get("path"), r["service"]) for r in config["ingress"]])
