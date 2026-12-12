"""
config.py - Configuracion comun (P4)
Carga el .env, crea llm y embeddings, y define las rutas a datos/.
"""
from pathlib import Path

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings

load_dotenv()

# ---------------- Rutas ----------------
RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"
BASE_CONOCIMIENTO = DATOS / "base_conocimiento"
DATOS_MAPA = DATOS / "datos_mapa"
IMAGENES = DATOS / "imagenes"
CHROMA_DIR = RAIZ / ".chroma"
SALIDAS = RAIZ / "salidas"

# ---------------- Modelos ----------------
llm = ChatGoogleGenerativeAI(model="gemini-3.1-flash-lite", temperature=0)
embeddings = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-2-preview")