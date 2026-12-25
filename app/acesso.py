#!/usr/bin/env python3
"""Cria o link de acesso do administrador. Rode na VPS com o comando estaleiro-acesso."""
import os
import conta
t = conta.novo_link()
print(f"""
Abra este link no navegador (vale 24 horas e só uma vez):

https://{os.environ["ESTALEIRO_DOMINIO"]}/#primeiro={t}

Ele entra sem senha e pede para você criar a sua. Depois, entre com o usuário: {conta.ADMIN}
Não compartilhe o link: quem abrir primeiro vira o administrador.""")
