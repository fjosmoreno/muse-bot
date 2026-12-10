import json
from pathlib import Path

EFFECTS = []

def add(id, name, category, tags, description, best_for, html, css, js, refs):
    EFFECTS.append({
        "id": id, "name": name, "category": category, "tags": tags,
        "description": description, "best_for": best_for,
        "html": html.strip(), "css": css.strip(), "js": js.strip(),
        "source": refs,
        "license": "Implementação original JHOW. Não copie vídeos, imagens ou código de terceiros; créditos em source.",
    })

add("hero-aurora-tilt", "Hero aurora com tilt 3D", "hero",
    ["hero", "3d", "tilt", "aurora", "landing", "vendas"],
    "Hero de vendas com brilho aurora, conteúdo em camadas e inclinação suave que segue o ponteiro.",
    "Topo de landing page, produto SaaS, lançamento.",
    """
<section class="jhow-hero" data-jhow-tilt>
  <div class="jhow-hero__aurora" aria-hidden="true"></div>
  <div class="jhow-hero__inner">
    <span class="jhow-hero__kicker">NOVO · ACESSO IMEDIATO</span>
    <h1>Transforme atenção em <em>receita</em>.</h1>
    <p>Uma oferta clara, uma página rápida e um caminho direto para o sim.</p>
    <a class="jhow-hero__cta" href="#oferta">Quero começar agora <span aria-hidden="true">→</span></a>
  </div>
  <div class="jhow-hero__orb" data-jhow-depth="0.18" aria-hidden="true">
    <div class="jhow-hero__orb-core"></div>
  </div>
</section>
""",
    """
.jhow-hero{--rx:0deg;--ry:0deg;position:relative;isolation:isolate;overflow:hidden;min-height:78vh;display:grid;place-items:center;padding:clamp(56px,9vw,120px) 24px;background:#0b0b0b;color:#f7f3e8;perspective:1000px}
.jhow-hero__aurora{position:absolute;inset:-30%;z-index:-1;background:conic-gradient(from 180deg at 50% 50%,#c8ff3d,#6d5cff,#ff5c8a,#c8ff3d);filter:blur(90px);opacity:.42;animation:jhow-aurora 14s linear infinite}
.jhow-hero__inner{max-width:760px;text-align:left;transform:rotateX(var(--rx)) rotateY(var(--ry));transform-style:preserve-3d;transition:transform .25s ease-out;will-change:transform}
.jhow-hero__kicker{display:inline-block;padding:8px 12px;border:1px solid #ffffff33;border-radius:999px;font:600 12px/1.2 system-ui,sans-serif;letter-spacing:.12em;color:#c8ff3d}
.jhow-hero h1{margin:20px 0 14px;font:800 clamp(42px,8vw,92px)/.95 system-ui,sans-serif;letter-spacing:-.055em}
.jhow-hero h1 em{font-style:normal;color:#c8ff3d}
.jhow-hero p{max-width:520px;margin:0 0 28px;color:#cfcabf;font:400 clamp(16px,2vw,19px)/1.55 system-ui,sans-serif}
.jhow-hero__cta{display:inline-flex;align-items:center;gap:10px;padding:15px 22px;border:2px solid #c8ff3d;border-radius:12px;background:#c8ff3d;color:#0b0b0b;font:700 15px/1 system-ui,sans-serif;text-decoration:none;box-shadow:6px 6px 0 #f7f3e8}
.jhow-hero__cta:hover{transform:translate(2px,2px);box-shadow:4px 4px 0 #f7f3e8}
.jhow-hero__orb{position:absolute;right:clamp(-80px,2vw,40px);bottom:-80px;width:min(42vw,440px);aspect-ratio:1;transform:translate3d(calc(var(--ry) * 10),calc(var(--rx) * -10),0);transition:transform .25s ease-out}
.jhow-hero__orb-core{width:100%;height:100%;border-radius:50%;background:radial-gradient(circle at 35% 30%,#fff,#c8ff3d 24%,#5b48ff 58%,#0b0b0b 78%);box-shadow:0 0 90px #c8ff3d66;opacity:.9}
@keyframes jhow-aurora{to{transform:rotate(1turn)}}
@media (prefers-reduced-motion:reduce){.jhow-hero__aurora{animation:none}.jhow-hero__inner,.jhow-hero__orb{transform:none!important;transition:none}}
@media (max-width:720px){.jhow-hero__orb{opacity:.45;right:-130px;bottom:-100px}.jhow-hero__inner{text-align:center}.jhow-hero p{margin-inline:auto}}
""",
    """
(() => {
  const root = document.querySelector('[data-jhow-tilt]');
  if (!root || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const inner = root.querySelector('.jhow-hero__inner');
  let raf = 0;
  const set = (x, y) => { raf = 0; root.style.setProperty('--ry', (x * 8).toFixed(2) + 'deg'); root.style.setProperty('--rx', (-y * 8).toFixed(2) + 'deg'); };
  root.addEventListener('pointermove', (e) => {
    const r = root.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width * 2 - 1;
    const y = (e.clientY - r.top) / r.height * 2 - 1;
    if (!raf) raf = requestAnimationFrame(() => set(x, y));
  }, { passive: true });
  root.addEventListener('pointerleave', () => { root.style.setProperty('--rx', '0deg'); root.style.setProperty('--ry', '0deg'); });
})();
""",
    [{"title": "24fps · UI motion & transitions", "url": "https://24fps.dev/explore?cat=ui-motion", "note": "referência de categoria; implementação original"},
     {"title": "24fps · Product promos", "url": "https://24fps.dev/explore?cat=product-promo", "note": "referência de categoria"}]),

add("kinetic-mask-headline", "Headline cinética com máscara", "text",
    ["texto", "kinetic", "reveal", "headline", "hero", "vendas"],
    "Divide a headline em palavras e revela cada uma com máscara e subida suave.",
    "H1 de landing page, abertura de seção, manifesto de marca.",
    """
<h2 class="jhow-kinetic" data-jhow-kinetic>
  Você não precisa de mais conteúdo. Precisa da mensagem certa.
</h2>
""",
    """
.jhow-kinetic{max-width:980px;margin:0;font:800 clamp(36px,6.2vw,82px)/1.02 system-ui,sans-serif;letter-spacing:-.055em;color:#111}
.jhow-kinetic .jhow-kinetic__line{display:block;overflow:hidden;padding-bottom:.08em}
.jhow-kinetic .jhow-kinetic__word{display:inline-block;transform:translateY(115%);opacity:0;transition:transform .8s cubic-bezier(.2,.8,.2,1),opacity .5s ease}
.jhow-kinetic.is-in .jhow-kinetic__word{transform:translateY(0);opacity:1;transition-delay:calc(var(--i) * 55ms)}
.jhow-kinetic em{font-style:normal;color:#6d5cff}
@media (prefers-reduced-motion:reduce){.jhow-kinetic .jhow-kinetic__word{transform:none;opacity:1;transition:none}}
""",
    """
(() => {
  const headings = document.querySelectorAll('[data-jhow-kinetic]');
  headings.forEach((h) => {
    const words = h.textContent.trim().split(/\\s+/);
    h.textContent = '';
    let line = document.createElement('span'); line.className = 'jhow-kinetic__line';
    words.forEach((word, i) => {
      if (i > 0) { line.append(' '); }
      const span = document.createElement('span'); span.className = 'jhow-kinetic__word';
      span.style.setProperty('--i', String(i)); span.textContent = word;
      line.append(span);
      if ((i + 1) % 5 === 0 && i < words.length - 1) { h.append(line); line = document.createElement('span'); line.className = 'jhow-kinetic__line'; }
    });
    h.append(line);
  });
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) { headings.forEach((h) => h.classList.add('is-in')); return; }
  const io = new IntersectionObserver((entries) => entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); } }), { threshold: .35 });
  headings.forEach((h) => io.observe(h));
})();
""",
    [{"title": "24fps · Kinetic type", "url": "https://24fps.dev/explore?cat=kinetic-type", "note": "referência de categoria"}]),

add("scroll-stagger-cards", "Cards em cascata no scroll", "scroll",
    ["cards", "scroll", "reveal", "stagger", "beneficios", "vendas"],
    "Revela cards em sequência quando entram na viewport, com deslocamento e blur discretos.",
    "Benefícios, features, depoimentos, planos.",
    """
<div class="jhow-stagger">
  <article class="jhow-stagger__card" data-jhow-reveal style="--i:0"><span>01</span><h3>Oferta clara</h3><p>Uma promessa que cabe em uma frase.</p></article>
  <article class="jhow-stagger__card" data-jhow-reveal style="--i:1"><span>02</span><h3>Prova real</h3><p>Resultados, prints, números e depoimentos.</p></article>
  <article class="jhow-stagger__card" data-jhow-reveal style="--i:2"><span>03</span><h3>Ação óbvia</h3><p>Um botão, um próximo passo, zero dúvida.</p></article>
</div>
""",
    """
.jhow-stagger{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;padding:24px;background:#f4eee3}
.jhow-stagger__card{position:relative;padding:26px;border:2px solid #111;border-radius:18px;background:#fff;box-shadow:7px 7px 0 #111;opacity:0;transform:translateY(28px) scale(.98);filter:blur(6px);transition:opacity .7s ease,transform .7s cubic-bezier(.2,.8,.2,1),filter .7s ease;transition-delay:calc(var(--i) * 90ms)}
.jhow-stagger__card.is-in{opacity:1;transform:none;filter:none}
.jhow-stagger__card span{font:700 12px/1 ui-monospace,monospace;color:#6d5cff}
.jhow-stagger__card h3{margin:14px 0 8px;font:800 22px/1.1 system-ui,sans-serif}
.jhow-stagger__card p{margin:0;color:#5b554b;font:400 15px/1.5 system-ui,sans-serif}
@media (max-width:760px){.jhow-stagger{grid-template-columns:1fr}}
@media (prefers-reduced-motion:reduce){.jhow-stagger__card{opacity:1;transform:none;filter:none;transition:none}}
""",
    """
(() => {
  const cards = document.querySelectorAll('[data-jhow-reveal]');
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) { cards.forEach((c) => c.classList.add('is-in')); return; }
  const io = new IntersectionObserver((entries) => entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); } }), { threshold: .18 });
  cards.forEach((c) => io.observe(c));
})();
""",
    [{"title": "24fps · HTML + JS", "url": "https://24fps.dev/explore?tool=html%2Fjs", "note": "referência de categoria"}]),

add("magnetic-cta", "CTA magnético", "interaction",
    ["cta", "button", "magnetic", "hover", "conversao"],
    "O botão se desloca levemente em direção ao cursor e volta ao centro; ótimo para CTA principal.",
    "Botão de compra, inscrição, orçamento.",
    """
<a class="jhow-magnetic" href="#comprar" data-jhow-magnetic>
  <span>Garantir minha vaga</span><b aria-hidden="true">→</b>
</a>
""",
    """
.jhow-magnetic{--mx:0px;--my:0px;display:inline-flex;align-items:center;gap:14px;padding:18px 26px;border:3px solid #111;border-radius:14px;background:#c8ff3d;color:#111;font:800 17px/1 system-ui,sans-serif;text-decoration:none;box-shadow:8px 8px 0 #111;transform:translate(var(--mx),var(--my));transition:transform .18s ease-out,box-shadow .18s ease-out;will-change:transform}
.jhow-magnetic:hover{box-shadow:4px 4px 0 #111}
.jhow-magnetic b{font-size:20px;transition:transform .18s ease}
.jhow-magnetic:hover b{transform:translateX(4px)}
@media (prefers-reduced-motion:reduce){.jhow-magnetic{transform:none;transition:none}}
""",
    """
(() => {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  document.querySelectorAll('[data-jhow-magnetic]').forEach((el) => {
    el.addEventListener('pointermove', (e) => {
      const r = el.getBoundingClientRect();
      const x = (e.clientX - r.left - r.width / 2) * .18;
      const y = (e.clientY - r.top - r.height / 2) * .22;
      el.style.setProperty('--mx', x.toFixed(1) + 'px');
      el.style.setProperty('--my', y.toFixed(1) + 'px');
    }, { passive: true });
    el.addEventListener('pointerleave', () => { el.style.setProperty('--mx', '0px'); el.style.setProperty('--my', '0px'); });
  });
})();
""",
    [{"title": "24fps · Product promos", "url": "https://24fps.dev/explore?cat=product-promo", "note": "referência de categoria"}]),

add("gradient-pricing", "Card de preço com borda viva", "sales",
    ["pricing", "preco", "card", "gradient", "conversao", "vendas"],
    "Card de oferta com borda em gradiente animado, destaque central e CTA.",
    "Planos, oferta principal, order bump.",
    """
<article class="jhow-price">
  <div class="jhow-price__badge">MAIS ESCOLHIDO</div>
  <h3>JHOW Pro</h3>
  <p class="jhow-price__value"><small>R$</small> 97<small>/mês</small></p>
  <ul><li>Páginas ilimitadas</li><li>Biblioteca de efeitos</li><li>Suporte prioritário</li></ul>
  <a href="#assinar" class="jhow-price__cta">Assinar agora</a>
</article>
""",
    """
.jhow-price{position:relative;max-width:360px;padding:30px;border-radius:24px;background:#111;color:#f7f3e8;overflow:hidden;isolation:isolate}
.jhow-price::before{content:"";position:absolute;inset:-2px;z-index:-2;background:conic-gradient(from 0deg,#c8ff3d,#6d5cff,#ff5c8a,#c8ff3d);animation:jhow-spin 6s linear infinite}
.jhow-price::after{content:"";position:absolute;inset:2px;z-index:-1;border-radius:22px;background:#111}
.jhow-price__badge{display:inline-block;padding:6px 10px;border-radius:999px;background:#c8ff3d;color:#111;font:800 11px/1 system-ui,sans-serif;letter-spacing:.08em}
.jhow-price h3{margin:18px 0 4px;font:800 26px/1.1 system-ui,sans-serif}
.jhow-price__value{margin:0 0 16px;font:800 56px/1 system-ui,sans-serif;letter-spacing:-.06em}
.jhow-price__value small{font-size:18px;color:#a9a49a}
.jhow-price ul{margin:0 0 22px;padding:0;list-style:none;color:#d8d3c8;font:400 15px/1.9 system-ui,sans-serif}
.jhow-price ul li::before{content:"✓";color:#c8ff3d;margin-right:8px}
.jhow-price__cta{display:block;padding:14px;border-radius:10px;background:#c8ff3d;color:#111;text-align:center;text-decoration:none;font:800 15px/1 system-ui,sans-serif}
@keyframes jhow-spin{to{transform:rotate(1turn)}}
@media (prefers-reduced-motion:reduce){.jhow-price::before{animation:none}}
""",
    "",
    [{"title": "24fps · Product promos", "url": "https://24fps.dev/explore?cat=product-promo", "note": "referência de categoria"}]),

add("sticky-stack", "Seções que empilham", "scroll",
    ["sticky", "stack", "scroll", "secoes", "historia", "vendas"],
    "Cada bloco gruda no topo e o próximo cobre o anterior, criando uma narrativa em camadas.",
    "Página de vendas longa, storytelling, passo a passo.",
    """
<div class="jhow-stack">
  <section class="jhow-stack__item" data-jhow-stack><span>01</span><h2>O problema</h2><p>Você tem atenção, mas não tem um caminho claro para a ação.</p></section>
  <section class="jhow-stack__item" data-jhow-stack><span>02</span><h2>A virada</h2><p>Uma oferta, uma página e um efeito que conduz o olhar.</p></section>
  <section class="jhow-stack__item" data-jhow-stack><span>03</span><h2>O resultado</h2><p>Menos dúvida, mais conversão.</p></section>
</div>
""",
    """
.jhow-stack{background:#f4eee3;padding:8vh 20px}
.jhow-stack__item{position:sticky;top:6vh;max-width:860px;margin:0 auto 10vh;padding:clamp(28px,5vw,64px);border:2px solid #111;border-radius:28px;background:#fff;box-shadow:10px 10px 0 #111;transform-origin:top center}
.jhow-stack__item:nth-child(2){background:#c8ff3d}.jhow-stack__item:nth-child(3){background:#111;color:#f7f3e8}
.jhow-stack__item span{font:700 12px/1 ui-monospace,monospace;letter-spacing:.14em;opacity:.65}
.jhow-stack__item h2{margin:18px 0 12px;font:800 clamp(34px,6vw,72px)/.98 system-ui,sans-serif;letter-spacing:-.05em}
.jhow-stack__item p{max-width:560px;margin:0;font:400 17px/1.55 system-ui,sans-serif;opacity:.8}
@media (max-width:640px){.jhow-stack__item{position:relative;top:auto;margin-bottom:18px}}
@media (prefers-reduced-motion:reduce){.jhow-stack__item{position:relative;top:auto}}
""",
    "",
    [{"title": "24fps · UI motion & transitions", "url": "https://24fps.dev/explore?cat=ui-motion", "note": "referência de categoria"}]),

add("marquee-proof", "Marquee de provas", "social",
    ["marquee", "logos", "provas", "ticker", "social"],
    "Faixa infinita de logos, resultados ou frases; pausa no hover e respeita movimento reduzido.",
    "Prova social, logos de clientes, números.",
    """
<div class="jhow-marquee" role="list" aria-label="Provas de clientes">
  <div class="jhow-marquee__track">
    <span>+2.400 alunos</span><span>NPS 92</span><span>+180 páginas</span><span>R$ 1,2 mi gerados</span>
    <span aria-hidden="true">+2.400 alunos</span><span aria-hidden="true">NPS 92</span><span aria-hidden="true">+180 páginas</span><span aria-hidden="true">R$ 1,2 mi gerados</span>
  </div>
</div>
""",
    """
.jhow-marquee{overflow:hidden;border-block:2px solid #111;background:#111;color:#c8ff3d;padding:16px 0}
.jhow-marquee__track{display:flex;width:max-content;gap:36px;animation:jhow-marquee 26s linear infinite;font:800 16px/1 system-ui,sans-serif;letter-spacing:.04em;white-space:nowrap}
.jhow-marquee:hover .jhow-marquee__track{animation-play-state:paused}
@keyframes jhow-marquee{to{transform:translateX(-50%)}}
@media (prefers-reduced-motion:reduce){.jhow-marquee__track{animation:none;transform:none}}
""",
    "",
    [{"title": "24fps · Logo reveals", "url": "https://24fps.dev/explore?cat=logo-reveals", "note": "referência de categoria"}]),

add("count-up-stats", "Números que sobem", "data",
    ["count", "numero", "stats", "prova", "resultados"],
    "Anima números quando entram na tela, com sufixo e formatação brasileira.",
    "Resultados, métricas, prova social.",
    """
<div class="jhow-stats">
  <div><strong data-jhow-count="2400" data-jhow-suffix="+">0</strong><span>alunos</span></div>
  <div><strong data-jhow-count="92" data-jhow-suffix="">0</strong><span>NPS</span></div>
  <div><strong data-jhow-count="18" data-jhow-prefix="R$ " data-jhow-suffix=" mi">0</strong><span>gerados</span></div>
</div>
""",
    """
.jhow-stats{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;padding:40px 24px;background:#f4eee3;color:#111;text-align:center}
.jhow-stats strong{display:block;font:800 clamp(38px,6vw,72px)/1 system-ui,sans-serif;letter-spacing:-.06em}
.jhow-stats span{display:block;margin-top:8px;color:#5b554b;font:600 13px/1.4 system-ui,sans-serif;text-transform:uppercase;letter-spacing:.1em}
@media (max-width:640px){.jhow-stats{grid-template-columns:1fr;gap:18px}}
""",
    """
(() => {
  const nodes = document.querySelectorAll('[data-jhow-count]');
  const format = (n) => new Intl.NumberFormat('pt-BR').format(n);
  const run = (el) => {
    const target = Number(el.dataset.jhowCount || 0);
    const prefix = el.dataset.jhowPrefix || '', suffix = el.dataset.jhowSuffix || '';
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) { el.textContent = prefix + format(target) + suffix; return; }
    const start = performance.now(), dur = 1150;
    const tick = (now) => { const t = Math.min(1, (now - start) / dur); const eased = 1 - Math.pow(1 - t, 3); el.textContent = prefix + format(Math.round(target * eased)) + suffix; if (t < 1) requestAnimationFrame(tick); };
    requestAnimationFrame(tick);
  };
  const io = new IntersectionObserver((entries) => entries.forEach((e) => { if (e.isIntersecting) { run(e.target); io.unobserve(e.target); } }), { threshold: .5 });
  nodes.forEach((n) => io.observe(n));
})();
""",
    [{"title": "24fps · Data & maps", "url": "https://24fps.dev/explore?cat=data-maps", "note": "referência de categoria"}]),

add("cursor-spotlight", "Spotlight que segue o cursor", "hero",
    ["cursor", "spotlight", "hero", "glow", "interacao"],
    "Um foco de luz segue o ponteiro sobre o hero, revelando textura e profundidade.",
    "Hero escuro, produto tech, agência.",
    """
<section class="jhow-spot" data-jhow-spot>
  <div class="jhow-spot__light" aria-hidden="true"></div>
  <div class="jhow-spot__content"><span>JHOW STUDIO</span><h2>Design que parece vivo.</h2><p>Mova o cursor. O resto é consequência.</p></div>
</section>
""",
    """
.jhow-spot{--x:50%;--y:50%;position:relative;overflow:hidden;min-height:56vh;display:grid;place-items:center;background:#0b0b0b;color:#f7f3e8;padding:48px 24px;isolation:isolate}
.jhow-spot__light{position:absolute;inset:0;z-index:-1;background:radial-gradient(420px circle at var(--x) var(--y),#c8ff3d33,transparent 62%);transition:background .1s linear}
.jhow-spot__content{max-width:760px;text-align:center}
.jhow-spot__content span{font:700 11px/1 ui-monospace,monospace;letter-spacing:.22em;color:#c8ff3d}
.jhow-spot__content h2{margin:18px 0 12px;font:800 clamp(40px,7vw,84px)/.96 system-ui,sans-serif;letter-spacing:-.06em}
.jhow-spot__content p{margin:0;color:#cfcabf;font:400 17px/1.5 system-ui,sans-serif}
@media (prefers-reduced-motion:reduce){.jhow-spot__light{background:radial-gradient(420px circle at 50% 50%,#c8ff3d22,transparent 62%)}}
""",
    """
(() => {
  const root = document.querySelector('[data-jhow-spot]');
  if (!root || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  let raf = 0, nx = .5, ny = .5;
  root.addEventListener('pointermove', (e) => {
    const r = root.getBoundingClientRect();
    nx = (e.clientX - r.left) / r.width; ny = (e.clientY - r.top) / r.height;
    if (!raf) raf = requestAnimationFrame(() => { raf = 0; root.style.setProperty('--x', (nx * 100).toFixed(2) + '%'); root.style.setProperty('--y', (ny * 100).toFixed(2) + '%'); });
  }, { passive: true });
})();
""",
    [{"title": "24fps · UI motion & transitions", "url": "https://24fps.dev/explore?cat=ui-motion", "note": "referência de categoria"}]),

add("page-transition", "Transição de página com cortina", "transitions",
    ["transicao", "page transition", "cortina", "navegacao", "hero"],
    "Intercepta links internos e cobre a tela com uma cortina antes de navegar; usa View Transitions quando disponível.",
    "Landing pages com múltiplas seções/páginas e navegação entre ofertas.",
    """
<a class="jhow-link" href="#oferta" data-jhow-transition>Ver a oferta <span aria-hidden="true">→</span></a>
<div class="jhow-curtain" data-jhow-curtain aria-hidden="true"></div>
""",
    """
.jhow-link{display:inline-flex;gap:8px;padding:12px 16px;border:2px solid #111;border-radius:10px;background:#fff;color:#111;font:700 14px/1 system-ui,sans-serif;text-decoration:none;box-shadow:4px 4px 0 #111}
.jhow-curtain{position:fixed;inset:0;z-index:9999;background:#c8ff3d;transform:translateY(100%);pointer-events:none;transition:transform .45s cubic-bezier(.7,0,.2,1)}
.jhow-curtain.is-in{transform:translateY(0)}
.jhow-curtain.is-out{transform:translateY(-100%)}
@media (prefers-reduced-motion:reduce){.jhow-curtain{display:none}}
""",
    """
(() => {
  const curtain = document.querySelector('[data-jhow-curtain]');
  if (!curtain || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  document.querySelectorAll('[data-jhow-transition]').forEach((link) => {
    link.addEventListener('click', (e) => {
      const href = link.getAttribute('href') || '';
      if (!href || href.startsWith('#') || link.target === '_blank') return;
      e.preventDefault(); curtain.classList.add('is-in');
      setTimeout(() => { window.location.href = href; }, 430);
    });
  });
})();
""",
    [{"title": "24fps · UI motion & transitions", "url": "https://24fps.dev/explore?cat=ui-motion", "note": "referência de categoria"}]),

add("typewriter-terminal", "Terminal que digita", "text",
    ["typewriter", "terminal", "texto", "hero", "tech"],
    "Efeito de digitação com cursor, linha de comando e finalização limpa.",
    "Hero tech, seção de automação, agência.",
    """
<div class="jhow-term" aria-label="Exemplo de automação">
  <div class="jhow-term__bar"><i></i><i></i><i></i><span>jhow.sh</span></div>
  <pre><code data-jhow-type>$ jhow create landing --motion aurora&#10;→ página pronta em 3.2s</code></pre>
</div>
""",
    """
.jhow-term{max-width:720px;border:2px solid #111;border-radius:14px;background:#0b0b0b;color:#c8ff3d;box-shadow:8px 8px 0 #111;overflow:hidden;font:500 14px/1.7 ui-monospace,monospace}
.jhow-term__bar{display:flex;align-items:center;gap:6px;padding:10px 12px;background:#1a1a1a;border-bottom:1px solid #ffffff1a}
.jhow-term__bar i{width:9px;height:9px;border-radius:50%;background:#555}.jhow-term__bar i:first-child{background:#ff5c5c}.jhow-term__bar i:nth-child(2){background:#ffd25c}.jhow-term__bar i:nth-child(3){background:#5cff8a}
.jhow-term__bar span{margin-left:auto;color:#8f8a80;font-size:11px}
.jhow-term pre{margin:0;padding:22px;white-space:pre-wrap}
.jhow-term code::after{content:"▌";animation:jhow-blink 1s steps(1) infinite}
@keyframes jhow-blink{50%{opacity:0}}
@media (prefers-reduced-motion:reduce){.jhow-term code::after{animation:none;opacity:1}}
""",
    """
(() => {
  const el = document.querySelector('[data-jhow-type]');
  if (!el) return;
  const text = el.textContent;
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  el.textContent = '';
  let i = 0;
  const tick = () => { el.textContent = text.slice(0, ++i); if (i < text.length) setTimeout(tick, 26 + Math.random() * 30); };
  tick();
})();
""",
    [{"title": "24fps · Generative & abstract", "url": "https://24fps.dev/explore?cat=generative", "note": "referência de categoria"}]),


add("product-float-stack", "Produto flutuante em 3D", "hero",
    ["produto", "objeto", "3d", "float", "hero", "ecommerce"],
    "Empilha cartões de produto em perspectiva, com flutuação e inclinação suave no ponteiro.",
    "Lançamento de produto físico, e-commerce, oferta premium.",
    """
<div class="jhow-float" data-jhow-float>
  <div class="jhow-float__stage">
    <article class="jhow-float__card jhow-float__card--back"><span>EDIÇÃO LIMITADA</span></article>
    <article class="jhow-float__card jhow-float__card--mid"><span>FRETE GRÁTIS</span></article>
    <article class="jhow-float__card jhow-float__card--front">
      <div class="jhow-float__product" aria-hidden="true"></div>
      <h3>JHOW Kit</h3><p>Design, motion e velocidade.</p><b>R$ 297</b>
    </article>
  </div>
</div>
""",
    """
.jhow-float{--fx:0;--fy:0;display:grid;place-items:center;min-height:70vh;padding:40px 20px;background:radial-gradient(circle at 50% 20%,#1c1a2e,#0b0b0b 70%);perspective:1100px;overflow:hidden}
.jhow-float__stage{position:relative;width:min(360px,82vw);height:440px;transform-style:preserve-3d;transform:rotateX(calc(var(--fy) * -7deg)) rotateY(calc(var(--fx) * 9deg));transition:transform .2s ease-out}
.jhow-float__card{position:absolute;inset:0;border-radius:28px;border:1px solid #ffffff26;padding:26px;color:#f7f3e8;box-shadow:0 30px 70px #000a;backface-visibility:hidden}
.jhow-float__card--back{transform:translateZ(-80px) translateY(-34px) rotate(-6deg);background:#2a2440;opacity:.7}
.jhow-float__card--mid{transform:translateZ(-40px) translateY(-18px) rotate(4deg);background:#1d2b33;opacity:.85}
.jhow-float__card--front{transform:translateZ(0);background:linear-gradient(160deg,#c8ff3d,#8fe32a);color:#0b0b0b;display:flex;flex-direction:column;justify-content:flex-end;animation:jhow-floaty 5s ease-in-out infinite}
.jhow-float__card span{font:800 10px/1 ui-monospace,monospace;letter-spacing:.14em;opacity:.7}
.jhow-float__product{position:absolute;top:44px;left:50%;width:170px;height:170px;translate:-50% 0;border-radius:36% 64% 55% 45%/45% 40% 60% 55%;background:radial-gradient(circle at 35% 25%,#fff,#6d5cff 45%,#111 100%);box-shadow:0 30px 50px #0007;animation:jhow-orbit 7s ease-in-out infinite}
.jhow-float__card h3{margin:0 0 4px;font:800 34px/1 system-ui,sans-serif;letter-spacing:-.04em}
.jhow-float__card p{margin:0 0 18px;font:500 14px/1.4 system-ui,sans-serif;opacity:.75}
.jhow-float__card b{font:800 22px/1 system-ui,sans-serif}
@keyframes jhow-floaty{50%{transform:translateZ(18px) translateY(-8px)}}
@keyframes jhow-orbit{50%{transform:translateY(-10px) rotate(8deg);border-radius:55% 45% 38% 62%/50% 55% 45% 50%}}
@media (prefers-reduced-motion:reduce){.jhow-float__stage{transform:none}.jhow-float__card--front,.jhow-float__product{animation:none}}
""",
    """
(() => {
  const root = document.querySelector('[data-jhow-float]');
  if (!root || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  root.addEventListener('pointermove', (e) => {
    const r = root.getBoundingClientRect();
    root.style.setProperty('--fx', (((e.clientX - r.left) / r.width) * 2 - 1).toFixed(3));
    root.style.setProperty('--fy', (((e.clientY - r.top) / r.height) * 2 - 1).toFixed(3));
  }, { passive: true });
  root.addEventListener('pointerleave', () => { root.style.setProperty('--fx', '0'); root.style.setProperty('--fy', '0'); });
})();
""",
    [{"title": "24fps · Product promos", "url": "https://24fps.dev/explore?cat=product-promo", "note": "referência de categoria"},
     {"title": "24fps · 3D scenes", "url": "https://24fps.dev/explore?cat=3d", "note": "referência de categoria"}])

add("logo-stroke-draw", "Logo desenhado por traço", "logo",
    ["logo", "svg", "stroke", "draw", "marca", "reveal"],
    "Desenha um monograma SVG com traço progressivo quando entra na tela.",
    "Abertura de marca, splash, rodapé de landing page.",
    """
<div class="jhow-logo" data-jhow-logo>
  <svg viewBox="0 0 200 200" role="img" aria-label="Marca JHOW">
    <path d="M58 38v92c0 26 16 38 38 38 19 0 33-9 40-24" />
    <path d="M142 38v44M142 100v68" />
    <circle cx="100" cy="100" r="86" />
  </svg>
  <span>JHOW</span>
</div>
""",
    """
.jhow-logo{display:grid;place-items:center;gap:12px;padding:56px 24px;background:#f4eee3;color:#111}
.jhow-logo svg{width:min(180px,42vw);fill:none;stroke:#111;stroke-width:9;stroke-linecap:round;stroke-linejoin:round}
.jhow-logo svg path,.jhow-logo svg circle{stroke-dasharray:420;stroke-dashoffset:420;transition:stroke-dashoffset 1.2s cubic-bezier(.6,0,.2,1)}
.jhow-logo.is-in svg path,.jhow-logo.is-in svg circle{stroke-dashoffset:0}
.jhow-logo span{font:800 15px/1 system-ui,sans-serif;letter-spacing:.3em}
@media (prefers-reduced-motion:reduce){.jhow-logo svg path,.jhow-logo svg circle{stroke-dashoffset:0;transition:none}}
""",
    """
(() => {
  const box = document.querySelector('[data-jhow-logo]');
  if (!box) return;
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) { box.classList.add('is-in'); return; }
  const io = new IntersectionObserver((entries) => entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); } }), { threshold: .45 });
  io.observe(box);
})();
""",
    [{"title": "24fps · Logo reveals", "url": "https://24fps.dev/explore?cat=logo-reveals", "note": "referência de categoria"}])


LIBRARY = {
    "name": "JHOW Motion Library",
    "version": "1.0.0",
    "updated": "2026-12-06",
    "policy": "Implementações originais do JHOW. O 24fps é usado como referência de categoria e prompts; não copie vídeos, imagens, fontes ou código proprietário. Mantenha os créditos em source.",
    "references": [
        {"title": "24fps · Explore HTML + JS", "url": "https://24fps.dev/explore?tool=html%2Fjs"},
        {"title": "24fps · UI motion & transitions", "url": "https://24fps.dev/explore?cat=ui-motion"},
        {"title": "24fps · Kinetic type", "url": "https://24fps.dev/explore?cat=kinetic-type"},
        {"title": "24fps · Product promos", "url": "https://24fps.dev/explore?cat=product-promo"},
    ],
    "effects": EFFECTS,
}

out = Path("companion/motion_library/effects.json")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(LIBRARY, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"wrote {out} with {len(EFFECTS)} effects")
