/** The specialist personalities shared by every JHOW account (the active one is per account). */
export interface Specialist {
  id: string;
  name: string;
  emoji: string;
  color: string;
  short: string;
  description: string;
  /** Character artwork used as the specialist's avatar (served from /specialists). */
  image: string;
}

export const SPECIALISTS: Specialist[] = [
  {
    id: "jhow",
    name: "Jhow",
    emoji: "🤖",
    color: "#8e8e93",
    short: "O assistente completo",
    description: "Sem especialidade fixa: usa o melhor método para cada pedido.",
    image: "/brand/jhow-head-chat.webp",
  },
  {
    id: "marketing",
    name: "Marketing",
    emoji: "📈",
    color: "#ff6a1a",
    short: "Ofertas, copy e aquisição",
    image: "/specialists/marketing.webp",
    description: "Resposta direta e ofertas no estilo Alex Hormozi: valor, preço, copy, funil e métricas.",
  },
  {
    id: "desenvolvedor",
    name: "Desenvolvedor",
    emoji: "💻",
    color: "#4c8dff",
    short: "Código, debug e arquitetura",
    image: "/specialists/desenvolvedor.webp",
    description: "Engenharia sênior: causa raiz, patch mínimo, testes, segurança e performance.",
  },
  {
    id: "infoprodutor",
    name: "Infoprodutor",
    emoji: "🚀",
    color: "#b06cff",
    short: "Produto, lançamento e venda",
    image: "/specialists/infoprodutor.webp",
    description: "Cria oferta, estrutura, preço e lançamento de cursos, mentorias e comunidades.",
  },
  {
    id: "designer",
    name: "Designer",
    emoji: "🎨",
    color: "#ff4f9a",
    short: "Marca, UI e direção de arte",
    image: "/specialists/designer.webp",
    description: "Identidade, interfaces e peças com specs concretas, acessibilidade e acabamento.",
  },
];

export function specialistById(id?: string | null): Specialist {
  const wanted = String(id || "").trim().toLowerCase();
  return SPECIALISTS.find((item) => item.id === wanted) ?? SPECIALISTS[0];
}
