"""图片 EXIF 提取（时间 / GPS），失败安全返回空（纯函数，IO 仅读内存字节）。"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from app.core.config import settings


def _ratio(value) -> float:
    """把 EXIF 有理数转成 float。

    两种形态都要兼容：Pillow 13 的 `get_ifd()` 返回 IFDRational（直接可转 float），
    旧接口 `_getexif()` 返回 (分子, 分母) 二元组。
    """
    if isinstance(value, (tuple, list)):
        return float(value[0]) / float(value[1])
    return float(value)


def _to_degrees(value) -> Optional[float]:
    """将 EXIF GPS 的 (度,分,秒) 转为十进制度数。"""
    try:
        return _ratio(value[0]) + _ratio(value[1]) / 60.0 + _ratio(value[2]) / 3600.0
    except Exception:
        return None


def extract_exif(image_bytes: bytes) -> dict:
    """提取 EXIF 时间与 GPS。

    返回 {"datetime": datetime|None, "gps": "lat,lng"|None}；解析失败均返回 None。
    """
    result: dict = {"datetime": None, "gps": None}
    try:
        from PIL import Image
        from PIL.ExifTags import GPSTAGS, TAGS

        img = Image.open(__import__("io").BytesIO(image_bytes))
        # 用公开 API getexif()：私有 `_getexif` 在 Pillow 13.0 已被移除，
        # 原先 `getattr(img, "_getexif", lambda: None)()` 会静默返回 None，
        # 导致时间/GPS 全部为空且不报错（升级 Pillow 时极易漏掉）。
        exif = img.getexif()
        if not exif:
            return result

        exif_dict = {TAGS.get(k, k): v for k, v in exif.items()}

        # 时间
        dt_raw = exif_dict.get("DateTimeOriginal") or exif_dict.get("DateTime")
        if dt_raw:
            try:
                result["datetime"] = datetime.strptime(str(dt_raw), "%Y:%m:%d %H:%M:%S")
            except Exception:
                result["datetime"] = None

        # GPS：GPSInfo 是子 IFD，公开 API 需通过 get_ifd 取（父 IFD 里只有偏移量）
        try:
            gps_info = exif.get_ifd(0x8825)
        except Exception:
            gps_info = None
        if gps_info and isinstance(gps_info, dict):
            gps = {GPSTAGS.get(k, k): v for k, v in gps_info.items()}
            lat = _to_degrees(gps.get("GPSLatitude"))
            lng = _to_degrees(gps.get("GPSLongitude"))
            if lat is not None and lng is not None:
                if gps.get("GPSLatitudeRef") == "S":
                    lat = -lat
                if gps.get("GPSLongitudeRef") == "W":
                    lng = -lng
                result["gps"] = f"{lat:.6f},{lng:.6f}"
    except Exception:
        # 任何解析异常均兜底为空，不阻塞发布
        return {"datetime": None, "gps": None}
    return result
