"""Camada SaaS do JHOW BOT: contas, sessão e o painel que aponta cada cliente para o seu servidor.

O agente em si continua sendo um JHOW por cliente (uma instância separada, com os dados dela). Esta
camada é a "porta de entrada": cadastro, login com Google, plano e o painel do dono. Ela roda fora
das instâncias dos clientes e não guarda conversa de ninguém.
"""
