// стенд: статика + страница, которой управляем по HTTP
const http=require('http'),fs=require('fs'),path=require('path'),{chromium,devices}=require('playwright');
const ROOT=process.env.KV_VIEW||path.join(__dirname,'..','viewer'),PORT=+process.argv[2]||8090,CTL=PORT+1;
const MIME={'.html':'text/html; charset=utf-8','.js':'text/javascript','.css':'text/css','.json':'application/json','.txt':'text/plain','.webp':'image/webp','.png':'image/png','.svg':'image/svg+xml','.woff2':'font/woff2','.ttf':'font/ttf'};
http.createServer((q,r)=>{let p=decodeURIComponent(q.url.split(/[?#]/)[0]);if(p==='/')p='/index.html';const f=path.join(ROOT,p);if(!f.startsWith(ROOT)||!fs.existsSync(f)||fs.statSync(f).isDirectory()){r.writeHead(404);return r.end('no '+p)}r.writeHead(200,{'content-type':MIME[path.extname(f)]||'application/octet-stream','cache-control':'no-store'});fs.createReadStream(f).pipe(r)}).listen(PORT);
let b,pg,log=[];
(async()=>{b=await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});console.log('BENCH ready')})();
http.createServer(async(q,r)=>{let s='';for await(const c of q)s+=c;const o=JSON.parse(s||'{}');const done=(c,x)=>{r.writeHead(c,{'content-type':'application/json'});r.end(JSON.stringify(x))};
 try{
  if(o.open){if(pg)await pg.context().close();log=[];const ctx=await b.newContext(o.device?{...devices[o.device],...(o.ctx||{})}:{viewport:{width:o.w||960,height:o.h||600},deviceScaleFactor:o.dpr||1,...(o.ctx||{})});pg=await ctx.newPage();pg.on('console',m=>log.push(m.type()+': '+m.text()));pg.on('pageerror',e=>log.push('ERR '+e.message));if(o.init)await pg.addInitScript(o.init);await pg.goto('http://localhost:'+PORT+o.open)}
  if(o.size)await pg.setViewportSize({width:o.size[0],height:o.size[1]});
  if(o.wait)await pg.waitForFunction(o.wait,null,{timeout:o.timeout||90000});
  let v;if(o.run)v=await pg.evaluate(async c=>{const f=new Function('return (async()=>{'+c+'})()');return await f()},o.run);
  if(o.canvas){const d=await pg.evaluate(()=>window.__shot);fs.writeFileSync(o.canvas,Buffer.from(d.split(',')[1],'base64'))}
  if(o.shot)await pg.screenshot({path:o.shot,type:o.shot.endsWith('.jpg')?'jpeg':'png',...(o.shot.endsWith('.jpg')?{quality:88}:{}),...(o.clip?{clip:o.clip}:{})});
  done(200,{v,log:log.splice(0)});
 }catch(e){done(500,{err:e.message.slice(0,1500),log:log.splice(0)})}
}).listen(CTL);
