"""Bounded local parsing, used only with explicitly supplied bytes."""

import csv
import io
import zipfile
from pathlib import PurePosixPath

MAX_SIZE = 10 * 1024 * 1024
MAX_ROWS = 10000


def read_csv(data):
    if len(data) > MAX_SIZE:
        raise ValueError("파일 크기 초과")
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    keys = reader.fieldnames or []
    if not keys or any(not k.strip() for k in keys) or len(keys) != len(set(keys)):
        raise ValueError("CSV 헤더 오류")
    rows = []
    for row in reader:
        rows.append(row)
        if len(rows) > MAX_ROWS:
            raise ValueError("CSV 행 제한 초과")
    if len(rows) > MAX_ROWS or any(None in r or None in r.values() for r in rows):
        raise ValueError("CSV 행 또는 열 오류")
    return rows


def validate_xlsx(data):
    if len(data) > MAX_SIZE:
        raise ValueError("파일 크기 초과")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        files = z.infolist()
        if len(files) > 1000 or sum(f.file_size for f in files) > 30 * MAX_SIZE:
            raise ValueError("압축 크기 초과")
        for f in files:
            p = PurePosixPath(f.filename)
            if (
                p.is_absolute()
                or ".." in p.parts
                or "\\" in f.filename
                or f.filename.lower().endswith("vbaproject.bin")
            ):
                raise ValueError("허용되지 않은 압축 항목")
        if "[Content_Types].xml" not in z.namelist():
            raise ValueError("XLSX 형식 오류")
