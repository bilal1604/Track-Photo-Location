#!/usr/bin/env python3
import sys
import os
from datetime import datetime
from PIL import Image
from PIL.ExifTags import TAGS, GPSTAGS
from contextlib import redirect_stderr

# Opsional: tambahkan dukungan HEIC (bila diperlukan, install pillow-heif)
try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass  # HEIC tidak didukung; hanya JPEG/PNG/DLL


def rational_to_float(value):
    """Konversi nilai rational (tuple (num, den)) ke float."""
    if isinstance(value, tuple) and len(value) == 2:
        try:
            return float(value[0]) / float(value[1])
        except (ZeroDivisionError, ValueError, TypeError):
            return float('nan')
    return float(value)


def dms_to_decimal(dms, ref):
    """Konversi format DMS (Degrees, Minutes, Seconds) ke desimal."""
    try:
        degrees = rational_to_float(dms[0]) if len(dms) > 0 else 0.0
        minutes = rational_to_float(dms[1]) if len(dms) > 1 else 0.0
        seconds = rational_to_float(dms[2]) if len(dms) > 2 else 0.0
        decimal = degrees + (minutes / 60.0) + (seconds / 3600.0)
        if ref.upper() in ["S", "W"]:
            decimal = -decimal
        return decimal
    except Exception as e:
        print(f"[Peringatan] Error konversi DMS: {e}")
        return None


def safe_get(exif, key, default=None):
    """Ambil nilai dari dict dengan penanganan aman."""
    val = exif.get(key, default)
    if isinstance(val, bytes):
        try:
            return val.decode('utf-8', errors='ignore')
        except Exception:
            return str(val)
    return val


def parse_datetime(exif_dt):
    """Parsing string EXIF DateTime ke objek datetime."""
    if not exif_dt or not isinstance(exif_dt, str):
        return None
    try:
        # Format EXIF: "2024:08:15 14:30:45"
        return datetime.strptime(exif_dt, "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None


def extract_gps(exif):
    """Ekstrak data GPS dari EXIF, termasuk ketinggian & timestamp GPS."""
    gps_info = exif.get("GPSInfo")
    if not gps_info:
        return None

    gps_data = {}
    for key, val in gps_info.items():
        name = GPSTAGS.get(key, key)
        gps_data[name] = val

    try:
        lat = dms_to_decimal(gps_data.get("GPSLatitude"), gps_data.get("GPSLatitudeRef"))
        lon = dms_to_decimal(gps_data.get("GPSLongitude"), gps_data.get("GPSLongitudeRef"))

        if lat is None or lon is None:
            return None

        altitude = None
        alt_ref = gps_data.get("GPSAltitudeRef", 0)  # 0 = above sea level, 1 = below
        if "GPSAltitude" in gps_data:
            alt = rational_to_float(gps_data["GPSAltitude"])
            if alt_ref == 1:
                alt = -alt
            altitude = alt

        # GPS timestamp (jika tersedia)
        gps_time = None
        if "GPSTimeStamp" in gps_data and "GPSDateStamp" in gps_data:
            try:
                h, m, s = gps_data["GPSTimeStamp"]
                h = int(rational_to_float(h))
                m = int(rational_to_float(m))
                s = float(rational_to_float(s))
                date_str = gps_data["GPSDateStamp"]
                gps_time_str = f"{date_str} {h:02d}:{m:02d}:{s:05.2f}"
                gps_time = datetime.strptime(gps_time_str, "%Y:%m:%d %H:%M:%S.%f")
            except Exception as e:
                pass  # abaikan error parsing waktu GPS

        return {
            "latitude": lat,
            "longitude": lon,
            "altitude": altitude,
            "gps_time": gps_time
        }

    except Exception as e:
        print(f"[Error] Gagal ekstrak GPS: {e}")
        return None


def main():
    if len(sys.argv) < 2:
        print("Gunakan: python app.py <nama_foto>")
        print("Contoh: python app.py foto.jpg")
        return

    path = sys.argv[1]
    if not os.path.isfile(path):
        print(f"❌ File tidak ditemukan: {path}")
        return

    print(f"🔍 Memproses: {os.path.basename(path)}")

    # Supress warning dari Pillow (seperti 'Suspicious ...' atau 'UserWarning')
    with open(os.devnull, "w") as fnull, redirect_stderr(fnull):
        try:
            img = Image.open(path)
            exif_raw = img._getexif()
        except Exception as e:
            print(f"❌ Gagal membuka/membaca gambar: {e}")
            return

    if not exif_raw:
        print("ℹ️  Tidak ada metadata EXIF pada file ini.")
        return

    exif = {}
    for tag_id, value in exif_raw.items():
        tag = TAGS.get(tag_id, tag_id)
        exif[tag] = value

    # Ekstrak GPS
    gps = extract_gps(exif)

    # Info dasar
    model = safe_get(exif, "Model", "Tidak diketahui")
    make = safe_get(exif, "Make", "Tidak diketahui")
    date_taken = parse_datetime(safe_get(exif, "DateTimeOriginal"))
    if not date_taken:
        date_taken = parse_datetime(safe_get(exif, "DateTime"))

    print("\n📷 Info Kamera:")
    print(f"  Merek   : {make}")
    print(f"  Model   : {model}")
    if date_taken:
        print(f"  Diambil : {date_taken.strftime('%A, %d %B %Y pukul %H:%M:%S')}")

    print("\n📍 Lokasi:")
    if gps:
        lat, lon = gps["latitude"], gps["longitude"]
        print(f"  Latitude  : {lat:.6f}°")
        print(f"  Longitude : {lon:.6f}°")
        if gps["altitude"] is not None:
            print(f"  Ketinggian: {gps['altitude']:.1f} meter")
        if gps["gps_time"]:
            print(f"  Waktu GPS : {gps['gps_time'].strftime('%d/%m/%Y %H:%M:%S UTC')}")
        print(f"\n🌐 Buka di Google Maps: https://www.google.com/maps?q={lat:.6f},{lon:.6f}")
    else:
        print("  ❌ Tidak ada data lokasi (GPS) dalam foto ini.")
        print("  💡 Pastikan GPS diaktifkan saat mengambil foto, dan metadata tidak dihapus.")

    # Info tambahan opsional
    software = safe_get(exif, "Software")
    if software and software.lower() not in ["", "none", "unknown"]:
        print(f"\n🛠️  Diedit dengan: {software}")


if __name__ == "__main__":
    main()