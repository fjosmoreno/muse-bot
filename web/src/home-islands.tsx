import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { AnimatePresence, motion } from "framer-motion";

import "./home-islands.css";
import { OrbitCardStack, type OrbitStackItem } from "@/components/ui/orbit-card-stack";
import { TextRepel } from "@/components/ui/text-repel";

const MASCOTS: OrbitStackItem[] = [
  {
    name: "Jhow",
    role: "Principal",
    description: "O rosto oficial do JHOW: fofo, vibrante e sempre pronto para ajudar.",
    image: "/mascot/jhow-principal.webp",
    accent: "#ffd60a",
    initials: "JH",
    stat: "Mascote oficial",
  },
  {
    name: "Jhow Ação",
    role: "Em ação",
    description: "Apresentando a ideia, pronto para o próximo passo.",
    image: "/mascot/jhow-pointing.webp",
    accent: "#34c759",
    initials: "JA",
    stat: "Fazer acontecer",
  },
  {
    name: "Jhow Estudo",
    role: "No estudo",
    description: "Anotando tudo, estudando e organizando o plano.",
    image: "/mascot/jhow-tablet.webp",
    accent: "#5e5ce6",
    initials: "JE",
    stat: "Aprender e planejar",
  },
  {
    name: "Jhow Surf",
    role: "No clima",
    description: "Leve e criativo, pegando a melhor onda.",
    image: "/mascot/jhow-surf.webp",
    accent: "#32ade6",
    initials: "JS",
    stat: "Criatividade",
  },
  {
    name: "Jhow Dev",
    role: "No dev",
    description: "No notebook, resolvendo código e construindo junto.",
    image: "/mascot/jhow-dev.webp",
    accent: "#0a84ff",
    initials: "JD",
    stat: "Código e arquitetura",
  },
];

function HeroTitle() {
  return (
    <h1 id="hero-title" className="hero-title">
      <span className="title-line">
        <TextRepel
          text="Trabalhe leve."
          className="hero-repel"
          letterClassName="hero-letter"
          radius={100}
          strength={17}
          stiffness={190}
          damping={15}
          mass={0.38}
        />
      </span>
      <span className="title-line">
        <TextRepel
          text="Voe mais longe."
          className="hero-repel"
          letterClassName="hero-letter hero-letter-blue"
          radius={110}
          strength={21}
          stiffness={190}
          damping={15}
          mass={0.38}
        />
      </span>
    </h1>
  );
}

function MobileMascotDeck({ items }: { items: OrbitStackItem[] }) {
  const [index, setIndex] = useState(0);
  const [direction, setDirection] = useState(1);
  const touchX = useRef<number | null>(null);

  const go = (delta: number) => {
    setDirection(delta);
    setIndex((current) => (current + delta + items.length) % items.length);
  };

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = window.setInterval(() => {
      setDirection(1);
      setIndex((current) => (current + 1) % items.length);
    }, 6000);
    return () => window.clearInterval(timer);
  }, [items.length]);

  const item = items[index]!;
  return (
    <div className="home-orbit-mobile" role="region" aria-label="Personagens do Jhow">
      <div
        className="mobile-mascot-card"
        onTouchStart={(event) => {
          touchX.current = event.changedTouches[0]?.clientX ?? null;
        }}
        onTouchEnd={(event) => {
          if (touchX.current === null) return;
          const end = event.changedTouches[0]?.clientX ?? touchX.current;
          const delta = end - touchX.current;
          touchX.current = null;
          if (Math.abs(delta) > 40) go(delta < 0 ? 1 : -1);
        }}
      >
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={item.name}
            className="mobile-mascot-inner"
            initial={{ opacity: 0, x: direction * 34 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: direction * -22 }}
            transition={{ duration: 0.28, ease: [0.2, 0.8, 0.2, 1] }}
          >
            <div className="mobile-mascot-art">
              <img src={item.image} alt={item.name} />
            </div>
            <p className="mobile-mascot-role">{item.role}</p>
            <h3>{item.name}</h3>
            <p className="mobile-mascot-desc">{item.description}</p>
            <span className="mobile-mascot-stat">{item.stat}</span>
          </motion.div>
        </AnimatePresence>
      </div>
      <div className="mobile-mascot-controls">
        <button type="button" onClick={() => go(-1)} aria-label="Personagem anterior">←</button>
        <div className="mobile-mascot-dots">
          {items.map((entry, entryIndex) => (
            <button
              key={entry.name}
              type="button"
              className={entryIndex === index ? "is-active" : ""}
              aria-label={`Ver ${entry.name}`}
              aria-pressed={entryIndex === index}
              onClick={() => {
                setDirection(entryIndex > index ? 1 : -1);
                setIndex(entryIndex);
              }}
            />
          ))}
        </div>
        <button type="button" onClick={() => go(1)} aria-label="Próximo personagem">→</button>
      </div>
      <p className="mobile-mascot-hint">Deslize para trocar de Jhow.</p>
    </div>
  );
}

function HomeOrbit() {
  const [spread, setSpread] = useState(70);
  const [compact, setCompact] = useState(() => window.matchMedia("(max-width: 1020px)").matches);
  useEffect(() => {
    const media = window.matchMedia("(max-width: 1020px)");
    const update = () => {
      setCompact(media.matches);
      setSpread(window.innerWidth < 720 ? 62 : window.innerWidth < 1020 ? 96 : 124);
    };
    update();
    media.addEventListener?.("change", update);
    window.addEventListener("resize", update);
    return () => {
      media.removeEventListener?.("change", update);
      window.removeEventListener("resize", update);
    };
  }, []);
  if (compact) return <MobileMascotDeck items={MASCOTS} />;
  return (
    <OrbitCardStack
      items={MASCOTS}
      defaultActiveIndex={0}
      spread={spread}
      lift={30}
      className="home-orbit-inner"
      cardClassName="home-orbit-card"
    />
  );
}


const heroRoot = document.getElementById("hero-title-root");
const orbitRoot = document.getElementById("mascot-orbit-root");

if (heroRoot) createRoot(heroRoot).render(<HeroTitle />);
if (orbitRoot) createRoot(orbitRoot).render(<HomeOrbit />);
