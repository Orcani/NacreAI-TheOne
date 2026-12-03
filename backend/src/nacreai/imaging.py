import hashlib
import io
import warnings
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from skimage.color import rgb2hsv, rgb2lab, rgb2gray
from skimage.feature import graycomatrix, graycoprops, local_binary_pattern


SUPPORTED_FORMATS = {"JPEG", "PNG", "TIFF", "WEBP", "BMP"}
MAX_FEATURE_SIDE = 1024


class ImageValidationError(ValueError):
    """Raised when an uploaded or discovered file is not a supported image."""


@dataclass(frozen=True)
class DecodedImage:
    rgb: np.ndarray
    width: int
    height: int
    image_format: str
    sha256: str


def decode_image(source: bytes | str | Path | BinaryIO, max_pixels: int) -> DecodedImage:
    if isinstance(source, bytes):
        raw = source
        image_source: bytes | str | Path | BinaryIO = io.BytesIO(raw)
    elif isinstance(source, (str, Path)):
        path = Path(source)
        raw = path.read_bytes()
        image_source = io.BytesIO(raw)
    else:
        position = source.tell() if source.seekable() else None
        raw = source.read()
        if position is not None:
            source.seek(position)
        image_source = io.BytesIO(raw)

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(image_source) as opened:
                image_format = (opened.format or "").upper()
                if image_format not in SUPPORTED_FORMATS:
                    raise ImageValidationError(f"Unsupported image format: {image_format or 'unknown'}")
                if opened.width * opened.height > max_pixels:
                    raise ImageValidationError(f"Image exceeds the {max_pixels:,}-pixel limit")
                oriented = ImageOps.exif_transpose(opened).convert("RGB")
                rgb = np.asarray(oriented, dtype=np.uint8)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ImageValidationError("File is not a valid, safely decodable image") from exc

    height, width = rgb.shape[:2]
    return DecodedImage(
        rgb=rgb,
        width=width,
        height=height,
        image_format=image_format,
        sha256=hashlib.sha256(raw).hexdigest(),
    )


def _bounded_rgb(rgb: np.ndarray) -> np.ndarray:
    height, width = rgb.shape[:2]
    scale = min(1.0, MAX_FEATURE_SIDE / max(height, width))
    if scale < 1:
        image = Image.fromarray(rgb).resize(
            (max(1, round(width * scale)), max(1, round(height * scale))),
            Image.Resampling.BILINEAR,
        )
        return np.asarray(image, dtype=np.uint8)
    return rgb


def extract_features(rgb: np.ndarray) -> dict[str, object]:
    """Compute reproducible descriptive image features, not biological evidence."""
    small = _bounded_rgb(rgb)
    normalized = small.astype(np.float32) / 255.0
    hsv = rgb2hsv(normalized)
    lab = rgb2lab(normalized)
    gray = rgb2gray(normalized)
    gray_u8 = np.clip(gray * 255, 0, 255).astype(np.uint8)

    features: dict[str, object] = {
        "color": {
            "rgb_mean": normalized.mean(axis=(0, 1)).round(6).tolist(),
            "rgb_std": normalized.std(axis=(0, 1)).round(6).tolist(),
            "hsv_mean": hsv.mean(axis=(0, 1)).round(6).tolist(),
            "lab_mean": lab.mean(axis=(0, 1)).round(6).tolist(),
            "brightness_mean": float(gray.mean()),
            "brightness_std": float(gray.std()),
            "saturation_mean": float(hsv[:, :, 1].mean()),
            "rgb_histogram": [
                np.histogram(normalized[:, :, channel], bins=16, range=(0, 1))[0].tolist()
                for channel in range(3)
            ],
        },
        "texture": {},
        "frequency": {},
    }

    # Quantize before GLCM to keep computation bounded and deterministic.
    quantized = (gray_u8 // 16).astype(np.uint8)
    glcm = graycomatrix(
        quantized,
        distances=[1, 3],
        angles=[0, np.pi / 4, np.pi / 2, 3 * np.pi / 4],
        levels=16,
        symmetric=True,
        normed=True,
    )
    texture = features["texture"]
    assert isinstance(texture, dict)
    texture["glcm"] = {
        name: float(graycoprops(glcm, name).mean())
        for name in ("contrast", "homogeneity", "energy", "correlation")
    }
    lbp = local_binary_pattern(gray_u8, P=8, R=1, method="uniform")
    lbp_hist = np.histogram(lbp, bins=10, range=(0, 10), density=True)[0]
    texture["lbp_histogram"] = lbp_hist.round(6).tolist()
    probabilities = np.bincount(quantized.ravel(), minlength=16) / quantized.size
    nonzero_probabilities = probabilities[probabilities > 0]
    texture["entropy_bits"] = float(-np.sum(nonzero_probabilities * np.log2(nonzero_probabilities)))

    centered = gray - gray.mean()
    spectrum = np.fft.fftshift(np.fft.fft2(centered))
    magnitude = np.abs(spectrum)
    power = magnitude**2
    rows, cols = gray.shape
    y, x = np.ogrid[:rows, :cols]
    radius = np.sqrt(((y - rows / 2) / max(rows, 1)) ** 2 + ((x - cols / 2) / max(cols, 1)) ** 2)
    total_power = float(power.sum())
    frequency = features["frequency"]
    assert isinstance(frequency, dict)
    frequency["log_magnitude_mean"] = float(np.log1p(magnitude).mean())
    frequency["low_frequency_power_fraction"] = (
        float(power[radius < 0.1].sum() / total_power) if total_power > 0 else 0.0
    )
    frequency["high_frequency_power_fraction"] = (
        float(power[radius >= 0.1].sum() / total_power) if total_power > 0 else 0.0
    )
    return features


def image_metadata(decoded: DecodedImage) -> dict[str, object]:
    return {
        "width": decoded.width,
        "height": decoded.height,
        "format": decoded.image_format,
        "sha256": decoded.sha256,
    }

