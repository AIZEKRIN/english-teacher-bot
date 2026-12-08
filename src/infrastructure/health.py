from aiohttp import web


async def start_health_server(host:str="0.0.0.0",port:int=8080):
    async def health(_request): return web.json_response({"status":"ok","service":"english-teacher-bot"})
    app=web.Application(); app.router.add_get("/health",health); app.router.add_get("/",health)
    runner=web.AppRunner(app); await runner.setup(); await web.TCPSite(runner,host,port).start(); return runner
