from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pymongo import MongoClient
from datetime import datetime
import os

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

# os.environ para despliegue. Descomente cuando ya probó todo local.
client = MongoClient(os.environ["MONGO_URI"])
# TODO: conectarse al cluster Admonsis  
# client = MongoClient("mongodb://<usuario>:<contraseña>@157.253.236.88:8087")
#client = MongoClient("mongodb://ISIS2304B02202620:IrJkhsigCWIa@157.253.236.88:8087")

# TODO: conectarse a la base de datos Admonsis  
# db = client["ISIS*******"]
db = client["ISIS2304B02202620"]


@app.get("/")
def inicio():
    return {"estado": "API Wheels Alpes funcionando correctamente"}


# ============================================================================
# 1. ENDPOINTS PARA resenas_conductores
# ============================================================================

@app.get("/conductores/{id_conductor}/resenas")
def get_resenas_conductor(id_conductor: int):
    resenas = list(
        db["resenas_conductores"].find(
            {"conductor.id_conductor": id_conductor, "estado": {"$ne": "eliminada"}},
            {"_id": 0}
        )
    )
    return resenas


@app.post("/conductores/{id_conductor}/resenas")
def post_resena_conductor(id_conductor: int, datos: dict):
    ahora = datetime.now()

    datos["id_viaje"] = int(datos["id_viaje"])
    datos["calificacion"] = int(datos["calificacion"])
    datos["utilidad_votos"] = int(datos.get("utilidad_votos", 0))
    datos["estado"] = datos.get("estado", "publicada")
    datos["fecha_creacion"] = ahora
    datos["fecha_actualizacion"] = ahora

    if "conductor" in datos:
        datos["conductor"]["id_conductor"] = id_conductor
    if "pasajero" in datos and "id_pasajero" in datos["pasajero"]:
        datos["pasajero"]["id_pasajero"] = int(datos["pasajero"]["id_pasajero"])

    datos.setdefault("respuesta_conductor", None)
    datos.setdefault("auditoria_eliminacion", None)

    db["resenas_conductores"].insert_one(datos)
    return {"mensaje": "Reseña del conductor guardada"}


# ============================================================================
# 2. ENDPOINTS PARA calificaciones_pasajeros
# ============================================================================

@app.get("/pasajeros/{id_pasajero}/calificaciones")
def get_calificaciones_pasajero(id_pasajero: int):
    calificaciones = list(
        db["calificaciones_pasajeros"].find(
            {"id_pasajero": id_pasajero},
            {"_id": 0}
        )
    )
    return calificaciones


@app.post("/pasajeros/{id_pasajero}/calificaciones")
def post_calificacion_pasajero(id_pasajero: int, datos: dict):
    datos["id_viaje"] = int(datos["id_viaje"])
    datos["id_conductor"] = int(datos["id_conductor"])
    datos["id_pasajero"] = id_pasajero
    datos["calificacion"] = int(datos["calificacion"])
    datos["fecha_creacion"] = datetime.now()
    datos.setdefault("comentario", None)

    db["calificaciones_pasajeros"].insert_one(datos)
    return {"mensaje": "Calificación del pasajero guardada"}