---
name: jhow-motion-library
description: Biblioteca nativa de efeitos de movimento do JHOW para heroes, cards, texto cinético, scroll, transições e páginas de vendas. Use antes de criar qualquer HTML animado.
category: design
---

# JHOW Motion Library

Antes de criar uma página de vendas, hero, card animado, headline cinética ou transição:

1. Consulte a ferramenta nativa **`motion_library`** com `action="search"` e uma intenção real:
   - `query="hero vendas"`
   - `query="cards scroll"`
   - `query="texto cinético"`
   - `query="transição página"`
2. Escolha um efeito adequado ao objetivo e chame de novo com `action="get"` e `id`.
3. Use o HTML/CSS/JS retornado como base e **adapte ao conteúdo real**. Não entregue demo genérica.
4. Combine no máximo 2 efeitos por página para não pesar.
5. Mantenha `prefers-reduced-motion`, foco visível, contraste e funcionamento no celular.
6. Não copie vídeos, imagens, fontes ou código de terceiros. O 24fps é referência de categoria; os créditos já acompanham cada efeito.

## 21 skills AAA (20 + flagship WebGL)

- aaa-webgl-chrome — esfera cromada WebGL real
- aaa-cinematic-device — device 3D cinematográfico
- aaa-aurora-shader — aurora shader de fundo
- aaa-liquid-metal — texto metal líquido
- aaa-editorial-split — hero editorial assimétrico
- aaa-film-grain — filme, grão e vinheta
- aaa-kinetic-marquee — marquee tipográfico gigante
- aaa-bento-reveal — bento grid cinematográfico
- aaa-horizontal-story — storytelling horizontal sticky
- aaa-image-mask — imagem com máscara editorial
- aaa-cursor-blend — cursor com blend
- aaa-testimonial-carousel — carrossel 3D de depoimentos
- aaa-scroll-progress — progresso de leitura cinematográfico
- aaa-video-hero — hero com vídeo cinematográfico
- aaa-pricing-toggle — pricing toggle com troca de plano
- aaa-hotspots — produto com hotspots
- aaa-diagonal-sections — transição diagonal entre seções
- aaa-mesh-gradient — mesh gradient animado
- aaa-portfolio-hover — portfólio com preview no cursor
- aaa-canvas-wave — canvas de onda generativa
- aaa-page-reveal — reveal de página com painéis

## Legado

- hero-aurora-tilt
- kinetic-mask-headline
- scroll-stagger-cards
- magnetic-cta
- gradient-pricing
- sticky-stack
- marquee-proof
- count-up-stats
- cursor-spotlight
- page-transition
- typewriter-terminal
- product-float-stack
- logo-stroke-draw

## Entrega

Gere um arquivo `.html` completo, autossuficiente, com CSS e JS embutidos. Salve com caminho absoluto, confirme `success=true` e use o `path` em `MEDIA:` na resposta final.

Referências: https://24fps.dev/explore?tool=html%2Fjs e https://24fps.dev/explore?cat=ui-motion
