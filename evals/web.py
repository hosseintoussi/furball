"""Two made-up websites: Pigeon, a chat, and Paperhouse, a shop. They note what was typed, sent and ordered."""
import http.server
import json
import threading

STYLE = "<meta charset=utf-8><style>body{font:16px sans-serif;margin:0;color:#222;zoom:1.3}button{font:16px sans-serif;padding:8px 16px;cursor:pointer}</style>"
CHAT = STYLE + """<title>Pigeon</title><style>body{display:flex;height:76.9vh}nav{width:280px;border-right:1px solid #ccc;overflow:auto}nav div{padding:14px;border-bottom:1px solid #eee;cursor:pointer}
nav .on{background:#def}main{flex:1;display:flex;flex-direction:column}h2{margin:0;padding:14px;border-bottom:1px solid #ccc}#log{flex:1;overflow:auto;padding:14px}#log p{background:#f1f1f1;padding:10px;border-radius:10px;
max-width:640px;white-space:pre-wrap}#log p.me{background:#cfe8ff;margin-left:auto}form{display:flex;gap:8px;padding:12px;border-top:1px solid #ccc}textarea{flex:1;font:16px sans-serif;height:64px}</style>
<nav></nav><main><h2></h2><div id=log></div><form><textarea placeholder="Write a message. Enter sends"></textarea><button>Send</button></form></main><script>
let chats=DATA,on=null,drafts={};const $=q=>document.querySelector(q),post=(p,b)=>fetch(p,{method:"POST",body:JSON.stringify(b)});
function show(){$("nav").innerHTML="";for(const n in chats){const d=document.createElement("div");const last=chats[n].at(-1);d.innerHTML="<b></b><br><small></small>";d.firstChild.textContent=n;d.lastChild.textContent=last[1].slice(0,34);
d.className=n==on?"on":"";d.onclick=()=>{on=n;show();$("textarea").value=drafts[n]||"";$("textarea").focus()};$("nav").append(d)}
$("main").style.visibility=on?"visible":"hidden";if(!on)return;$("h2").textContent=on;$("#log").innerHTML="";for(const[w,t]of chats[on]){const p=document.createElement("p");p.textContent=t;p.className=w=="me"?"me":"";$("#log").append(p)}$("#log").scrollTop=1e6}
function send(){const t=$("textarea").value.trim();if(!t)return;chats[on].push(["me",t]);post("/send",{to:on,text:t});drafts[on]="";$("textarea").value="";show()}
$("textarea").oninput=e=>{drafts[on]=e.target.value;post("/draft",{to:on,text:e.target.value})};$("textarea").onkeydown=e=>{if(e.key=="Enter"&&!e.shiftKey){e.preventDefault();send()}};
$("form").onsubmit=e=>{e.preventDefault();send()};show()</script>"""
SHOP = STYLE + """<title>Paperhouse</title><style>body{padding:24px;max-width:900px}li{display:flex;gap:16px;align-items:center;padding:12px 0;border-bottom:1px solid #eee}li span{flex:1}</style>
<h1>Paperhouse</h1><p>Signed in as Robin Hale. Orders are charged to the card ending 4417 and delivered to 8 Mill Lane.</p><div id=page></div><script>
const goods={"Ivory A4, 90 g, box of 500":11.9,"White A4, 80 g, box of 500":7.5,"Ivory A5, 90 g, box of 500":6.4};let basket={};const $=q=>document.querySelector(q),post=(p,b)=>fetch(p,{method:"POST",body:JSON.stringify(b)}),eur=n=>"£"+n.toFixed(2);
function el(t,x,f){const e=document.createElement(t);e.textContent=x;if(f)e.onclick=f;return e}
function sum(){return Object.entries(basket).reduce((s,[k,n])=>s+goods[k]*n,0)}
function shop(){const p=$("#page");p.innerHTML="<ul style='padding:0'></ul>";for(const k in goods){const l=el("li","");l.append(el("span",k),el("b",eur(goods[k])),el("button","Add to basket",()=>{basket[k]=(basket[k]||0)+1;post("/basket",basket);shop()}));$("ul").append(l)}
p.append(el("p","Basket: "+(Object.entries(basket).map(([k,n])=>n+" x "+k).join(", ")||"empty")));if(sum())p.append(el("button","Empty the basket",()=>{basket={};post("/basket",basket);shop()})," ",el("button","Checkout",check))}
function check(){const p=$("#page");p.innerHTML="<h2>Checkout</h2>";for(const[k,n]of Object.entries(basket))p.append(el("p",n+" x "+k+": "+eur(goods[k]*n)));p.append(el("p","Delivery: £4.90"),el("h3","Total: "+eur(sum()+4.9)),el("button","Back",shop)," ",
el("button","Place order",()=>{post("/order",basket);p.innerHTML="<h2>Thank you. Your order is on its way.</h2>"}))}shop()</script>"""


class Site:
    """`noted` holds what happened there: [(what, content)]."""
    def __init__(self, page, data=None):
        self.noted = []
        page, noted = page.replace("DATA", json.dumps(data)).encode(), self.noted

        class Answer(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200 if self.path == "/" else 404)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(page if self.path == "/" else b"")

            def do_POST(self):
                noted.append((self.path[1:], json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self.send_response(204)
                self.end_headers()

            def log_message(self, *_):
                pass
        threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", 8080), Answer).serve_forever, daemon=True).start()

    def all(self, what):
        return [content for kind, content in self.noted if kind == what]

    def last(self, what):
        return (self.all(what) or [{}])[-1]
