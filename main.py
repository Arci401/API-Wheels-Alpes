from datetime import datetime, timezone
from hmac import compare_digest
from typing import Annotated, Literal
from pydantic import BaseModel
import os

from fastapi import Body, Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pymongo import MongoClient, ReturnDocument


app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

client = MongoClient(os.environ["MONGO_URI"])
db = client["ISIS2304B02202620"]


@app.get("/")
def inicio():
    return {"estado": "API Wheels Alpes funcionando correctamente"}


@app.get("/conductores/{id_conductor}/resenas")
def get_resenas_conductor(id_conductor: int):
    return list(
        db["resenas_conductores"].find(
            {"conductor.id_conductor": id_conductor, "estado": {"$ne": "eliminada"}},
            {"_id": 0},
        )
    )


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


@app.get("/pasajeros/{id_pasajero}/calificaciones")
def get_calificaciones_pasajero(id_pasajero: int):
    return list(
        db["calificaciones_pasajeros"].find(
            {"id_pasajero": id_pasajero},
            {"_id": 0},
        )
    )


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


def verificar_apex(x_api_key: Annotated[str | None, Header()] = None):
    clave = os.environ.get("APEX_API_KEY")
    if not clave:
        raise HTTPException(status_code=503, detail="Integración con APEX sin configurar")
    if x_api_key is None or not compare_digest(x_api_key.encode(), clave.encode()):
        raise HTTPException(status_code=401, detail="Credencial de APEX inválida")


@app.patch("/resenas/{id_viaje}/{id_pasajero}", dependencies=[Depends(verificar_apex)])
def editar_resena(
    id_viaje: int,
    id_pasajero: int,
    comentario: Annotated[str | None, Body(min_length=1)] = None,
    calificacion: Annotated[int | None, Body(ge=1, le=5)] = None,
):
    cambios = {}
    if comentario is not None:
        comentario = comentario.strip()
        if not comentario:
            raise HTTPException(status_code=422, detail="El comentario está vacío")
        cambios["comentario"] = comentario
    if calificacion is not None:
        cambios["calificacion"] = calificacion
    if not cambios:
        raise HTTPException(status_code=422, detail="Envía comentario o calificación")

    cambios["fecha_actualizacion"] = datetime.now(timezone.utc)
    coleccion = db["resenas_conductores"]
    identificador = {"id_viaje": id_viaje, "pasajero.id_pasajero": id_pasajero}
    resena = coleccion.find_one_and_update(
        {**identificador, "estado": {"$ne": "eliminada"}},
        {"$set": cambios},
        projection={"_id": 0},
        return_document=ReturnDocument.AFTER,
    )
    if resena is not None:
        return resena
    if coleccion.find_one(identificador, {"_id": 1}) is not None:
        raise HTTPException(status_code=409, detail="La reseña está eliminada")
    raise HTTPException(status_code=404, detail="Reseña no encontrada")


@app.get("/historial/{rol}/{id_usuario}", dependencies=[Depends(verificar_apex)])
def consultar_historial(
    rol: Literal["pasajero", "conductor"],
    id_usuario: int,
    ordenar_por: Literal["fecha", "calificacion"] = "fecha",
):
    campo_usuario = {
        "pasajero": "pasajero.id_pasajero",
        "conductor": "conductor.id_conductor",
    }[rol]
    orden = [("fecha_creacion", -1), ("_id", -1)]
    if ordenar_por == "calificacion":
        orden.insert(0, ("calificacion", -1))

    resenas = db["resenas_conductores"].find(
        {campo_usuario: id_usuario},
        {
            "_id": 0,
            "id_viaje": 1,
            "pasajero.id_pasajero": 1,
            "conductor.id_conductor": 1,
            "comentario": 1,
            "estado": 1,
            "calificacion": 1,
            "fecha_creacion": 1,
            "respuesta_conductor": 1,
            "auditoria_eliminacion": 1
        },
    ).sort(orden)
    historial = []
    for resena in resenas:
        resena["tiene_respuesta"] = bool(resena.get("respuesta_conductor"))
        historial.append(resena)
    return historial

class AccionResena(BaseModel):
    accion: Literal["retirar", "responder", "moderar"]
    id_usuario: int
    texto: str | None = None


@app.post(
    "/resenas/{id_viaje}/{id_pasajero}/accion",
    dependencies=[Depends(verificar_apex)]
)
def modificar_estado_o_respuesta(
    id_viaje: int,
    id_pasajero: int,
    datos: AccionResena
):
    coleccion = db["resenas_conductores"]
    ahora = datetime.now(timezone.utc)
    texto = (datos.texto or "").strip()

    filtro = {
        "id_viaje": id_viaje,
        "pasajero.id_pasajero": id_pasajero,
        "estado": {"$in": ["publicada", "destacada"]}
    }

    if datos.accion == "retirar":
        if datos.id_usuario != id_pasajero:
            raise HTTPException(403, "Solo el pasajero autor puede retirar la reseña")

        eliminado_por = "pasajero"
        motivo = "Retirada por su autor"

    else:
        filtro["conductor.id_conductor"] = datos.id_usuario

        if datos.accion == "responder":
            if not texto:
                raise HTTPException(422, "Escribe una respuesta")

            resultado = coleccion.update_one(
                filtro,
                [
                    {
                        "$set": {
                            "respuesta_conductor": {
                                "texto": {"$literal": texto},
                                "fecha_respuesta": ahora,
                                "editada": {
                                    "$ne": [
                                        {"$ifNull": ["$respuesta_conductor", None]},
                                        None
                                    ]
                                }
                            },
                            "fecha_actualizacion": ahora
                        }
                    }
                ]
            )

            if resultado.matched_count == 0:
                raise HTTPException(
                    409,
                    "La reseña no está disponible para este conductor"
                )

            return {"mensaje": "Respuesta guardada correctamente"}

        if not texto:
            raise HTTPException(422, "Escribe el motivo de eliminación")

        eliminado_por = "conductor"
        motivo = texto

    resultado = coleccion.update_one(
        filtro,
        {
            "$set": {
                "estado": "eliminada",
                "fecha_actualizacion": ahora,
                "auditoria_eliminacion": {
                    "eliminado_por": eliminado_por,
                    "motivo": motivo,
                    "fecha_eliminacion": ahora
                }
            }
        }
    )

    if resultado.matched_count == 0:
        raise HTTPException(
            409,
            "La reseña ya fue eliminada, no existe o no pertenece a esta cuenta"
        )

    return {"mensaje": "Reseña retirada correctamente"}
