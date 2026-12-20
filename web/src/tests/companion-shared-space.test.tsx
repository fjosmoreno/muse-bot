import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SharedSpaceChat } from "@/companion/jhow/SharedSpaceChat";
import type { SharedWithMeSpace } from "@/companion/companion-api";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const space: SharedWithMeSpace = {
  tenant: "beta3",
  space_id: "sp_1",
  title: "Conversa cas",
  owner_email: "jess@example.com",
};

const originalFetch = globalThis.fetch;

afterEach(() => {
  cleanup();
  globalThis.fetch = originalFetch;
});

describe("conversa compartilhada dentro do app", () => {
  it("abre o histórico no layout do chat, identifica o dono e envia mensagem", async () => {
    const posts: Array<Record<string, unknown>> = [];
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.startsWith("/equipe/api/space/sp_1/thread")) {
        return jsonResponse({
          ok: true,
          title: "Conversa cas",
          owner_label: "Jess",
          active: false,
          messages: [
            { id: "m1", author: "owner", text: "Mensagem da Jess", at: 1710000000000 },
            { id: "m2", author: "guest", text: "Olá Jhow", at: 1710000001000 },
            { id: "m3", author: "assistant", text: "Oi, convidado", at: 1710000002000 },
          ],
        });
      }
      if (url.startsWith("/equipe/api/space/sp_1/message")) {
        posts.push(JSON.parse(String(init?.body || "{}")) as Record<string, unknown>);
        return jsonResponse({ ok: true });
      }
      return jsonResponse({ error: "unexpected" }, 500);
    }) as typeof fetch;

    render(<SharedSpaceChat space={space} onClose={vi.fn()} onOpenMenu={vi.fn()} />);
    expect(await screen.findByText("Mensagem da Jess")).toBeInTheDocument();
    expect(screen.getByText("Dono · Jess")).toBeInTheDocument();
    expect(screen.getByText("Olá Jhow")).toBeInTheDocument();
    expect(screen.getByText("Oi, convidado")).toBeInTheDocument();
    expect(screen.getByText("Conversa cas")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Mensagem para o espaço compartilhado"), {
      target: { value: "Minha mensagem" },
    });
    fireEvent.click(screen.getByLabelText("Enviar mensagem"));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]).toEqual({ text: "Minha mensagem" });
  });
});
