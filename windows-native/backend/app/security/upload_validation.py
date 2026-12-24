"""Validation of uploaded files: size, declared MIME type and real content."""
from __future__ import annotations

import io
import json

from fastapi import UploadFile

from ..config import get_settings
from .path_validation import sanitize_filename


class UploadError(Exception):
    def __init__(self, code: str, message: str, status: int = 400, details=None):
        super().__init__(message)
        self.code, self.message, self.status, self.details = code, message, status, details


async def _read_capped(file: UploadFile, limit: int) -> bytes:
    data = bytearray()
    while chunk := await file.read(64 * 1024):
        data.extend(chunk)
        if len(data) > limit:
            raise UploadError("FILE_TOO_LARGE", f"File exceeds the {limit // (1024 * 1024)} MB limit", 413)
    if not data:
        raise UploadError("EMPTY_FILE", "Uploaded file is empty")
    return bytes(data)


async def validate_paper(file: UploadFile) -> tuple[bytes, str, int]:
    s = get_settings()
    if file.content_type not in ("application/pdf", "application/x-pdf"):
        raise UploadError("UNSUPPORTED_MEDIA_TYPE", "Paper must be uploaded as application/pdf", 415)
    data = await _read_capped(file, s.max_paper_bytes)
    if not data.startswith(b"%PDF-"):
        raise UploadError("INVALID_PDF", "File content is not a PDF (missing %PDF- header)", 415)
    import pymupdf

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as e:
        raise UploadError("INVALID_PDF", "PDF could not be opened", 415, str(type(e).__name__)) from e
    try:
        if doc.needs_pass:
            raise UploadError("ENCRYPTED_PDF", "Password-protected PDFs are not supported", 415)
        pages = doc.page_count
        if pages < 1 or pages > s.max_paper_pages:
            raise UploadError("PDF_PAGE_LIMIT", f"PDF must have 1-{s.max_paper_pages} pages (got {pages})", 413)
    finally:
        doc.close()
    return data, sanitize_filename(file.filename or "paper.pdf", "paper.pdf"), pages


_DATASET_EXT = {".csv": {"text/csv", "application/csv", "text/plain", "application/vnd.ms-excel"},
                ".json": {"application/json"},
                ".npy": {"application/octet-stream", "application/x-npy"},
                ".npz": {"application/octet-stream", "application/zip", "application/x-npz"}}


class DatasetInvalid(ValueError):
    pass


def _check_npy(data: bytes, where: str = "file") -> dict:
    """Structural NumPy check without pickle: header parses, dtype has no Python objects, payload length is exact."""
    import numpy as np
    from numpy.lib import format as npf

    if not data.startswith(b"\x93NUMPY"):
        raise DatasetInvalid(f"{where}: missing NumPy magic header")
    bio = io.BytesIO(data)
    try:
        major, minor = npf.read_magic(bio)
        if (major, minor) == (1, 0):
            shape, fortran, dtype = npf.read_array_header_1_0(bio)
        elif major in (2, 3):
            shape, fortran, dtype = npf.read_array_header_2_0(bio)
        else:
            raise DatasetInvalid(f"{where}: unsupported .npy format version {major}.{minor}")
    except DatasetInvalid:
        raise
    except Exception as e:  # header is attacker-controlled; any parse failure is invalid data
        raise DatasetInvalid(f"{where}: unreadable .npy header ({type(e).__name__})") from None
    if dtype.hasobject:
        raise DatasetInvalid(f"{where}: object/pickled arrays are not allowed")
    count = 1
    for dim in shape:
        if not isinstance(dim, int) or dim < 0:
            raise DatasetInvalid(f"{where}: invalid shape {shape!r}")
        count *= dim
    if count == 0:
        raise DatasetInvalid(f"{where}: array is empty (shape {shape})")
    expected = bio.tell() + count * dtype.itemsize
    if len(data) != expected:
        raise DatasetInvalid(f"{where}: payload is {len(data)} bytes but header {shape}/{dtype} requires {expected}")
    arr = np.load(io.BytesIO(data), allow_pickle=False)  # final decode with pickle disabled
    return {"shape": list(arr.shape), "dtype": str(arr.dtype)}


def validate_dataset_bytes(data: bytes, ext: str, *, limit: int, decompressed_limit: int) -> dict:
    """Pure validation of dataset content. Returns a short structural summary or raises DatasetInvalid."""
    import csv
    import zipfile

    if len(data) > limit:
        raise DatasetInvalid(f"dataset is {len(data)} bytes; the limit is {limit}")
    if ext == ".csv":
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise DatasetInvalid("CSV is not valid UTF-8") from None
        if "\x00" in text:
            raise DatasetInvalid("CSV contains binary (NUL) content")
        try:
            rows = [r for r in csv.reader(io.StringIO(text, newline=""), strict=True) if any(c.strip() for c in r)]
        except csv.Error as e:
            raise DatasetInvalid(f"CSV is malformed: {e}") from None
        if len(rows) < 2:
            raise DatasetInvalid("CSV needs a header row and at least one data row")
        width = len(rows[0])
        if width < 1 or any(not h.strip() for h in rows[0]):
            raise DatasetInvalid("CSV header has empty column names")
        bad = next((i for i, r in enumerate(rows[1:], start=2) if len(r) != width), None)
        if bad is not None:
            raise DatasetInvalid(f"CSV row {bad} has a different number of columns than the header ({width})")
        return {"format": "csv", "columns": width, "rows": len(rows) - 1}
    if ext == ".json":
        def reject_constant(c):
            raise DatasetInvalid(f"JSON contains non-standard constant {c}")
        try:
            obj = json.loads(data.decode("utf-8-sig"), parse_constant=reject_constant)
        except DatasetInvalid:
            raise
        except (UnicodeDecodeError, ValueError, RecursionError) as e:
            raise DatasetInvalid(f"JSON is invalid: {type(e).__name__}") from None
        if not isinstance(obj, (dict, list)) or not obj:
            raise DatasetInvalid("JSON top level must be a non-empty object or array")
        return {"format": "json", "top_level": type(obj).__name__, "length": len(obj)}
    if ext == ".npy":
        return {"format": "npy", **_check_npy(data)}
    if ext == ".npz":
        if not data.startswith(b"PK"):
            raise DatasetInvalid("not a zip/npz container")
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise DatasetInvalid("corrupt npz container") from None
        with z:
            infos = z.infolist()
            if not infos:
                raise DatasetInvalid("npz contains no arrays")
            if sum(i.file_size for i in infos) > decompressed_limit:
                raise DatasetInvalid(f"npz decompresses beyond {decompressed_limit} bytes")
            arrays = {}
            for i in infos:
                n = i.filename
                if not n.endswith(".npy") or "/" in n or "\\" in n or n.startswith(".") or i.is_dir():
                    raise DatasetInvalid(f"npz member {n!r} is not a plain .npy array")
                with z.open(i) as fh:  # bounded read: never trust the declared size alone
                    raw = fh.read(decompressed_limit + 1)
                if len(raw) > decompressed_limit:
                    raise DatasetInvalid("npz member decompresses beyond the limit")
                arrays[n[:-4]] = _check_npy(raw, where=f"member {n}")
        return {"format": "npz", "arrays": arrays}
    raise DatasetInvalid(f"unsupported dataset type {ext}")


def dataset_sandbox_name(name: str) -> str:
    """Name under which the dataset is mounted as data/<name> in the sandbox; must satisfy the sandbox path policy."""
    from .path_validation import UnsafePathError, normalize_relative_path

    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    try:
        normalize_relative_path(f"data/{name}")
        return name
    except UnsafePathError:
        return f"dataset{ext}"


async def validate_dataset(file: UploadFile) -> tuple[bytes, str]:
    s = get_settings()
    name = sanitize_filename(file.filename or "dataset.csv", "dataset.csv")
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in _DATASET_EXT:
        raise UploadError("UNSUPPORTED_DATASET_TYPE", f"Dataset extension must be one of {sorted(_DATASET_EXT)}", 415)
    if file.content_type not in _DATASET_EXT[ext]:
        raise UploadError("UNSUPPORTED_MEDIA_TYPE", f"MIME type {file.content_type!r} invalid for {ext}", 415)
    limit = s.dataset_limit_bytes
    data = bytearray()
    while chunk := await file.read(64 * 1024):
        data.extend(chunk)
        if len(data) > limit:
            raise UploadError("DATASET_TOO_LARGE",
                              f"Dataset exceeds {limit} bytes, the largest size the execution sandbox can receive "
                              f"alongside generated code", 413,
                              {"limit_bytes": limit, "sandbox_input_limit_bytes": s.sandbox_max_upload_bytes,
                               "reserved_for_code_bytes": s.sandbox_code_reserve_bytes})
    if not data:
        raise UploadError("EMPTY_FILE", "Uploaded file is empty")
    try:
        validate_dataset_bytes(bytes(data), ext, limit=limit, decompressed_limit=s.max_dataset_decompressed_bytes)
    except DatasetInvalid as e:
        raise UploadError("INVALID_DATASET", f"Dataset content invalid: {e}", 415, {"format": ext.lstrip("."), "reason": str(e)}) from None
    return bytes(data), dataset_sandbox_name(name)
