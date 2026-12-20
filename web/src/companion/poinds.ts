/** The new JHOW mascot: one principal look and four official poses. */
export interface Poind {
  id: string;
  name: string;
  description: string;
  accent: string;
  image: string;
  /** The welcome animation, only for the principal mascot. */
  video?: string;
  poster?: string;
  principal?: boolean;
}

export const POINDS: Poind[] = [
  {
    id: "jhow",
    name: "Jhow",
    description: "O rosto oficial: fofo, vibrante e sempre pronto para ajudar.",
    accent: "#ffd60a",
    image: "/mascot/jhow-principal.webp",
    video: "/mascot/jhow.mp4",
    poster: "/mascot/jhow-poster.webp",
    principal: true,
  },
  {
    id: "jhow-pointing",
    name: "Jhow Ação",
    description: "Apresentando a ideia, pronto para o próximo passo.",
    accent: "#34c759",
    image: "/mascot/jhow-pointing.webp",
  },
  {
    id: "jhow-tablet",
    name: "Jhow Estudo",
    description: "Anotando tudo, estudando e organizando o plano.",
    accent: "#5e5ce6",
    image: "/mascot/jhow-tablet.webp",
  },
  {
    id: "jhow-surf",
    name: "Jhow Surf",
    description: "Leve e criativo, pegando a melhor onda.",
    accent: "#32ade6",
    image: "/mascot/jhow-surf.webp",
  },
  {
    id: "jhow-dev",
    name: "Jhow Dev",
    description: "No notebook, resolvendo código e construindo junto.",
    accent: "#0a84ff",
    image: "/mascot/jhow-dev.webp",
  },
];

export const DEFAULT_POIND = POINDS[0];

export function poindById(id?: string | null): Poind {
  const wanted = String(id || "").trim().toLowerCase();
  return POINDS.find((item) => item.id === wanted) ?? DEFAULT_POIND;
}
