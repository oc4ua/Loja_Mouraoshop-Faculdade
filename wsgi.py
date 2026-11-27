"""Ponto de entrada para hospedagem (PythonAnywhere).

Na hospedagem os três sites ficam no mesmo endereço, separados pelo caminho:
  /           loja dos compradores
  /vendedor   área do vendedor
  /admin      administração
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import app as application, migrar_banco  # noqa: E402
from database import DB_PATH, criar_banco  # noqa: E402

if not os.path.exists(DB_PATH):
    criar_banco()
else:
    migrar_banco()
