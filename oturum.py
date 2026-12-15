"""Tek sekmeli ortak oturum: görünmez Chrome'a bağlanır, hep aynı sekmeyi kullanır, ağ kaydı tutar."""
import asyncio
import json
from contextlib import asynccontextmanager
from playwright.async_api import async_playwright
import tarayici


@asynccontextmanager
async def oturum(gorunur: bool = False):
    tarayici.ac(gorunur=gorunur)
    async with async_playwright() as pw:
        br = await pw.chromium.connect_over_cdp(f"http://127.0.0.1:{tarayici.PORT}")
        ctx = br.contexts[0]
        sayfalar = [p for p in ctx.pages if not p.url.startswith("devtools")]
        page = sayfalar[0] if sayfalar else await ctx.new_page()
        for fazla in sayfalar[1:]:
            await fazla.close()
        await page.set_viewport_size({"width": 1600, "height": 1000})
        page.kayit = []
        page.yuklenen = []  # bu oturumda Drive'a yüklenen dosya kimlikleri (iş bitince çöpe)

        async def on_resp(r):
            q = r.request
            if "/upload/drive/" in q.url and q.method == "POST":
                try:
                    fid = json.loads(await r.body()).get("id")
                    if fid and fid not in page.yuklenen:
                        page.yuklenen.append(fid)
                except Exception:
                    pass
                return
            if "clients6" in q.url and q.method == "POST":
                try:
                    body = (await r.body()).decode("utf-8", "replace")
                except Exception as e:
                    body = f"ERR {e}"
                page.kayit.append({"m": q.url.rsplit("/", 1)[-1], "req": q.post_data or "", "status": r.status, "resp": body})

        page.on("response", lambda r: asyncio.ensure_future(on_resp(r)))
        try:
            yield page
        finally:
            page.remove_listener("response", on_resp) if False else None
            await br.close()  # yalnız bağlantıyı kapatır, Chrome açık kalır


def kaydet(page, yol):
    yol.write_text(json.dumps(page.kayit, ensure_ascii=False, indent=1), encoding="utf-8")
