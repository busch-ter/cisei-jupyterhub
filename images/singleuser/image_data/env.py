# env.py

# =========================
# IMPORTAÇÕES CENTRALIZADAS
# =========================
import ipywidgets as widgets
from IPython.display import display

import geo_notebook as gn
from aux import create_map


# =========================
# HELPERS OPCIONAIS
# =========================
def init_geo(base_url="http://10.32.13.10:8080"):
    """
    Cria e retorna uma instância do GeoNotebook.
    """
    return gn.GeoNotebook(base_url=base_url)


def init_map(geo, center=(-25.43, -49.27), zoom=12):
    """
    Cria mapa já conectado com o geo_notebook.
    """
    return create_map(geo, center=center, zoom=zoom)