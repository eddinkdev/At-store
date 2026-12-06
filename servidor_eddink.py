from __future__ import annotations

import argparse
import html
import ipaddress
import os
from pathlib import Path, PurePosixPath
import socket
from urllib.parse import quote, unquote, urlsplit
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent
SERVER_SCRIPT = Path(__file__).resolve()

class ReadOnlyHandler(SimpleHTTPRequestHandler):
    server_version = "EddinkShare/1.0"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def translate_path(self, path):
        decoded = unquote(urlsplit(path).path)
        parts = [p for p in PurePosixPath(decoded).parts if p not in ("/", "", ".", "..")]
        candidate = ROOT.joinpath(*parts).resolve()
        try:
            candidate.relative_to(ROOT)
        except ValueError:
            return str(ROOT / "__not_found__")
        if candidate == SERVER_SCRIPT:
            return str(ROOT / "__not_found__")
        return str(candidate)

    def list_directory(self, path):
        try:
            entries = list(os.scandir(path))
        except OSError:
            self.send_error(404, "Pasta indisponível")
            return None

        visible = []
        for entry in entries:
            if entry.name.startswith(".") or entry.name.lower() in {"system volume information", "$recycle.bin"}:
                continue
            if Path(entry.path).resolve() == SERVER_SCRIPT:
                continue
            try:
                is_dir = entry.is_dir(follow_symlinks=False)
                size = entry.stat(follow_symlinks=False).st_size if not is_dir else None
            except OSError:
                continue
            visible.append((entry.name, is_dir, size))

        visible.sort(key=lambda item: (not item[1], item[0].casefold()))
        current_path = urlsplit(self.path).path
        if not current_path.endswith("/"):
            current_path += "/"

        safe_current_path = html.escape(current_path, quote=True)
        rows = []
        for name, is_dir, size in visible:
            safe_name = html.escape(name)
            href = quote(name, safe="")
            if is_dir:
                href += "/"
            kind = "PASTA" if is_dir else "ARQUIVO"
            size_text = "—" if is_dir else self.format_size(size or 0)
            icon = "▰" if is_dir else "↧"
            rows.append(
                f'<a class="row" href="{safe_current_path}{href}">'
                f'<span class="file-icon">{icon}</span><span class="file-name">{safe_name}</span>'
                f'<span class="file-kind">{kind}</span><span class="file-size">{size_text}</span>'
                f'<span class="file-arrow">↗</span></a>'
            )

        parent = ""
        if current_path.strip("/"):
            parent = '<a class="back" href="../">← Voltar</a>'
        listing = "\n".join(rows) or '<div class="empty">Esta pasta está vazia.</div>'
        page = f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#10140f"><title>Arquivos · Eddink</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#0d100d;color:#f0f2ea;font-family:system-ui,-apple-system,Segoe UI,sans-serif;min-height:100vh}}
main{{max-width:820px;margin:auto;padding:clamp(24px,6vw,58px) 20px}}.top{{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #ffffff18;padding-bottom:22px}}
.brand{{display:flex;align-items:center;gap:12px}}.mark{{width:38px;height:38px;border:1px solid #c7f36b90;color:#c7f36b;border-radius:50%;display:grid;place-items:center;font:600 14px monospace}}
.name{{font:600 11px monospace;letter-spacing:.14em}}.sub{{font:9px monospace;color:#899084;letter-spacing:.12em;margin-top:4px}}
.mode{{font:9px monospace;color:#c7f36b;border:1px solid #c7f36b44;border-radius:99px;padding:8px 11px;letter-spacing:.08em}}
h1{{font-size:clamp(32px,7vw,52px);line-height:1;letter-spacing:-.06em;font-weight:550;margin:33px 0 8px}}.intro{{font-size:12px;line-height:1.7;color:#929a8d;margin:0 0 24px}}
.path{{font:9px monospace;color:#788172;letter-spacing:.09em;text-transform:uppercase;margin-bottom:8px}}.list{{border:1px solid #ffffff1a;border-radius:14px;overflow:hidden;background:#ffffff04}}
.row{{display:grid;grid-template-columns:28px 1fr 80px 78px 20px;gap:10px;align-items:center;padding:14px 17px;border-bottom:1px solid #ffffff10;color:inherit;text-decoration:none;transition:background .18s}}
.row:last-child{{border-bottom:0}}.row:hover{{background:#c7f36b0b}}.file-icon{{color:#c7f36b;font-size:14px}}.file-name{{font-size:12px;overflow-wrap:anywhere}}.file-kind,.file-size{{font:8px monospace;color:#778071;letter-spacing:.06em}}.file-arrow{{color:#858f7a;font-size:13px}}
.empty{{padding:23px;color:#929a8d;font-size:12px}}.back{{display:inline-block;color:#c7f36b;text-decoration:none;font:10px monospace;margin:0 0 13px}}
.note{{margin-top:16px;color:#7c8577;font:9px monospace;line-height:1.7}}.note b{{color:#c7f36b;font-weight:400}}footer{{margin-top:30px;border-top:1px solid #ffffff18;padding-top:16px;color:#687163;font:8px monospace;letter-spacing:.08em}}
@media(max-width:500px){{.row{{grid-template-columns:22px 1fr 56px 56px 14px;gap:7px;padding:13px 11px}}.file-name{{font-size:11px}}.file-kind,.file-size{{font-size:7px}}.mode{{font-size:8px;padding:7px 9px}}}}
</style></head><body><main><header class="top"><div class="brand"><span class="mark">E.</span><div><div class="name">EDDINK · ARQUIVOS</div><div class="sub">COMPARTILHAMENTO LOCAL</div></div></div><span class="mode">SOMENTE LEITURA</span></header>
<h1>Seus arquivos,<br>ao alcance.</h1><p class="intro">Toque em um arquivo para abrir ou baixar. Entre em uma pasta para ver o que há dentro.</p>
{parent}<div class="path">PASTA ATUAL · {html.escape(current_path)}</div><div class="list">{listing}</div>
<p class="note"><b>●</b> Este compartilhamento só permite visualizar e baixar arquivos. Para acessá-lo, celular e computador precisam estar na mesma rede Wi-Fi.</p>
<footer>EDDINK · SERVIDOR LOCAL</footer></main></body></html>"""

        encoded = page.encode("utf-8", "surrogateescape")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)
        return None

    @staticmethod
    def format_size(size):
        if size < 1024:
            return f"{size} B"
        if size < 1024 * 1024:
            return f"{size / 1024:.1f} KB"
        if size < 1024 * 1024 * 1024:
            return f"{size / (1024 * 1024):.1f} MB"
        return f"{size / (1024 * 1024 * 1024):.1f} GB"

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_POST(self):
        self.send_error(405, "Servidor somente para leitura")

    do_PUT = do_POST
    do_DELETE = do_POST
    do_PATCH = do_POST

    def log_message(self, fmt, *args):
        print(f"{self.client_address[0]} - {fmt % args}", flush=True)

class LocalServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def get_display_ip(bind):
    if bind != "0.0.0.0":
        return bind
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            return probe.getsockname()[0]
    except OSError:
        return "confira o IP local do computador"
def main():
    parser = argparse.ArgumentParser(description="Compartilha somente os arquivos da pasta Eddink em modo leitura.")
    parser.add_argument("--bind", default="0.0.0.0", help="Endereço local para escutar")
    parser.add_argument("--port", type=int, default=8765, help="Porta HTTP")
    args = parser.parse_args()

    server = LocalServer((args.bind, args.port), ReadOnlyHandler)
    display_ip = args.bind
    if args.bind == "0.0.0.0":
        display_ip = get_display_ip(args.bind)
    print(f"Compartilhando: {ROOT}", flush=True)
    print(f"Endereço: http://{display_ip}:{args.port}/", flush=True)
    print("Modo somente leitura. Pressione Ctrl+C para encerrar.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        print("Servidor encerrado.", flush=True)

if __name__ == "__main__":
    main()






