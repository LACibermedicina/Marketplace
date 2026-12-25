"""Partida do serviço. As rotas ficam em app.py."""
import m3d_sdk
import app  # noqa: F401  (registra as rotas)
m3d_sdk.servir()
