"""EXIF 提取回归。

背景：Pillow 13 移除了私有 `Image._getexif`。原实现用
`getattr(img, "_getexif", lambda: None)()` —— 升级后不报错、不抛异常，
只是静默返回 None，EXIF 时间与 GPS 全部丢失，而当时这条路径没有任何测试。
本文件守住「时间与 GPS 仍然取得到」以及「异常字节安全兜底」。
"""
import io

from PIL import Image

from app.utils.exif import extract_exif


def _jpeg_with_exif(
    dt: str | None = '2026:12:01 10:20:30',
    lat_ref: str = 'N',
    lat: tuple = (30.0, 15.0, 30.0),
    lng_ref: str = 'E',
    lng: tuple = (120.0, 10.0, 0.0),
) -> bytes:
    img = Image.new('RGB', (16, 16), 'white')
    exif = img.getexif()
    if dt is not None:
        exif[0x0132] = dt  # DateTime
    if lat is not None:
        gps = exif.get_ifd(0x8825)  # GPSInfo 子 IFD
        gps[1] = lat_ref
        gps[2] = lat
        gps[3] = lng_ref
        gps[4] = lng
    buf = io.BytesIO()
    img.save(buf, format='JPEG', exif=exif)
    return buf.getvalue()


def test_extract_datetime_and_gps():
    out = extract_exif(_jpeg_with_exif())
    assert out['datetime'] is not None
    assert out['datetime'].strftime('%Y-%m-%d %H:%M:%S') == '2026-12-01 10:20:30'
    # 30°15'30" = 30.258333；120°10'0" = 120.166667
    assert out['gps'] == '30.258333,120.166667'


def test_south_west_become_negative():
    out = extract_exif(_jpeg_with_exif(lat_ref='S', lat=(30.0, 0.0, 0.0), lng_ref='W', lng=(120.0, 0.0, 0.0)))
    assert out['gps'] == '-30.000000,-120.000000'


def test_no_exif_returns_empty():
    buf = io.BytesIO()
    Image.new('RGB', (8, 8), 'white').save(buf, format='JPEG')
    assert extract_exif(buf.getvalue()) == {'datetime': None, 'gps': None}


def test_invalid_bytes_returns_empty():
    assert extract_exif(b'not-an-image') == {'datetime': None, 'gps': None}
