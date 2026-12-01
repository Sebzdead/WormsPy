"""Target estimators (ADR 0008): one frame in, the tracked point out, or "nothing plausible".

- DarkObject: the worm's silhouette in brightfield. Subtracting a heavily blurred background
  flattens uneven illumination, leaving a *contrast* image: how much darker each pixel is than
  its surroundings. The threshold is automatic by default: Otsu's method on the contrast image
  (it adapts to the worm's contrast, e.g. a pale L1 larva vs. an adult), never below k·noise
  (so a frame without a worm doesn't split noise into a phantom). A fixed contrast can be set
  instead. The largest blob big enough to be a worm wins; its centroid is the tracked point.
- BrightWorm: bright worm on a dark background in brightfield (ported from WormsPy v1's
  `Thresh_Light_Background`). Enhances local contrast with CLAHE, extracts an Otsu core,
  confirms and grows Canny edges from that core, closes and fills the largest boundary contour,
  opens to remove spurs, and takes the largest connected component's centroid.
- BrightMarker: the brightest fluorescent object. The threshold is set from the frame's own
  noise level (median + k·MAD), so a noise-only frame yields nothing instead of a phantom
  target. The tracked point is the intensity-weighted centroid (sub-pixel).

Parameters are in pixels, and the defaults suit the rig's ~0.75 µm/px sampling. Estimators are
pure and stateless: temporal logic (plausibility, lost target) lives in the tracking controller.
"""

from dataclasses import dataclass

import cv2
import numpy as np

MAD_TO_SIGMA = 1.4826
POLARITIES = ("dark", "bright")


@dataclass(frozen=True)
class Estimate:
    point_px: tuple[float, float] | None   # (x, y) in full-resolution pixels; None = no target
    area_px: float = 0.0
    mask: np.ndarray | None = None         # full-resolution bool mask, for the overlay
    mapped: bool = False                   # mapped from the other camera, not measured here
    threshold: float | None = None         # the threshold used, for tuning (estimator units)


NOTHING = Estimate(point_px=None)


def _smooth_background(image: np.ndarray, sigma_px: float) -> np.ndarray:
    """A very wide Gaussian blur, computed at a coarse scale and upsampled.

    The result is smooth by construction, so computing it on an image shrunk by ~sigma/4 loses
    nothing and is far cheaper than blurring at full size.
    """
    factor = max(1, int(sigma_px / 4))
    height, width = image.shape
    coarse = cv2.resize(image, (max(1, width // factor), max(1, height // factor)),
                        interpolation=cv2.INTER_AREA)
    coarse = cv2.GaussianBlur(coarse, (0, 0), sigma_px / factor)
    return cv2.resize(coarse, (width, height), interpolation=cv2.INTER_LINEAR)


@dataclass(frozen=True)
class DarkObject:
    name = "dark_object"
    threshold: float | None = None       # grey levels darker/brighter than background; None = auto
    k_sigma: float = 4.0                 # the automatic threshold is never below k · noise
    background_sigma_px: float = 150.0   # much larger than the worm's width
    min_area_px: float = 3000.0          # smaller blobs are debris, not a worm
    max_area_px: float | None = None
    downsample: int = 2
    polarity: str = "dark"               # "dark" (dark on bright) or "bright" (bright on dark)

    def contrast_threshold(self, contrast: np.ndarray) -> float:
        """The fixed threshold, or Otsu's on the contrast image floored at k · noise."""
        if self.threshold is not None:
            return self.threshold
        sample = contrast[::2, ::2]
        median = float(np.median(sample))
        noise = float(np.median(np.abs(sample - median))) * MAD_TO_SIGMA
        peak = float(np.max(sample))
        scale = 255.0 / peak if peak > 255.0 else 1.0
        otsu_u8, _ = cv2.threshold(np.clip(sample * scale, 0, 255).astype(np.uint8), 0, 255,
                                   cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return max(float(otsu_u8) / scale, median + self.k_sigma * max(noise, 0.5))

    def __call__(self, image: np.ndarray) -> Estimate:
        height, width = image.shape[:2]
        ds = self.downsample
        small = cv2.resize(image.astype(np.float32), (width // ds, height // ds),
                           interpolation=cv2.INTER_AREA)
        bg = _smooth_background(small, self.background_sigma_px / ds)
        contrast = (bg - small) if self.polarity == "dark" else (small - bg)
        threshold = self.contrast_threshold(contrast)
        mask = (contrast > threshold).astype(np.uint8)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        count, labels, stats, centroids = cv2.connectedComponentsWithStats(mask)
        best, best_area = None, 0.0
        for label in range(1, count):
            area = stats[label, cv2.CC_STAT_AREA] * ds * ds
            if area < self.min_area_px or (self.max_area_px and area > self.max_area_px):
                continue
            if area > best_area:
                best, best_area = label, area
        if best is None:
            return Estimate(point_px=None, threshold=threshold)
        cx, cy = centroids[best]
        full_mask = cv2.resize((labels == best).astype(np.uint8), (width, height),
                               interpolation=cv2.INTER_NEAREST).astype(bool)
        # a pixel's centre at small index i sits at full-resolution coordinate ds*i + (ds-1)/2
        point = (float(cx * ds + (ds - 1) / 2), float(cy * ds + (ds - 1) / 2))
        return Estimate(point_px=point, area_px=float(best_area), mask=full_mask,
                        threshold=threshold)


def _to_uint8(image: np.ndarray) -> np.ndarray:
    """Convert an arbitrary-depth grayscale image to uint8 for CLAHE and Canny."""
    if image.dtype == np.uint8:
        return image
    arr = image.astype(np.float32)
    lo, hi = float(arr.min()), float(arr.max())
    if hi <= lo:
        return np.zeros(image.shape[:2], dtype=np.uint8)
    return np.clip((arr - lo) * (255.0 / (hi - lo)), 0, 255).astype(np.uint8)


def _largest_component(
    binary: np.ndarray,
) -> tuple[np.ndarray | None, int, tuple[float, float] | None]:
    """Return (uint8 255-mask, area_px, (cx, cy)) for the largest 8-connected foreground blob."""
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(binary)
    if count <= 1:
        return None, 0, None
    best = int(np.argmax(stats[1:, cv2.CC_STAT_AREA])) + 1
    mask = np.where(labels == best, np.uint8(255), np.uint8(0))
    cx, cy = centroids[best]
    return mask, int(stats[best, cv2.CC_STAT_AREA]), (float(cx), float(cy))


@dataclass(frozen=True)
class BrightWorm:
    """Bright worm on a dark background via CLAHE, Otsu core, and Canny edge-guided fill."""

    name = "bright_worm"
    downsample: int = 2
    clahe_clip_limit: float = 2.0
    clahe_grid_size: int = 8
    canny_low: float = 10.0
    canny_high: float = 70.0
    edge_grow_iterations: int = 50
    boundary_dilate_iterations: int = 10
    min_area_px: float = 3000.0
    max_area_px: float | None = None

    def __call__(self, image: np.ndarray) -> Estimate:
        height, width = image.shape[:2]
        ds = self.downsample
        small = cv2.resize(
            _to_uint8(image),
            (max(1, width // ds), max(1, height // ds)),
            interpolation=cv2.INTER_AREA,
        )

        clahe = cv2.createCLAHE(
            clipLimit=self.clahe_clip_limit,
            tileGridSize=(self.clahe_grid_size, self.clahe_grid_size),
        )
        enhanced = clahe.apply(small)
        otsu_thresh, core = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        kernel_big = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
        core_dilated_big = cv2.dilate(core, kernel_big, iterations=10)
        worm_region, _, _ = _largest_component(core_dilated_big)
        if worm_region is not None:
            core = cv2.bitwise_and(core, worm_region)

        edges = cv2.Canny(enhanced, self.canny_low, self.canny_high)
        confirmed = cv2.bitwise_and(core, edges)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        confirmed_grown = cv2.dilate(confirmed, kernel, iterations=self.edge_grow_iterations)
        extended = cv2.bitwise_and(confirmed_grown, edges)
        boundary = cv2.bitwise_or(confirmed, extended)
        boundary = cv2.dilate(boundary, kernel, iterations=self.boundary_dilate_iterations)

        largest_boundary, _, _ = _largest_component(boundary)
        if largest_boundary is not None:
            boundary = largest_boundary

        kernel_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
        boundary = cv2.morphologyEx(boundary, cv2.MORPH_CLOSE, kernel_close, iterations=3)
        contours, _ = cv2.findContours(boundary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if contours:
            largest_contour = max(contours, key=cv2.contourArea)
            solid = np.zeros_like(boundary)
            cv2.drawContours(solid, [largest_contour], -1, 255, -1)
        else:
            solid = boundary.copy()

        solid = cv2.morphologyEx(solid, cv2.MORPH_OPEN, kernel, iterations=5)
        final_mask, area_small, centroid = _largest_component(solid)
        if final_mask is None or centroid is None:
            return Estimate(point_px=None, threshold=float(otsu_thresh))

        area_px = float(area_small * ds * ds)
        if area_px < self.min_area_px or (self.max_area_px is not None and area_px > self.max_area_px):
            return Estimate(point_px=None, threshold=float(otsu_thresh))

        full_mask = cv2.resize(final_mask, (width, height), interpolation=cv2.INTER_NEAREST).astype(bool)
        cx, cy = centroid
        point = (float(cx * ds + (ds - 1) / 2), float(cy * ds + (ds - 1) / 2))
        return Estimate(point_px=point, area_px=area_px, mask=full_mask, threshold=float(otsu_thresh))


@dataclass(frozen=True)
class BrightMarker:
    name = "bright_marker"
    spot_sigma_px: float = 2.0     # about the marker's size; smooths shot noise
    k_sigma: float = 8.0           # threshold = background + k · noise
    min_area_px: float = 3.0

    def __call__(self, image: np.ndarray) -> Estimate:
        raw = image.astype(np.float32)
        smooth = cv2.GaussianBlur(raw, (0, 0), self.spot_sigma_px)
        sample = smooth[::4, ::4]
        background = float(np.median(sample))
        noise = float(np.median(np.abs(sample - background))) * MAD_TO_SIGMA
        threshold = background + self.k_sigma * max(noise, 1e-3)
        mask = (smooth > threshold).astype(np.uint8)
        count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
        best, best_peak = None, -np.inf
        for label in range(1, count):
            if stats[label, cv2.CC_STAT_AREA] < self.min_area_px:
                continue
            peak = float(smooth[labels == label].max())
            if peak > best_peak:
                best, best_peak = label, peak
        if best is None:
            return Estimate(point_px=None, threshold=threshold)
        region = labels == best
        weights = np.where(region, raw - background, 0.0).clip(min=0.0)
        total = float(weights.sum())
        rows, cols = np.indices(raw.shape)
        point = (float((cols * weights).sum() / total), float((rows * weights).sum() / total))
        return Estimate(point_px=point, area_px=float(region.sum()), mask=region,
                        threshold=threshold)
