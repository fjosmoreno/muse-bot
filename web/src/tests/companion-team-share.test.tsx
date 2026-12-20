import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SideChatSheet } from "@/companion/jhow/SideChatSheet";
import type { ChatSummary } from "@/lib/types";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const chat: ChatSummary = {
  key: "websocket:side-1",
  channel: "websocket",
  chatId: "side-1",
  title: "Projeto em equipe",
  preview: "",
  createdAt: null,
  updatedAt: null,
};

const originalFetch = globalThis.fetch;

afterEach(() => {
  cleanup();
  globalThis.fetch = originalFetch;
});

describe("Trabalho em equipe no espaço", () => {
  it("convida por e-mail, mostra quem aceitou e revoga o acesso", async () => {
    const calls: Array<{ url: string; method: string; body: Record<string, unknown> | null }> = [];
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method || "GET").toUpperCase();
      const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null;
      calls.push({ url, method, body });
      if (url === "/api/webui/team" && method === "GET") {
        return jsonResponse({ spaces: [] });
      }
      if (url === "/api/portal/google-status") {
        return jsonResponse({
          connected: true,
          email: "owner@example.com",
          reason: "ok",
          message: "Conexão Google válida.",
        });
      }
      if (url === "/api/webui/team" && method === "POST" && body?.action === "share") {
        return jsonResponse({
          ok: true,
          invite_url: "https://jhow.example/equipe/convite/token",
          email_sent: true,
          spaces: [
            {
              space_id: "sp_1",
              chat_id: "side-1",
              title: "Projeto em equipe",
              people: [{ id: "gr_1", email: "456@example.com", status: "accepted" }],
            },
          ],
        });
      }
      if (url === "/api/webui/team" && method === "POST" && body?.action === "revoke") {
        return jsonResponse({ ok: true, spaces: [] });
      }
      return jsonResponse({ error: "unexpected" }, 500);
    }) as typeof fetch;

    const onTeamChanged = vi.fn();
    render(
      <SideChatSheet
        chat={chat}
        apiToken="tok-owner"
        onTeamChanged={onTeamChanged}
        onClose={vi.fn()}
        onRename={vi.fn()}
        onDelete={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Compartilhar espaço" }));
    await waitFor(() => expect(screen.getByText("Gmail conectado")).toBeInTheDocument());
    expect(screen.getByText(/owner@example.com/)).toBeInTheDocument();
    await waitFor(() => expect(calls.some((call) => call.method === "GET")).toBe(true));

    fireEvent.change(screen.getByLabelText("E-mail do convidado"), { target: { value: "456@example.com" } });
    fireEvent.click(screen.getByRole("button", { name: "Enviar convite" }));
    await waitFor(() => expect(screen.getByText("Convite enviado pelo seu e-mail conectado.")).toBeInTheDocument());
    expect(calls.some((call) => call.method === "POST" && call.body?.action === "share")).toBe(true);
    expect(onTeamChanged).toHaveBeenCalledWith(expect.arrayContaining([expect.objectContaining({ chat_id: "side-1" })]));
    expect(screen.getByText("456@example.com")).toBeInTheDocument();
    expect(screen.getByText("Aceito")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Revogar" }));
    await waitFor(() => expect(calls.some((call) => call.method === "POST" && call.body?.action === "revoke")).toBe(true));
    await waitFor(() => expect(screen.queryByText("456@example.com")).not.toBeInTheDocument());
  });

  it("mostra o link manual quando o e-mail conectado não está disponível", async () => {
    globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method || "GET").toUpperCase();
      if (url === "/api/webui/team" && method === "GET") return jsonResponse({ spaces: [] });
      if (url === "/api/portal/google-status") {
        return jsonResponse({
          connected: false,
          email: "owner@example.com",
          reason: "expired",
          message: "O token do Google expirou. Reconecte para voltar a enviar e-mails.",
          reconnect_url: "/auth/google/start",
        });
      }
      if (url === "/api/webui/team" && method === "POST") {
        return jsonResponse({
          ok: true,
          invite_url: "https://jhow.example/equipe/convite/manual",
          email_sent: false,
          email_error: "Nenhum e-mail conectado encontrado.",
          spaces: [],
        });
      }
      return jsonResponse({ error: "unexpected" }, 500);
    }) as typeof fetch;

    render(
      <SideChatSheet
        chat={chat}
        apiToken="tok-owner"
        onClose={vi.fn()}
        onRename={vi.fn()}
        onDelete={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Compartilhar espaço" }));
    await waitFor(() => expect(screen.getByText("Gmail desconectado.")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText("E-mail do convidado"), { target: { value: "456@example.com" } });
    fireEvent.click(screen.getByRole("button", { name: "Enviar convite" }));
    await waitFor(() => expect(screen.getByText("Nenhum e-mail conectado encontrado.")).toBeInTheDocument());
    expect(screen.getByLabelText("Link do convite")).toHaveValue("https://jhow.example/equipe/convite/manual");
  });
});
