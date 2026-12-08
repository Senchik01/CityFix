"""Image and map-shape validation for report submissions."""
import json
import uuid

from fastapi import HTTPException, UploadFile

from .database import UPLOADS

MAX_IMAGE = 5 * 1024 * 1024


async def save_image(image: UploadFile):
    extension = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}.get(image.content_type)
    if not extension:
        raise HTTPException(400, "Only JPEG, PNG or WebP images are allowed")
    data = await image.read(MAX_IMAGE + 1)
    if len(data) > MAX_IMAGE:
        raise HTTPException(413, "Maximum image size is 5 MB")
    image_format = (
        "jpeg" if data.startswith(bytes.fromhex("ffd8ff"))
        else "png" if data.startswith(bytes.fromhex("89504e470d0a1a0a"))
        else "webp" if len(data) > 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
        else None
    )
    if image_format not in ("jpeg", "png", "webp") or (image_format == "jpeg" and extension != ".jpg") or (image_format == "png" and extension != ".png") or (image_format == "webp" and extension != ".webp"):
        raise HTTPException(400, "Invalid image file")
    filename = f"{uuid.uuid4().hex}{extension}"
    (UPLOADS / filename).write_bytes(data)
    return f"/uploads/{filename}"


def parse_shape(raw: str | None):
    """Validate the shape JSON sent by the client. None means a plain point."""
    if not raw:
        return None
    try:
        shape = json.loads(raw)
        shape_type = shape.get("type")
        if shape_type == "circle":
            radius = float(shape["radius"])
            if not 5 <= radius <= 3000:
                raise ValueError
            return {"type": "circle", "radius": radius}
        if shape_type == "line":
            points = shape["points"]
            if not isinstance(points, list) or not 2 <= len(points) <= 200:
                raise ValueError
            clean = []
            for point in points:
                latitude, longitude = float(point[0]), float(point[1])
                if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                    raise ValueError
                clean.append([latitude, longitude])
            return {"type": "line", "points": clean}
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        pass
    raise HTTPException(400, "Invalid shape")