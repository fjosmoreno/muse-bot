"""Append 20 AAA, individually addressable effects to the JHOW motion library.

These are original implementations informed by the public catalogues at
getlayers.ai and motionsites.ai, not copies of their templates or assets.
"""
import json
from pathlib import Path

PATH = Path("companion/motion_library/effects.json")

REF_LAYERS = {"title": "GetLayers AI", "url": "https://www.getlayers.ai/", "note": "referência de direção cinematográfica"}
REF_MOTION = {"title": "MotionSites", "url": "https://motionsites.ai/", "note": "referência de sites 3D e motion"}
REF_24 = {"title": "24fps", "url": "https://24fps.dev/explore?tool=html%2Fjs", "note": "referência de motion graphics"}

E = []

def add(id, name, category, tags, description, best_for, html, css, js="", refs=None, tier="AAA"):
    E.append({
        "id": id, "name": name, "category": category, "tags": tags,
        "description": description, "best_for": best_for, "tier": tier,
        "html": html.strip(), "css": css.strip(), "js": js.strip(),
        "source": refs or [REF_LAYERS, REF_MOTION],
        "license": "Implementação original JHOW, inspirada em referências públicas; não copie assets ou código de terceiros.",
    })

add("aaa-cinematic-device", "Device cinematográfico 3D", "hero",
    ["3d", "device", "laptop", "hero", "cinematic", "produto"],
    "Notebook em perspectiva com tela viva, brilho e parallax de câmera no ponteiro.",
    "SaaS premium, curso, lançamento de produto digital.",
    """
<section class="aaa-device" data-aaa-device>
  <div class="aaa-device__glow"></div>
  <div class="aaa-device__stage">
    <div class="aaa-device__lid">
      <div class="aaa-device__screen"><span>JHOW</span><b>Cinematic websites</b><i></i></div>
    </div>
    <div class="aaa-device__base"></div>
  </div>
</section>
""",
    """
.aaa-device{--dx:0;--dy:0;position:relative;display:grid;place-items:center;min-height:74vh;padding:56px 20px;background:#08090c;color:#f3f0e8;perspective:1200px;overflow:hidden}
.aaa-device__glow{position:absolute;width:60vw;aspect-ratio:1;border-radius:50%;background:radial-gradient(circle,#2f6bff55,#b14dff22,transparent 68%);filter:blur(80px)}
.aaa-device__stage{position:relative;width:min(720px,86vw);transform:rotateX(calc(var(--dy) * -8deg)) rotateY(calc(var(--dx) * 11deg));transition:transform .22s ease-out;transform-style:preserve-3d}
.aaa-device__lid{position:relative;aspect-ratio:16/10;border:8px solid #1b1d22;border-radius:18px 18px 6px 6px;background:#0e1015;box-shadow:0 40px 90px #000b;overflow:hidden}
.aaa-device__screen{position:absolute;inset:9px;border-radius:10px;overflow:hidden;background:radial-gradient(circle at 20% 20%,#2f6bff,#0b0c12 55%);display:grid;place-content:center;text-align:center;gap:10px}
.aaa-device__screen span{font:800 11px/1 ui-monospace,monospace;letter-spacing:.3em;color:#c8ff3d}
.aaa-device__screen b{font:800 clamp(24px,4vw,52px)/1 system-ui,sans-serif;letter-spacing:-.05em}
.aaa-device__screen i{display:block;width:120px;height:3px;background:#c8ff3d;margin:8px auto}
.aaa-device__base{height:18px;margin:4px auto 0;border-radius:0 0 18px 18px;background:linear-gradient(#2a2d35,#111);box-shadow:0 12px 0 #07080a}
@media (prefers-reduced-motion:reduce){.aaa-device__stage{transform:none}}
""",
    """
(() => {
  const root = document.querySelector('[data-aaa-device]');
  if (!root || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  root.addEventListener('pointermove', (e) => {
    const r = root.getBoundingClientRect();
    root.style.setProperty('--dx', (((e.clientX - r.left) / r.width) * 2 - 1).toFixed(3));
    root.style.setProperty('--dy', (((e.clientY - r.top) / r.height) * 2 - 1).toFixed(3));
  }, { passive: true });
  root.addEventListener('pointerleave', () => { root.style.setProperty('--dx', '0'); root.style.setProperty('--dy', '0'); });
})();
""")

add("aaa-aurora-shader", "Aurora shader de fundo", "background",
    ["aurora", "background", "shader", "gradient", "cinematic", "hero"],
    "Fundo cinematográfico com auroras em camadas, ruído e movimento lento.",
    "Hero de agência, SaaS, evento, produto premium.",
    """
<section class="aaa-aurora"><div class="aaa-aurora__layer a"></div><div class="aaa-aurora__layer b"></div><div class="aaa-aurora__layer c"></div><div class="aaa-aurora__grain"></div><div class="aaa-aurora__content"><span>MOTION SYSTEMS</span><h2>Interfaces com temperatura.</h2></div></section>
""",
    """
.aaa-aurora{position:relative;min-height:68vh;display:grid;place-items:center;overflow:hidden;background:#07080b;color:#fff;isolation:isolate}
.aaa-aurora__layer{position:absolute;width:70vw;aspect-ratio:1;border-radius:45% 55% 60% 40%;filter:blur(70px);opacity:.6;animation:aaa-aurora 18s ease-in-out infinite alternate}
.aaa-aurora__layer.a{background:#1e5cff;left:-15%;top:-20%}.aaa-aurora__layer.b{background:#b23dff;right:-15%;bottom:-20%;animation-delay:-6s}.aaa-aurora__layer.c{background:#38ffd1;left:25%;bottom:-40%;animation-delay:-12s;opacity:.35}
.aaa-aurora__grain{position:absolute;inset:0;opacity:.12;background-image:repeating-radial-gradient(circle at 20% 30%,#fff 0 1px,transparent 1px 4px);mix-blend-mode:overlay}
.aaa-aurora__content{position:relative;z-index:1;text-align:center;padding:24px;max-width:900px}
.aaa-aurora__content span{font:700 11px/1 ui-monospace,monospace;letter-spacing:.32em;color:#c8ff3d}
.aaa-aurora__content h2{margin:20px 0 0;font:800 clamp(46px,8vw,108px)/.9 system-ui,sans-serif;letter-spacing:-.065em}
@keyframes aaa-aurora{to{transform:translate3d(8%,-6%,0) rotate(18deg) scale(1.15)}}
@media (prefers-reduced-motion:reduce){.aaa-aurora__layer{animation:none}}
""")

add("aaa-liquid-metal", "Texto metal líquido", "text",
    ["texto", "metal", "gradient", "hero", "chrome", "liquid"],
    "Headline com gradiente cromado em movimento e brilho especular.",
    "Marca de tecnologia, moda, lançamento.",
    """
<h1 class="aaa-metal"><span>PROTOCOLO</span><em>FUTURO</em></h1>
""",
    """
.aaa-metal{margin:0;padding:6vw 4vw;background:#07080a;text-align:center;font:900 clamp(58px,13vw,180px)/.82 system-ui,sans-serif;letter-spacing:-.075em}
.aaa-metal span,.aaa-metal em{display:block;color:transparent;background:linear-gradient(100deg,#6f7280 8%,#fff 22%,#8a8e9b 37%,#fff 52%,#4b4e59 68%,#e9ebee 82%,#5a5d68 95%);background-size:220% 100%;-webkit-background-clip:text;background-clip:text;animation:aaa-metal 6s linear infinite}
.aaa-metal em{font-style:normal;filter:drop-shadow(0 0 28px #ffffff22)}
@keyframes aaa-metal{to{background-position:220% 0}}
@media (prefers-reduced-motion:reduce){.aaa-metal span,.aaa-metal em{animation:none;background-position:50% 0}}
""")

add("aaa-editorial-split", "Hero editorial assimétrico", "hero",
    ["editorial", "split", "fashion", "hero", "imagem", "revista"],
    "Hero em duas colunas com tipografia editorial, imagem mascarada e entrada em cascata.",
    "Moda, beleza, arquitetura, estúdio criativo.",
    """
<section class="aaa-editorial"><div class="aaa-editorial__copy"><span>ISSUE 04</span><h2>Elegância não pede licença.</h2><p>Direção de arte para marcas que não querem parecer template.</p><a href="#contato">Ver o estúdio ↗</a></div><figure class="aaa-editorial__visual"><div class="aaa-editorial__shape"></div><figcaption>Lisboa · 2026</figcaption></figure></section>
""",
    """
.aaa-editorial{display:grid;grid-template-columns:1.05fr .95fr;min-height:78vh;background:#f0ebe2;color:#15130f;overflow:hidden}
.aaa-editorial__copy{display:flex;flex-direction:column;justify-content:center;padding:clamp(28px,6vw,90px)}
.aaa-editorial__copy span{font:700 11px/1 ui-monospace,monospace;letter-spacing:.28em}
.aaa-editorial__copy h2{max-width:12ch;margin:22px 0;font:500 clamp(40px,5.8vw,86px)/.96 Georgia,serif;letter-spacing:-.055em}
.aaa-editorial__copy p{max-width:38ch;margin:0 0 26px;font:400 16px/1.55 system-ui,sans-serif;color:#5c5549}
.aaa-editorial__copy a{width:max-content;border-bottom:1px solid currentColor;padding-bottom:4px;color:inherit;font:600 14px/1 system-ui,sans-serif;text-decoration:none}
.aaa-editorial__visual{position:relative;min-height:420px;background:#1b1a17;overflow:hidden;clip-path:inset(0 0 0 100%);animation:aaa-wipe 1.1s cubic-bezier(.7,0,.2,1) .15s forwards}
.aaa-editorial__shape{position:absolute;inset:12%;background:radial-gradient(circle at 35% 25%,#e7d7a8,#8b6b3f 42%,#171511 72%);border-radius:48% 52% 44% 56%;transform:scale(1.1) rotate(-8deg)}
.aaa-editorial__visual figcaption{position:absolute;left:18px;bottom:16px;color:#f0ebe2;font:600 11px/1 ui-monospace,monospace;letter-spacing:.16em}
@keyframes aaa-wipe{to{clip-path:inset(0)}}
@media (max-width:760px){.aaa-editorial{grid-template-columns:1fr}.aaa-editorial__visual{min-height:340px}}
@media (prefers-reduced-motion:reduce){.aaa-editorial__visual{clip-path:none;animation:none}}
""")

add("aaa-film-grain", "Camada de filme e grão", "overlay",
    ["grain", "film", "cinematic", "overlay", "textura", "vignette"],
    "Sobreposição de grão, scanlines e vinheta para deixar qualquer seção cinematográfica.",
    "Hero, portfólio, página de marca, vídeo.",
    """
<div class="aaa-film"><div class="aaa-film__scene"><h2>Uma cidade. Mil histórias.</h2></div><div class="aaa-film__grain" aria-hidden="true"></div><div class="aaa-film__vignette" aria-hidden="true"></div></div>
""",
    """
.aaa-film{position:relative;min-height:64vh;overflow:hidden;background:#0a0a09;color:#f1ede4}
.aaa-film__scene{position:relative;min-height:64vh;display:grid;place-items:center;background:radial-gradient(circle at 50% 35%,#5b4c35,#0a0a09 68%)}
.aaa-film__scene h2{max-width:12ch;font:500 clamp(42px,7vw,100px)/.94 Georgia,serif;text-align:center;letter-spacing:-.05em}
.aaa-film__grain{position:absolute;inset:-50%;pointer-events:none;opacity:.18;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='140' height='140'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.8' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='140' height='140' filter='url(%23n)' opacity='.55'/%3E%3C/svg%3E");animation:aaa-grain .35s steps(2) infinite}
.aaa-film__vignette{position:absolute;inset:0;box-shadow:inset 0 0 140px 50px #000;pointer-events:none}
@keyframes aaa-grain{0%{transform:translate(0,0)}50%{transform:translate(-2%,1%)}100%{transform:translate(1%,-1%)}}
@media (prefers-reduced-motion:reduce){.aaa-film__grain{animation:none}}
""")

add("aaa-kinetic-marquee", "Marquee tipográfico gigante", "text",
    ["marquee", "kinetic", "type", "hero", "editorial", "movimento"],
    "Duas faixas tipográficas enormes em direções opostas atrás de um conteúdo central.",
    "Hero de agência, evento, portfólio, campanha.",
    """
<section class="aaa-kinetic"><div class="aaa-kinetic__track a">DESIGN · MOTION · CODE · </div><div class="aaa-kinetic__track b">JHOW STUDIO · 2026 · </div><div class="aaa-kinetic__content"><h2>Ideias em movimento.</h2><a href="#briefing">Começar um projeto ↗</a></div></section>
""",
    """
.aaa-kinetic{position:relative;overflow:hidden;min-height:62vh;display:grid;place-items:center;background:#c8ff3d;color:#0b0b0b}
.aaa-kinetic__track{position:absolute;left:0;width:max-content;white-space:nowrap;font:900 clamp(54px,10vw,150px)/1 system-ui,sans-serif;letter-spacing:-.06em;opacity:.18;animation:aaa-marquee 22s linear infinite}
.aaa-kinetic__track.b{top:52%;opacity:.12;animation-direction:reverse;animation-duration:28s}
.aaa-kinetic__content{position:relative;z-index:1;text-align:center;padding:28px}
.aaa-kinetic__content h2{margin:0 0 22px;font:900 clamp(40px,7vw,96px)/.9 system-ui,sans-serif;letter-spacing:-.065em}
.aaa-kinetic__content a{padding:13px 18px;border:2px solid #0b0b0b;border-radius:999px;background:#0b0b0b;color:#c8ff3d;font:700 14px/1 system-ui,sans-serif;text-decoration:none}
@keyframes aaa-marquee{to{transform:translateX(-50%)}}
@media (prefers-reduced-motion:reduce){.aaa-kinetic__track{animation:none}}
""")

add("aaa-bento-reveal", "Bento grid cinematográfico", "layout",
    ["bento", "grid", "cards", "reveal", "feature", "vendas"],
    "Grade bento com cards de tamanhos diferentes, entrada em cascata e hover de profundidade.",
    "Features de SaaS, landing de produto, dashboard.",
    """
<section class="aaa-bento"><article class="aaa-bento__card big" data-aaa-bento><span>01</span><h3>Visão de produto</h3><p>Uma narrativa que vende antes do preço.</p></article><article class="aaa-bento__card" data-aaa-bento><span>02</span><h3>Motion</h3><p>Direção, não decoração.</p></article><article class="aaa-bento__card" data-aaa-bento><span>03</span><h3>Performance</h3><p>Leve no celular, forte no desktop.</p></article><article class="aaa-bento__card wide" data-aaa-bento><span>04</span><h3>Conversão</h3><p>Hierarquia, prova e um CTA inevitável.</p></article></section>
""",
    """
.aaa-bento{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;padding:20px;background:#090a0d}
.aaa-bento__card{min-height:180px;padding:26px;border:1px solid #ffffff1a;border-radius:22px;background:linear-gradient(145deg,#151821,#0b0d12);color:#f4f0e7;display:flex;flex-direction:column;justify-content:flex-end;opacity:0;transform:translateY(26px);transition:opacity .7s ease,transform .7s cubic-bezier(.2,.8,.2,1),border-color .3s}
.aaa-bento__card.big{grid-row:span 2;min-height:374px;background:linear-gradient(145deg,#1d2a5b,#090a0d)}
.aaa-bento__card.wide{grid-column:span 2}
.aaa-bento__card.is-in{opacity:1;transform:none}
.aaa-bento__card:hover{border-color:#c8ff3d88;transform:translateY(-4px)}
.aaa-bento__card span{font:700 11px/1 ui-monospace,monospace;color:#c8ff3d;letter-spacing:.2em}
.aaa-bento__card h3{margin:12px 0 6px;font:800 clamp(22px,3vw,34px)/1 system-ui,sans-serif;letter-spacing:-.04em}
.aaa-bento__card p{margin:0;color:#bdb8ad;font:400 14px/1.5 system-ui,sans-serif}
@media (max-width:760px){.aaa-bento{grid-template-columns:1fr}.aaa-bento__card.big,.aaa-bento__card.wide{grid-row:auto;grid-column:auto;min-height:180px}}
@media (prefers-reduced-motion:reduce){.aaa-bento__card{opacity:1;transform:none;transition:none}}
""",
    """
(() => {
  const cards = document.querySelectorAll('[data-aaa-bento]');
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) { cards.forEach((c) => c.classList.add('is-in')); return; }
  const io = new IntersectionObserver((entries) => entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); } }), { threshold: .2 });
  cards.forEach((c, i) => { c.style.transitionDelay = (i * 70) + 'ms'; io.observe(c); });
})();
""")

add("aaa-horizontal-story", "Storytelling horizontal sticky", "scroll",
    ["horizontal", "sticky", "story", "scroll", "secoes", "premium"],
    "Painéis horizontais controlados pelo scroll vertical, com progresso e numa experiência de cinema.",
    "Jornada de marca, case, lançamento, página de vendas longa.",
    """
<section class="aaa-horizontal"><div class="aaa-horizontal__viewport"><div class="aaa-horizontal__track"><article><span>01</span><h2>O problema</h2></article><article><span>02</span><h2>A virada</h2></article><article><span>03</span><h2>O sistema</h2></article><article><span>04</span><h2>O resultado</h2></article></div></div></section>
""",
    """
.aaa-horizontal{height:320vh;background:#0a0b0e;color:#f4f0e7}
.aaa-horizontal__viewport{position:sticky;top:0;height:100vh;overflow:hidden;display:flex;align-items:center}
.aaa-horizontal__track{display:flex;gap:22px;padding:0 8vw;will-change:transform}
.aaa-horizontal__track article{flex:0 0 min(62vw,680px);min-height:58vh;padding:42px;border:1px solid #ffffff1a;border-radius:28px;background:linear-gradient(145deg,#171b24,#0c0e13);display:flex;flex-direction:column;justify-content:space-between}
.aaa-horizontal__track article:nth-child(2){background:linear-gradient(145deg,#1c2b18,#0c0e13)}
.aaa-horizontal__track article:nth-child(3){background:linear-gradient(145deg,#2b1c2e,#0c0e13)}
.aaa-horizontal__track span{font:700 12px/1 ui-monospace,monospace;color:#c8ff3d;letter-spacing:.22em}
.aaa-horizontal__track h2{margin:0;font:800 clamp(42px,7vw,96px)/.92 system-ui,sans-serif;letter-spacing:-.06em}
@media (max-width:760px){.aaa-horizontal{height:auto}.aaa-horizontal__viewport{position:relative;height:auto;overflow:visible}.aaa-horizontal__track{flex-direction:column;padding:20px}.aaa-horizontal__track article{flex:auto;min-height:42vh}}
@media (prefers-reduced-motion:reduce){.aaa-horizontal{height:auto}.aaa-horizontal__viewport{position:relative;height:auto}.aaa-horizontal__track{flex-direction:column;padding:20px}}
""",
    """
(() => {
  const root = document.querySelector('.aaa-horizontal');
  if (!root || matchMedia('(prefers-reduced-motion: reduce)').matches || innerWidth < 760) return;
  const track = root.querySelector('.aaa-horizontal__track');
  const update = () => {
    const r = root.getBoundingClientRect();
    const progress = Math.min(1, Math.max(0, -r.top / (root.offsetHeight - innerHeight)));
    track.style.transform = `translateX(${-progress * (track.scrollWidth - innerWidth + innerWidth * .16)}px)`;
  };
  addEventListener('scroll', update, { passive: true }); update();
})();
""")

add("aaa-image-mask", "Imagem com máscara editorial", "image",
    ["imagem", "mask", "clip", "editorial", "reveal", "portfolio"],
    "Imagem revelada por uma máscara diagonal, com escala lenta e legenda sobreposta.",
    "Portfólio, moda, arquitetura, estudo de caso.",
    """
<figure class="aaa-mask" data-aaa-mask><div class="aaa-mask__img" role="img" aria-label="Composição abstrata"></div><figcaption><span>PROJETO 01</span><strong>Atlas / Identidade</strong></figcaption></figure>
""",
    """
.aaa-mask{position:relative;margin:0;max-width:960px;aspect-ratio:16/10;overflow:hidden;background:#111;clip-path:inset(0 100% 0 0);transition:clip-path 1.15s cubic-bezier(.7,0,.2,1)}
.aaa-mask.is-in{clip-path:inset(0)}
.aaa-mask__img{position:absolute;inset:0;background:radial-gradient(circle at 30% 25%,#f5e7c8,#a4783f 32%,#1d1a15 70%);transform:scale(1.14);transition:transform 1.6s cubic-bezier(.2,.8,.2,1)}
.aaa-mask.is-in .aaa-mask__img{transform:scale(1)}
.aaa-mask figcaption{position:absolute;left:24px;right:24px;bottom:22px;display:flex;justify-content:space-between;align-items:end;color:#f7f2e8;text-shadow:0 2px 18px #000}
.aaa-mask figcaption span{font:700 10px/1 ui-monospace,monospace;letter-spacing:.2em}
.aaa-mask figcaption strong{font:700 clamp(18px,3vw,30px)/1 system-ui,sans-serif}
@media (prefers-reduced-motion:reduce){.aaa-mask{clip-path:none}.aaa-mask__img{transform:none;transition:none}}
""",
    """
(() => {
  const el = document.querySelector('[data-aaa-mask]');
  if (!el) return;
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) { el.classList.add('is-in'); return; }
  const io = new IntersectionObserver((entries) => entries.forEach((e) => { if (e.isIntersecting) { el.classList.add('is-in'); io.unobserve(el); } }), { threshold: .3 });
  io.observe(el);
})();
""")

add("aaa-cursor-blend", "Cursor com blend cinematográfico", "interaction",
    ["cursor", "blend", "mix", "interaction", "hero", "agency"],
    "Um círculo de luz com mix-blend-mode segue o cursor e reage a links.",
    "Agência, portfólio, site experimental.",
    """
<main class="aaa-blend"><div class="aaa-blend__dot" aria-hidden="true"></div><h2>Não é um site. É uma <em>presença</em>.</h2><a href="#contato">Falar com o estúdio</a></main>
""",
    """
.aaa-blend{position:relative;min-height:66vh;display:grid;place-content:center;gap:20px;text-align:center;padding:40px;background:#050506;color:#f2eee5;overflow:hidden;cursor:none}
.aaa-blend__dot{position:fixed;left:0;top:0;width:150px;height:150px;border-radius:50%;background:#c8ff3d;mix-blend-mode:difference;pointer-events:none;transform:translate(-50%,-50%);transition:width .25s,height .25s;z-index:5}
.aaa-blend h2{position:relative;max-width:12ch;margin:0 auto;font:800 clamp(44px,8vw,104px)/.9 system-ui,sans-serif;letter-spacing:-.065em;z-index:1}
.aaa-blend h2 em{font-style:normal;color:#c8ff3d;mix-blend-mode:difference}
.aaa-blend a{position:relative;z-index:1;justify-self:center;color:#f2eee5;font:600 14px/1 system-ui,sans-serif;text-decoration:underline;text-underline-offset:6px}
@media (pointer:coarse){.aaa-blend{cursor:auto}.aaa-blend__dot{display:none}}
@media (prefers-reduced-motion:reduce){.aaa-blend__dot{display:none}}
""",
    """
(() => {
  const root = document.querySelector('.aaa-blend'), dot = root && root.querySelector('.aaa-blend__dot');
  if (!root || !dot || matchMedia('(prefers-reduced-motion: reduce)').matches || matchMedia('(pointer: coarse)').matches) return;
  root.addEventListener('pointermove', (e) => { dot.style.left = e.clientX + 'px'; dot.style.top = e.clientY + 'px'; });
  root.querySelectorAll('a,h2').forEach((el) => { el.addEventListener('pointerenter', () => { dot.style.width = '260px'; dot.style.height = '260px'; }); el.addEventListener('pointerleave', () => { dot.style.width = '150px'; dot.style.height = '150px'; }); });
})();
""")

add("aaa-testimonial-carousel", "Carrossel 3D de depoimentos", "social",
    ["depoimentos", "carousel", "3d", "social proof", "cards"],
    "Cartões de depoimento em perspectiva com navegação e rotação automática.",
    "Prova social, vendas, SaaS, mentoria.",
    """
<section class="aaa-testi"><div class="aaa-testi__stage" data-aaa-testi><article class="aaa-testi__card"><p>“Parece que o site foi feito por um estúdio.”</p><b>Marina · Fundadora</b></article><article class="aaa-testi__card"><p>“A página vendeu antes do pitch.”</p><b>Rafael · Consultor</b></article><article class="aaa-testi__card"><p>“O detalhe que faltava no nosso lançamento.”</p><b>Bia · Criadora</b></article></div><button data-aaa-next>Próximo</button></section>
""",
    """
.aaa-testi{min-height:62vh;display:grid;place-items:center;gap:26px;padding:40px 20px;background:#0b0c10;color:#f4f0e7;perspective:1100px}
.aaa-testi__stage{position:relative;width:min(420px,82vw);height:280px;transform-style:preserve-3d}
.aaa-testi__card{position:absolute;inset:0;padding:32px;border:1px solid #ffffff1f;border-radius:24px;background:linear-gradient(150deg,#1a1e28,#0b0c10);box-shadow:0 30px 70px #0008;backface-visibility:hidden;transition:transform .7s cubic-bezier(.2,.8,.2,1),opacity .7s;display:flex;flex-direction:column;justify-content:space-between}
.aaa-testi__card p{margin:0;font:500 clamp(21px,3vw,28px)/1.3 Georgia,serif;letter-spacing:-.02em}
.aaa-testi__card b{font:700 12px/1 system-ui,sans-serif;color:#c8ff3d}
.aaa-testi button{border:1px solid #ffffff33;border-radius:999px;background:transparent;color:#f4f0e7;padding:11px 16px;font:600 13px/1 system-ui,sans-serif;cursor:pointer}
@media (prefers-reduced-motion:reduce){.aaa-testi__card{transition:none}}
""",
    """
(() => {
  const stage = document.querySelector('[data-aaa-testi]');
  if (!stage) return;
  const cards = [...stage.children]; let i = 0;
  const place = () => cards.forEach((c, n) => { const d = (n - i + cards.length) % cards.length; const x = d === 0 ? 0 : d === 1 ? 150 : -150; const z = d === 0 ? 0 : -160; const r = d === 0 ? 0 : d === 1 ? 18 : -18; c.style.transform = `translateX(${x}px) translateZ(${z}px) rotateY(${r}deg)`; c.style.opacity = d > 1 ? .2 : 1; c.style.zIndex = d === 0 ? 3 : 1; });
  place();
  document.querySelector('[data-aaa-next]')?.addEventListener('click', () => { i = (i + 1) % cards.length; place(); });
})();
""")

add("aaa-scroll-progress", "Progresso de leitura cinematográfico", "navigation",
    ["progress", "scroll", "nav", "reading", "sticky"],
    "Barra superior que mostra o progresso exato da página e reage à seção atual.",
    "Páginas de vendas longas, artigos, documentação.",
    """
<div class="aaa-progress"><i data-aaa-progress></i></div><header class="aaa-progress__nav"><b>JHOW</b><span>Manifesto</span></header>
""",
    """
.aaa-progress{position:fixed;left:0;top:0;width:100%;height:3px;background:#ffffff1a;z-index:60}.aaa-progress i{display:block;width:0;height:100%;background:#c8ff3d;box-shadow:0 0 16px #c8ff3d}
.aaa-progress__nav{position:fixed;left:50%;top:14px;translate:-50% 0;display:flex;gap:20px;align-items:center;padding:9px 16px;border:1px solid #ffffff24;border-radius:999px;background:#0b0c10cc;color:#f4f0e7;backdrop-filter:blur(14px);z-index:59;font:700 12px/1 system-ui,sans-serif}
.aaa-progress__nav span{color:#a7a297;font-weight:500}
@media (prefers-reduced-motion:reduce){.aaa-progress i{transition:none}}
""",
    """
(() => {
  const bar = document.querySelector('[data-aaa-progress]');
  if (!bar) return;
  const paint = () => { const max = document.documentElement.scrollHeight - innerHeight; bar.style.width = (max > 0 ? (scrollY / max) * 100 : 0) + '%'; };
  addEventListener('scroll', paint, { passive: true }); paint();
})();
""")

add("aaa-video-hero", "Hero com vídeo cinematográfico", "hero",
    ["video", "hero", "cinematic", "background", "overlay", "premium"],
    "Vídeo de fundo com overlay, tipografia grande e CTA; inclui poster e fallback de gradiente.",
    "Lançamento, evento, produto físico, agência.",
    """
<section class="aaa-video"><video autoplay muted loop playsinline poster="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='1600' height='900'%3E%3Crect width='1600' height='900' fill='%23101420'/%3E%3C/svg%3E"><source src="SEU-VIDEO.mp4" type="video/mp4"></video><div class="aaa-video__shade"></div><div class="aaa-video__copy"><span>FILM / 2026</span><h2>O próximo capítulo começa aqui.</h2><a href="#convite">Assistir ao manifesto ↗</a></div></section>
""",
    """
.aaa-video{position:relative;min-height:76vh;display:grid;align-items:end;overflow:hidden;background:#101420;color:#f6f1e7}
.aaa-video video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:.78}
.aaa-video__shade{position:absolute;inset:0;background:linear-gradient(180deg,#0000 20%,#0009 100%),radial-gradient(circle at 50% 20%,#0000,#0007)}
.aaa-video__copy{position:relative;z-index:1;padding:clamp(28px,6vw,80px);max-width:1000px}
.aaa-video__copy span{font:700 11px/1 ui-monospace,monospace;letter-spacing:.3em;color:#c8ff3d}
.aaa-video__copy h2{max-width:11ch;margin:18px 0 22px;font:800 clamp(44px,8vw,110px)/.9 system-ui,sans-serif;letter-spacing:-.07em}
.aaa-video__copy a{color:#f6f1e7;font:600 14px/1 system-ui,sans-serif;text-decoration:underline;text-underline-offset:6px}
@media (prefers-reduced-motion:reduce){.aaa-video video{display:none}.aaa-video{background:linear-gradient(145deg,#1b2333,#080a0f)}}
""")

add("aaa-pricing-toggle", "Pricing toggle com troca de plano", "sales",
    ["pricing", "toggle", "mensal", "anual", "vendas", "saas"],
    "Alternância mensal/anual com preço animado, selo de economia e card destacado.",
    "SaaS, mentoria, assinatura, página de planos.",
    """
<section class="aaa-toggle"><div class="aaa-toggle__head"><h2>Um plano para cada ambição.</h2><div class="aaa-toggle__switch" role="group" aria-label="Periodicidade"><button class="is-on" data-aaa-period="month">Mensal</button><button data-aaa-period="year">Anual <em>-20%</em></button></div></div><div class="aaa-toggle__card"><span>PRO</span><strong data-aaa-price>R$ 97</strong><small data-aaa-note>/mês</small><ul><li>Páginas ilimitadas</li><li>Biblioteca AAA</li><li>Suporte</li></ul><a href="#assinar">Começar agora</a></div></section>
""",
    """
.aaa-toggle{padding:56px 20px;background:#f4eee3;color:#0b0b0b;text-align:center}
.aaa-toggle__head h2{margin:0 0 22px;font:800 clamp(34px,5vw,64px)/1 system-ui,sans-serif;letter-spacing:-.055em}
.aaa-toggle__switch{display:inline-flex;padding:4px;border:2px solid #0b0b0b;border-radius:999px;background:#fff;gap:2px}
.aaa-toggle__switch button{border:0;border-radius:999px;padding:9px 16px;background:transparent;font:700 13px/1 system-ui,sans-serif;cursor:pointer}
.aaa-toggle__switch button.is-on{background:#0b0b0b;color:#c8ff3d}
.aaa-toggle__switch em{font-style:normal;color:#6d5cff;font-size:10px}
.aaa-toggle__card{max-width:360px;margin:26px auto 0;padding:30px;border:2px solid #0b0b0b;border-radius:22px;background:#fff;text-align:left;box-shadow:8px 8px 0 #0b0b0b}
.aaa-toggle__card span{font:800 11px/1 ui-monospace,monospace;letter-spacing:.18em;color:#6d5cff}
.aaa-toggle__card strong{display:block;margin:16px 0 2px;font:800 54px/1 system-ui,sans-serif;letter-spacing:-.06em;transition:transform .3s}
.aaa-toggle__card small{color:#5b554b;font:500 13px/1 system-ui,sans-serif}
.aaa-toggle__card ul{margin:18px 0 22px;padding:0;list-style:none;font:400 14px/1.9 system-ui,sans-serif;color:#5b554b}
.aaa-toggle__card li::before{content:"✓";color:#0b0b0b;margin-right:8px}
.aaa-toggle__card a{display:block;padding:13px;border-radius:10px;background:#c8ff3d;color:#0b0b0b;text-align:center;text-decoration:none;font:800 14px/1 system-ui,sans-serif}
""",
    """
(() => {
  const price = document.querySelector('[data-aaa-price]'), note = document.querySelector('[data-aaa-note]');
  if (!price) return;
  const plans = { month: ['R$ 97', '/mês'], year: ['R$ 77', '/mês · cobrado anual'] };
  document.querySelectorAll('[data-aaa-period]').forEach((btn) => btn.addEventListener('click', () => {
    document.querySelectorAll('[data-aaa-period]').forEach((b) => b.classList.toggle('is-on', b === btn));
    const [value, suffix] = plans[btn.dataset.aaaPeriod] || plans.month;
    price.textContent = value; if (note) note.textContent = suffix;
  }));
})();
""")

add("aaa-hotspots", "Produto com hotspots", "product",
    ["produto", "hotspot", "interativo", "ecommerce", "detalhes"],
    "Imagem de produto com pontos interativos que explicam detalhes ao clicar.",
    "E-commerce, produto físico, landing de hardware.",
    """
<div class="aaa-hot"><div class="aaa-hot__visual"><div class="aaa-hot__object"></div><button class="aaa-hot__point" style="left:30%;top:32%" data-aaa-point="Cabo em tecido" aria-label="Detalhe 1">+</button><button class="aaa-hot__point" style="left:68%;top:58%" data-aaa-point="Acabamento fosco" aria-label="Detalhe 2">+</button><div class="aaa-hot__tip" data-aaa-tip>Clique em um ponto</div></div></div>
""",
    """
.aaa-hot{padding:32px;background:#0b0c10;color:#f4f0e7}
.aaa-hot__visual{position:relative;aspect-ratio:16/10;max-width:900px;margin:auto;border-radius:26px;overflow:hidden;background:radial-gradient(circle at 50% 45%,#343746,#0b0c10 70%)}
.aaa-hot__object{position:absolute;left:28%;top:20%;width:44%;height:60%;border-radius:40% 60% 48% 52%/55% 45% 55% 45%;background:linear-gradient(150deg,#d8d4c7,#6f7280 55%,#17191f);box-shadow:0 30px 80px #000a}
.aaa-hot__point{position:absolute;width:34px;height:34px;border-radius:50%;border:1px solid #ffffff55;background:#c8ff3d;color:#0b0b0b;font:800 18px/1 system-ui;cursor:pointer;transform:translate(-50%,-50%);box-shadow:0 0 0 8px #c8ff3d22}
.aaa-hot__tip{position:absolute;left:24px;bottom:22px;padding:10px 14px;border-radius:10px;background:#0b0b0bcc;border:1px solid #ffffff24;font:600 13px/1 system-ui;backdrop-filter:blur(8px)}
@media (prefers-reduced-motion:reduce){.aaa-hot__point{transition:none}}
""",
    """
(() => {
  const tip = document.querySelector('[data-aaa-tip]');
  document.querySelectorAll('[data-aaa-point]').forEach((b) => b.addEventListener('click', () => { if (tip) tip.textContent = b.dataset.aaaPoint || ''; }));
})();
""")

add("aaa-diagonal-sections", "Transição diagonal entre seções", "transitions",
    ["diagonal", "secoes", "transicao", "layout", "editorial"],
    "Seções cortadas em diagonal com conteúdo revelado e transição de cor.",
    "Landing editorial, agência, portfólio.",
    """
<section class="aaa-diag a"><div><span>01</span><h2>Estratégia antes do pixel.</h2></div></section><section class="aaa-diag b"><div><span>02</span><h2>Direção que se sente.</h2></div></section>
""",
    """
.aaa-diag{position:relative;min-height:58vh;display:grid;place-items:center;padding:60px 24px;color:#f4f0e7;overflow:hidden}
.aaa-diag.a{background:#10141d;clip-path:polygon(0 0,100% 0,100% 88%,0 100%)}
.aaa-diag.b{margin-top:-7vh;background:#c8ff3d;color:#0b0b0b;clip-path:polygon(0 12%,100% 0,100% 100%,0 100%)}
.aaa-diag div{max-width:820px;text-align:center}
.aaa-diag span{font:700 11px/1 ui-monospace,monospace;letter-spacing:.26em;opacity:.6}
.aaa-diag h2{margin:18px 0 0;font:800 clamp(38px,6vw,82px)/.95 system-ui,sans-serif;letter-spacing:-.06em}
@media (prefers-reduced-motion:reduce){.aaa-diag.a,.aaa-diag.b{clip-path:none;margin-top:0}}
""")

add("aaa-mesh-gradient", "Mesh gradient animado", "background",
    ["mesh", "gradient", "background", "blobs", "hero", "vibrante"],
    "Fundo mesh com blobs coloridos que se movem lentamente e reagem ao ponteiro.",
    "Hero vibrante, produto criativo, evento.",
    """
<div class="aaa-mesh" data-aaa-mesh><div class="aaa-mesh__b b1"></div><div class="aaa-mesh__b b2"></div><div class="aaa-mesh__b b3"></div><div class="aaa-mesh__b b4"></div><div class="aaa-mesh__copy"><span>JHOW / MOTION</span><h2>Cor com intenção.</h2></div></div>
""",
    """
.aaa-mesh{--mx:0;--my:0;position:relative;min-height:66vh;display:grid;place-items:center;overflow:hidden;background:#0d0b12;color:#fff;isolation:isolate}
.aaa-mesh__b{position:absolute;width:52vw;aspect-ratio:1;border-radius:50%;filter:blur(64px);mix-blend-mode:screen;opacity:.65;transform:translate(calc(var(--mx) * 20px),calc(var(--my) * 20px));transition:transform .3s ease-out}
.aaa-mesh__b.b1{background:#ff4f8b;left:-12%;top:-18%;animation:aaa-mesh 14s ease-in-out infinite alternate}
.aaa-mesh__b.b2{background:#5b4dff;right:-16%;top:-10%;animation:aaa-mesh 18s ease-in-out -4s infinite alternate-reverse}
.aaa-mesh__b.b3{background:#2fffd0;left:16%;bottom:-30%;animation:aaa-mesh 16s ease-in-out -8s infinite alternate}
.aaa-mesh__b.b4{background:#ffb84f;right:8%;bottom:-26%;animation:aaa-mesh 20s ease-in-out -2s infinite alternate-reverse}
.aaa-mesh__copy{position:relative;text-align:center;z-index:1;padding:20px}
.aaa-mesh__copy span{font:700 11px/1 ui-monospace,monospace;letter-spacing:.3em;color:#c8ff3d}
.aaa-mesh__copy h2{margin:16px 0 0;font:800 clamp(48px,9vw,120px)/.86 system-ui,sans-serif;letter-spacing:-.075em}
@keyframes aaa-mesh{to{transform:translate(6%,-7%) scale(1.14)}}
@media (prefers-reduced-motion:reduce){.aaa-mesh__b{animation:none;transform:none}}
""",
    """
(() => {
  const root = document.querySelector('[data-aaa-mesh]');
  if (!root || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  root.addEventListener('pointermove', (e) => { const r = root.getBoundingClientRect(); root.style.setProperty('--mx', (((e.clientX - r.left) / r.width) * 2 - 1).toFixed(3)); root.style.setProperty('--my', (((e.clientY - r.top) / r.height) * 2 - 1).toFixed(3)); }, { passive: true });
})();
""")

add("aaa-portfolio-hover", "Lista de portfólio com preview", "interaction",
    ["portfolio", "hover", "preview", "lista", "agencia", "cursor"],
    "Lista editorial em que cada projeto revela uma imagem de preview que segue o cursor.",
    "Portfólio, estúdio, agência, seleção de trabalhos.",
    """
<section class="aaa-portfolio"><span>SELECTED WORK / 2026</span><ul data-aaa-portfolio><li data-aaa-preview="radial-gradient(circle at 30% 30%,#f1d4a7,#7d4e2c 55%,#1a1410)"><a href="#1">Atlas Studio <b>Brand / Web</b></a></li><li data-aaa-preview="radial-gradient(circle at 65% 30%,#9cc7ff,#3c4c9a 50%,#0d1020)"><a href="#2">Nocturne <b>3D / Film</b></a></li><li data-aaa-preview="radial-gradient(circle at 40% 60%,#c8ff3d,#4d6b1f 55%,#10130a)"><a href="#3">Field Notes <b>Editorial</b></a></li></ul><div class="aaa-portfolio__preview" data-aaa-preview-box aria-hidden="true"></div></section>
""",
    """
.aaa-portfolio{position:relative;padding:60px clamp(20px,6vw,90px);background:#f1ece2;color:#111;overflow:hidden}
.aaa-portfolio>span{font:700 10px/1 ui-monospace,monospace;letter-spacing:.28em;color:#5d574d}
.aaa-portfolio ul{margin:30px 0 0;padding:0;list-style:none;border-top:1px solid #1113}
.aaa-portfolio li{border-bottom:1px solid #1113}
.aaa-portfolio a{display:flex;justify-content:space-between;gap:20px;padding:24px 0;color:inherit;text-decoration:none;font:500 clamp(28px,5vw,58px)/1 Georgia,serif;letter-spacing:-.04em;transition:transform .3s,opacity .3s}
.aaa-portfolio li:hover a{transform:translateX(10px);opacity:.7}
.aaa-portfolio b{font:600 11px/1 system-ui,sans-serif;letter-spacing:.12em;color:#5d574d;align-self:center;white-space:nowrap}
.aaa-portfolio__preview{position:fixed;left:0;top:0;width:240px;height:300px;border-radius:16px;pointer-events:none;opacity:0;transform:translate(-50%,-50%) scale(.9) rotate(-4deg);transition:opacity .25s,transform .25s;z-index:20;background:#222;box-shadow:0 30px 60px #0005;overflow:hidden}
.aaa-portfolio__preview.is-on{opacity:1;transform:translate(-50%,-50%) scale(1) rotate(-4deg)}
@media (hover:none){.aaa-portfolio__preview{display:none}}
@media (prefers-reduced-motion:reduce){.aaa-portfolio a{transition:none}}
""",
    """
(() => {
  const list = document.querySelector('[data-aaa-portfolio]'), box = document.querySelector('[data-aaa-preview-box]');
  if (!list || !box || matchMedia('(pointer: coarse)').matches) return;
  list.querySelectorAll('[data-aaa-preview]').forEach((item) => {
    item.addEventListener('pointerenter', () => { box.style.background = item.dataset.aaaPreview || '#222'; box.classList.add('is-on'); });
    item.addEventListener('pointerleave', () => box.classList.remove('is-on'));
    item.addEventListener('pointermove', (e) => { box.style.left = e.clientX + 'px'; box.style.top = e.clientY + 'px'; });
  });
})();
""")

add("aaa-canvas-wave", "Canvas de onda generativa", "canvas",
    ["canvas", "onda", "generative", "background", "hero", "particulas"],
    "Canvas leve com ondas generativas em movimento contínuo, bom para fundo de hero.",
    "Hero tech, produto, evento, site experimental.",
    """
<canvas class="aaa-wave" aria-label="Fundo generativo animado"></canvas>
""",
    """
.aaa-wave{display:block;width:100%;height:58vh;background:#07080b}
""",
    """
(() => {
  const canvas = document.querySelector('canvas.aaa-wave');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  let raf = 0, t = 0;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const draw = () => {
    const dpr = Math.min(devicePixelRatio || 1, 2);
    canvas.width = canvas.clientWidth * dpr; canvas.height = canvas.clientHeight * dpr;
    ctx.scale(dpr, dpr); ctx.clearRect(0,0,canvas.clientWidth,canvas.clientHeight);
    for (let line = 0; line < 26; line++) {
      ctx.beginPath();
      for (let x = 0; x <= canvas.clientWidth; x += 8) {
        const y = canvas.clientHeight * .5 + Math.sin(x * .008 + t + line * .18) * (30 + line * 2) + Math.cos(x * .003 - t * .7) * 24;
        x === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
      }
      ctx.strokeStyle = `hsla(${100 + line * 8}, 90%, 60%, ${.06 + line * .004})`;
      ctx.lineWidth = 1; ctx.stroke();
    }
    if (!reduce) { t += .008; raf = requestAnimationFrame(draw); }
  };
  draw();
  addEventListener('resize', () => { if (!reduce) { cancelAnimationFrame(raf); t = 0; draw(); } }, { passive: true });
})();
""")

add("aaa-page-reveal", "Reveal de página com painéis", "transitions",
    ["transition", "reveal", "panels", "page", "cinematic"],
    "Entrada de página com painéis verticais que abrem como cortinas.",
    "Abertura de site, link entre páginas, apresentação.",
    """
<div class="aaa-reveal" data-aaa-reveal><i style="--i:0"></i><i style="--i:1"></i><i style="--i:2"></i><i style="--i:3"></i><i style="--i:4"></i><div class="aaa-reveal__content"><span>JHOW / STUDIO</span><h2>Bem-vindo ao próximo nível.</h2></div></div>
""",
    """
.aaa-reveal{position:relative;min-height:72vh;display:grid;place-items:center;overflow:hidden;background:#0b0c10;color:#f4f0e7}
.aaa-reveal i{position:absolute;top:0;bottom:0;width:20.2%;background:#141821;transform:translateY(0);animation:aaa-panel 1.2s cubic-bezier(.76,0,.24,1) forwards;animation-delay:calc(var(--i) * 90ms)}
.aaa-reveal i:nth-child(odd){background:#1b202b}
.aaa-reveal__content{position:relative;z-index:2;text-align:center;padding:24px}
.aaa-reveal__content span{font:700 11px/1 ui-monospace,monospace;letter-spacing:.3em;color:#c8ff3d}
.aaa-reveal__content h2{margin:18px 0 0;font:800 clamp(42px,8vw,104px)/.9 system-ui,sans-serif;letter-spacing:-.07em}
@keyframes aaa-panel{to{transform:translateY(-100%)}}
@media (prefers-reduced-motion:reduce){.aaa-reveal i{display:none}}
""")

data = json.loads(PATH.read_text(encoding="utf-8"))
existing = {e["id"] for e in data["effects"]}
for effect in E:
    if effect["id"] in existing:
        continue
    data["effects"].append(effect)
data["version"] = "2.0.0"
data["aaa_count"] = sum(1 for e in data["effects"] if e.get("tier") == "AAA")
data["references"] = [
    {"title": "GetLayers AI", "url": "https://www.getlayers.ai/", "note": "direção cinematográfica e composições 3D"},
    {"title": "MotionSites", "url": "https://motionsites.ai/", "note": "sites 3D, motion e landing pages"},
    {"title": "24fps", "url": "https://24fps.dev/explore?tool=html%2Fjs", "note": "motion graphics"},
]
PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"added {len(E)}; total {len(data['effects'])}; AAA {data['aaa_count']}")
