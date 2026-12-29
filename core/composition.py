"""Pure-Python 3D visual composition engine & v1->v2 compatibility layer (zero Qt imports)."""

from __future__ import annotations

import copy
import json
import math
from typing import Any, Dict, List, Optional, Tuple

from core.i18n import tr
from core.models import ScriptProject

ALL_COMPOSITION_TEMPLATES: Tuple[str, ...] = (
    "rule_of_thirds",
    "center",
    "symmetry",
    "foreground_frame",
    "over_shoulder",
    "negative_space",
    "low_angle",
    "high_angle",
    "pov",
    "diagonal",
)
# Backward-compatible alias
CORE_COMPOSITION_TEMPLATES: Tuple[str, ...] = ALL_COMPOSITION_TEMPLATES

ASPECT_RATIOS: Tuple[Tuple[str, int, int], ...] = (
    ("16:9", 16, 9),
    ("9:16", 9, 16),
    ("2.39:1", 239, 100),
    ("4:3", 4, 3),
    ("1:1", 1, 1),
)
VALID_ASPECT_RATIOS: Tuple[str, ...] = tuple(item[0] for item in ASPECT_RATIOS)

FOCAL_LENGTH_PRESETS: Tuple[int, ...] = (24, 35, 50, 85, 135)
ACTOR_POSE_KEYS: Tuple[str, ...] = ("standing", "walking", "sitting", "crouching", "leaning", "lying")

# Clean 2-level hierarchy: 6 base postures -> 20 distinct articulated sub-poses
SUB_POSES_BY_POSE: Dict[str, Tuple[str, ...]] = {
    "standing": ("neutral", "arms_crossed", "hands_hips", "reaching_out", "hand_to_hair"),
    "walking": ("stroll", "running", "turn_back"),
    "sitting": ("sit_relaxed", "sit_desk", "sit_crossed", "sit_hug_knees"),
    "crouching": ("crouch_inspect", "kneel_one", "crouch_hide"),
    "leaning": ("lean_wall", "lean_railing"),
    "lying": ("lie_supine", "lie_side", "lie_prop"),
}
ALL_SUB_POSE_KEYS: Tuple[str, ...] = tuple(
    sp for pk in ACTOR_POSE_KEYS for sp in SUB_POSES_BY_POSE[pk]
)
SUB_POSE_TO_BASE: Dict[str, str] = {
    sp: pk for pk in ACTOR_POSE_KEYS for sp in SUB_POSES_BY_POSE[pk]
}
DEFAULT_SUB_POSE_BY_POSE: Dict[str, str] = {
    pk: SUB_POSES_BY_POSE[pk][0] for pk in ACTOR_POSE_KEYS
}
ACTOR_EXPRESSION_KEYS: Tuple[str, ...] = (
    "calm",
    "gentle_smile",
    "focused",
    "melancholy",
    "surprised",
    "alert",
    "eyes_closed",
    "shy_avert",
)

PROP_KIND_KEYS: Tuple[str, ...] = (
    "doorway",
    "window",
    "pillar",
    "wall",
    "table",
    "chair",
    "sofa",
    "railing",
    "stairs",
    "block",
)
GUIDE_MODE_KEYS: Tuple[str, ...] = ("thirds", "center", "diagonal", "none")
CAMERA_ANGLE_PRESET_KEYS: Tuple[str, ...] = ("eye_level", "low_angle", "high_angle", "dutch")
CAMERA_MOTION_KEYS: Tuple[str, ...] = (
    "static",
    "dolly_in",
    "dolly_out",
    "truck_left",
    "truck_right",
    "tilt_up",
    "tilt_down",
    "orbit",
)
LIGHTING_KEY_KEYS: Tuple[str, ...] = (
    "front",
    "side_left",
    "side_right",
    "backlight",
    "top",
    "soft",
)

MAX_ACTORS = 6
MAX_PROPS = 8

# Kept for backward compatibility with callers importing legacy slot/framing enums
FRAMING_KEYS: Tuple[str, ...] = ("full_body", "knees", "half_body", "bust", "head_closeup")
SHOT_SIZE_KEYS: Tuple[str, ...] = ("wide", "full_body", "knees", "half_body", "bust", "head_closeup")
EXTRA_POS_KEYS: Tuple[str, ...] = ("left", "center", "right", "back_left", "back_right")
MAX_EXTRA_CHARACTERS = 3
FACING_KEYS: Tuple[str, ...] = (
    "front",
    "three_quarter_left",
    "three_quarter_right",
    "left",
    "right",
    "back",
    "over_shoulder_look",
)

SWATCH_COLORS: Tuple[str, ...] = (
    "#2E8B7A",
    "#5B7FA6",
    "#B07D62",
    "#7C6A96",
    "#C07A5B",
    "#4A5568",
)

ACTOR_DEFAULT_COLORS: Tuple[str, ...] = (
    "#2E8B7A",
    "#5B7FA6",
    "#B07D62",
    "#7C6A96",
    "#C07A5B",
    "#4A8E9B",
)

# (w, h, d, color_hex) in meters
PROP_DEFAULTS: Dict[str, Tuple[float, float, float, str]] = {
    "doorway": (1.50, 2.20, 0.22, "#6E523F"),
    "window": (1.80, 1.50, 0.20, "#4F6478"),
    "pillar": (0.38, 2.80, 0.38, "#546070"),
    "wall": (3.60, 2.60, 0.18, "#64748B"),
    "table": (1.30, 0.75, 0.75, "#9E7054"),
    "chair": (0.48, 0.88, 0.48, "#7B6B5A"),
    "sofa": (1.90, 0.85, 0.85, "#7E675C"),
    "railing": (2.40, 1.05, 0.12, "#5B6B7A"),
    "stairs": (1.40, 1.00, 1.60, "#757D8A"),
    "block": (0.90, 0.90, 0.90, "#5B7FA6"),
}

PROP_DEFAULT_Y: Dict[str, float] = {
    "window": 0.75,
}

# Approximate standing eye/head center height by pose (unscaled meters)
ACTOR_FOCUS_Y: Dict[str, float] = {
    "standing": 1.38,
    "walking": 1.36,
    "sitting": 0.98,
    "crouching": 0.88,
    "leaning": 1.32,
    "lying": 0.30,
}
ACTOR_HEIGHT_M: Dict[str, float] = {
    "standing": 1.70,
    "walking": 1.68,
    "sitting": 1.24,
    "crouching": 1.12,
    "leaning": 1.64,
    "lying": 0.48,
}
# Measured unscaled eye center height by pose (from composition_3d_geom)
ACTOR_EYE_Y: Dict[str, float] = {
    "standing": 1.58,
    "walking": 1.58,
    "sitting": 1.13,
    "crouching": 1.02,
    "leaning": 1.55,
    "lying": 0.24,
}


# ---------------------------------------------------------------------------
# Basic numeric / string helpers
# ---------------------------------------------------------------------------

def _clamp_float(val: Any, lo: float, hi: float, default: float) -> float:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(num):
        return default
    return max(lo, min(hi, num))


def _clamp_int(val: Any, lo: int, hi: int, default: int) -> int:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(num):
        return default
    return max(lo, min(hi, int(round(num))))


def _wrap_deg(deg: float) -> float:
    """Wrap angle to [-180, 180]."""
    d = (deg + 180.0) % 360.0 - 180.0
    if d == -180.0 and deg > 0:
        return 180.0
    return d


def _normalize_color(raw: Any, default: str) -> str:
    color = str(raw or default).strip()
    if not color.startswith("#") or len(color) not in (4, 7):
        return default
    try:
        int(color[1:], 16)
    except ValueError:
        return default
    return color.upper() if len(color) == 7 else color


def _r2(val: float) -> float:
    return round(float(val), 2)


def resolve_core_template(raw_tag: str) -> str:
    tag = str(raw_tag or "").strip()
    if tag in ALL_COMPOSITION_TEMPLATES:
        return tag
    return "rule_of_thirds"


def aspect_ratio_wh(aspect_ratio: str) -> Tuple[int, int]:
    for name, w, h in ASPECT_RATIOS:
        if name == aspect_ratio:
            return (w, h)
    return (16, 9)


def sensor_size_mm(aspect_ratio: str) -> Tuple[float, float]:
    """35mm full-frame cinema gate dimensions for the given aspect ratio."""
    rw, rh = aspect_ratio_wh(aspect_ratio)
    if rw >= rh:
        return (36.0, 36.0 * (rh / float(rw)))
    return (36.0 * (rw / float(rh)), 36.0)


# ---------------------------------------------------------------------------
# Vector & 3D Camera Math
# ---------------------------------------------------------------------------

def _v_sub(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> Tuple[float, float, float]:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _v_dot(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _v_cross(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> Tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _v_len(a: Tuple[float, float, float]) -> float:
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def _v_norm(a: Tuple[float, float, float], fallback: Tuple[float, float, float] = (0.0, 0.0, -1.0)) -> Tuple[float, float, float]:
    ln = _v_len(a)
    if ln < 1e-6:
        return fallback
    inv = 1.0 / ln
    return (a[0] * inv, a[1] * inv, a[2] * inv)


def compute_camera_basis(camera: Dict[str, Any]) -> Dict[str, Any]:
    """Compute orthonormal right-handed camera basis vectors and angles."""
    pos = (
        float(camera.get("x", 0.0)),
        float(camera.get("y", 1.48)),
        float(camera.get("z", 3.10)),
    )
    target = (
        float(camera.get("target_x", 0.0)),
        float(camera.get("target_y", 1.28)),
        float(camera.get("target_z", 0.0)),
    )
    delta = _v_sub(target, pos)
    dist = _v_len(delta)
    if dist < 1e-4:
        forward = (0.0, 0.0, -1.0)
        dist = 0.01
    else:
        forward = (delta[0] / dist, delta[1] / dist, delta[2] / dist)

    world_up = (0.0, 1.0, 0.0)
    if abs(_v_dot(forward, world_up)) > 0.99:
        world_up = (0.0, 0.0, -1.0)

    right = _v_norm(_v_cross(forward, world_up), (1.0, 0.0, 0.0))
    up = _v_norm(_v_cross(right, forward), (0.0, 1.0, 0.0))

    roll_deg = float(camera.get("roll_deg", 0.0))
    if abs(roll_deg) > 1e-4:
        rr = math.radians(roll_deg)
        cr, sr = math.cos(rr), math.sin(rr)
        right_r = (
            right[0] * cr + up[0] * sr,
            right[1] * cr + up[1] * sr,
            right[2] * cr + up[2] * sr,
        )
        up_r = (
            -right[0] * sr + up[0] * cr,
            -right[1] * sr + up[1] * cr,
            -right[2] * sr + up[2] * cr,
        )
        right, up = right_r, up_r

    horiz_len = math.hypot(forward[0], forward[2])
    pitch_deg = math.degrees(math.atan2(forward[1], max(1e-6, horiz_len)))
    yaw_deg = math.degrees(math.atan2(forward[0], forward[2]))

    return {
        "pos": pos,
        "target": target,
        "forward": forward,
        "right": right,
        "up": up,
        "pitch_deg": pitch_deg,
        "yaw_deg": yaw_deg,
        "dist": dist,
        "focal_mm": float(camera.get("focal_mm", 35)),
        "roll_deg": roll_deg,
    }


def world_to_camera(
    pt: Tuple[float, float, float],
    basis: Dict[str, Any],
) -> Tuple[float, float, float]:
    d = _v_sub(pt, basis["pos"])
    return (
        _v_dot(d, basis["right"]),
        _v_dot(d, basis["up"]),
        _v_dot(d, basis["forward"]),
    )


def project_camera_point(
    cam_pt: Tuple[float, float, float],
    focal_mm: float,
    sensor_w: float,
    sensor_h: float,
    near: float = 0.15,
) -> Optional[Tuple[float, float, float]]:
    cz = cam_pt[2]
    if cz < near:
        return None
    ndc_x = (cam_pt[0] / cz) * (focal_mm / (sensor_w * 0.5))
    ndc_y = (cam_pt[1] / cz) * (focal_mm / (sensor_h * 0.5))
    return (ndc_x, ndc_y, cz)


def project_point_3d(
    pt: Tuple[float, float, float],
    basis: Dict[str, Any],
    sensor_w: float,
    sensor_h: float,
    near: float = 0.15,
) -> Optional[Tuple[float, float, float]]:
    """Project a world-space point into normalized screen space (-1..1, +Y up) + camera Z."""
    return project_camera_point(
        world_to_camera(pt, basis),
        basis["focal_mm"],
        sensor_w,
        sensor_h,
        near=near,
    )


def camera_horizontal_fov_deg(focal_mm: float, aspect_ratio: str) -> float:
    sw, _sh = sensor_size_mm(aspect_ratio)
    return math.degrees(2.0 * math.atan((sw * 0.5) / max(10.0, float(focal_mm))))


def camera_to_blender_params(camera: Dict[str, Any]) -> Dict[str, float]:
    """Return intuitive orthogonal camera coordinates & angles (location + pitch/yaw/roll + focal)."""
    basis = compute_camera_basis(camera)
    fx, fy, fz = basis["forward"]
    yaw_deg = math.degrees(math.atan2(fx, -fz))
    pitch_deg = math.degrees(math.atan2(fy, max(1e-6, math.hypot(fx, fz))))
    return {
        "x": float(camera.get("x", 0.0)),
        "y": float(camera.get("y", 1.48)),
        "z": float(camera.get("z", 3.15)),
        "pitch_deg": pitch_deg,
        "yaw_deg": yaw_deg,
        "roll_deg": float(camera.get("roll_deg", 0.0)),
        "focal_mm": float(camera.get("focal_mm", 35)),
        "dist": float(basis["dist"]),
    }


def apply_camera_translation(
    camera: Dict[str, Any],
    x: Optional[float] = None,
    y: Optional[float] = None,
    z: Optional[float] = None,
) -> None:
    """Translate camera tripod & look-at target together so pitch/yaw never drift."""
    ox = float(camera.get("x", 0.0))
    oy = float(camera.get("y", 1.48))
    oz = float(camera.get("z", 3.15))
    nx = _clamp_float(ox if x is None else x, -8.0, 8.0, ox)
    ny = _clamp_float(oy if y is None else y, 0.20, 4.50, oy)
    nz = _clamp_float(oz if z is None else z, -8.0, 9.0, oz)
    dx, dy, dz = nx - ox, ny - oy, nz - oz
    camera["x"] = round(nx, 3)
    camera["y"] = round(ny, 3)
    camera["z"] = round(nz, 3)
    camera["target_x"] = round(float(camera.get("target_x", 0.0)) + dx, 3)
    camera["target_y"] = round(float(camera.get("target_y", 1.24)) + dy, 3)
    camera["target_z"] = round(float(camera.get("target_z", 0.0)) + dz, 3)


def apply_camera_rotation(
    camera: Dict[str, Any],
    pitch_deg: Optional[float] = None,
    yaw_deg: Optional[float] = None,
    roll_deg: Optional[float] = None,
) -> None:
    """Rotate camera pitch/yaw/roll in place without moving the tripod (x, y, z)."""
    cur = camera_to_blender_params(camera)
    new_pitch = _clamp_float(cur["pitch_deg"] if pitch_deg is None else pitch_deg, -75.0, 75.0, cur["pitch_deg"])
    new_yaw = _wrap_deg(_clamp_float(cur["yaw_deg"] if yaw_deg is None else yaw_deg, -360.0, 360.0, cur["yaw_deg"]))
    new_roll = _clamp_float(cur["roll_deg"] if roll_deg is None else roll_deg, -30.0, 30.0, cur["roll_deg"])
    dist = max(0.65, cur["dist"])
    pr = math.radians(new_pitch)
    yr = math.radians(new_yaw)
    fx = math.cos(pr) * math.sin(yr)
    fy = math.sin(pr)
    fz = -math.cos(pr) * math.cos(yr)
    camera["target_x"] = round(float(camera["x"]) + fx * dist, 3)
    camera["target_y"] = round(float(camera["y"]) + fy * dist, 3)
    camera["target_z"] = round(float(camera["z"]) + fz * dist, 3)
    camera["roll_deg"] = round(new_roll, 2)


def aim_camera_at(
    camera: Dict[str, Any],
    tx: float,
    ty: float,
    tz: float,
) -> None:
    """Aim camera target directly at a world point without moving the tripod."""
    camera["target_x"] = round(float(tx), 3)
    camera["target_y"] = round(float(ty), 3)
    camera["target_z"] = round(float(tz), 3)


def internal_to_blender_xyz(x: float, y: float, z: float) -> Tuple[float, float, float]:
    """Map internal Y-up coords (x right, y up, z toward camera) to Blender Z-up (X right, Y depth, Z up)."""
    return (float(x), -float(z), float(y))


def blender_to_internal_xyz(bx: float, by: float, bz: float) -> Tuple[float, float, float]:
    """Map Blender Z-up coords (X right, Y depth, Z up) back to internal Y-up (x, y, z)."""
    return (float(bx), float(bz), -float(by))


def camera_ray_from_ndc(
    camera: Dict[str, Any],
    aspect_ratio: str,
    ndc_x: float,
    ndc_y: float,
) -> Tuple[Tuple[float, float, float], Tuple[float, float, float]]:
    """Return (origin, unit_dir) in internal Y-up world space for normalized screen coordinates."""
    basis = compute_camera_basis(camera)
    sw, sh = sensor_size_mm(aspect_ratio)
    focal = max(10.0, float(basis["focal_mm"]))
    sx = ndc_x * (sw * 0.5) / focal
    sy = ndc_y * (sh * 0.5) / focal
    f = basis["forward"]
    r = basis["right"]
    u = basis["up"]
    rd = _v_norm((
        f[0] + r[0] * sx + u[0] * sy,
        f[1] + r[1] * sx + u[1] * sy,
        f[2] + r[2] * sx + u[2] * sy,
    ))
    return (basis["pos"], rd)


def ray_intersect_plane(
    camera: Dict[str, Any],
    aspect_ratio: str,
    ndc_x: float,
    ndc_y: float,
    plane_point: Tuple[float, float, float],
    plane_normal: Tuple[float, float, float],
) -> Optional[Tuple[float, float, float]]:
    """Intersect camera ray with an arbitrary plane in internal Y-up world space."""
    origin, rd = camera_ray_from_ndc(camera, aspect_ratio, ndc_x, ndc_y)
    n = _v_norm(plane_normal, (0.0, 1.0, 0.0))
    denom = _v_dot(rd, n)
    if abs(denom) < 0.04:
        return None
    t = _v_dot(_v_sub(plane_point, origin), n) / denom
    if t < 0.20 or t > 30.0:
        return None
    return (origin[0] + rd[0] * t, origin[1] + rd[1] * t, origin[2] + rd[2] * t)


def project_world_ray_to_axis(
    camera: Dict[str, Any],
    aspect_ratio: str,
    ndc_x: float,
    ndc_y: float,
    origin: Tuple[float, float, float],
    axis_dir: Tuple[float, float, float],
) -> Optional[float]:
    """Return parameter t along origin + t * unit(axis_dir) closest to the camera ray."""
    ray_o, ray_d = camera_ray_from_ndc(camera, aspect_ratio, ndc_x, ndc_y)
    a_d = _v_norm(axis_dir, (1.0, 0.0, 0.0))
    w0 = _v_sub(origin, ray_o)
    b = _v_dot(a_d, ray_d)
    d = _v_dot(a_d, w0)
    e = _v_dot(ray_d, w0)
    denom = 1.0 - b * b
    if denom < 1e-4:
        return None
    t = (b * e - d) / denom
    s = (e - b * d) / denom
    if s < 0.15 or s > 40.0:
        return None
    return t


def ray_intersect_horizontal_plane(
    camera: Dict[str, Any],
    aspect_ratio: str,
    ndc_x: float,
    ndc_y: float,
    plane_y: float = 0.0,
) -> Optional[Tuple[float, float]]:
    """Intersect a normalized camera ray (-1..1, +Y up) with horizontal plane Y=plane_y."""
    hit = ray_intersect_plane(camera, aspect_ratio, ndc_x, ndc_y, (0.0, plane_y, 0.0), (0.0, 1.0, 0.0))
    if hit is None:
        return None
    return (hit[0], hit[2])


def find_non_overlapping_actor_pos(
    actors: List[Dict[str, Any]],
    camera: Dict[str, Any],
) -> Tuple[float, float, float]:
    """Return a clear stage position (x, z, yaw_deg) >= 0.9m away from actors & camera."""
    candidates: List[Tuple[float, float, float]] = [
        (0.95, 0.05, -24.0),
        (-0.95, 0.05, 24.0),
        (0.0, -0.35, 0.0),
        (1.35, -0.85, -30.0),
        (-1.35, -0.85, 30.0),
        (0.85, -1.25, -18.0),
        (-0.85, -1.25, 18.0),
        (1.85, 0.0, -40.0),
        (-1.85, 0.0, 40.0),
        (0.0, -1.75, 0.0),
        (1.65, 0.95, -55.0),
        (-1.65, 0.95, 55.0),
    ]
    cx = float(camera.get("x", 0.0))
    cz = float(camera.get("z", 3.15))

    def _min_clearance(px: float, pz: float) -> float:
        d_min = math.hypot(px - cx, pz - cz) - 0.10
        for a in actors:
            d_min = min(d_min, math.hypot(px - float(a.get("x", 0.0)), pz - float(a.get("z", 0.0))))
        return d_min

    best: Optional[Tuple[float, float, float, float]] = None
    for cand_x, cand_z, cand_yaw in candidates:
        clr = _min_clearance(cand_x, cand_z)
        if clr >= 0.90 and math.hypot(cand_x - cx, cand_z - cz) >= 0.95:
            return (cand_x, cand_z, cand_yaw)
        if best is None or clr > best[0]:
            best = (clr, cand_x, cand_z, cand_yaw)
    if best is not None:
        return (best[1], best[2], best[3])
    return (1.20, 0.0, -25.0)


def find_non_overlapping_prop_pos(
    kind: str,
    actors: List[Dict[str, Any]],
    props: List[Dict[str, Any]],
) -> Tuple[float, float]:
    """Choose a clear, context-appropriate (x, z) stage coordinate for a new prop."""
    if kind in ("doorway", "window"):
        candidates = [(0.0, 1.45), (-1.4, 1.45), (1.4, 1.45), (0.0, -1.45)]
    elif kind == "wall":
        candidates = [(0.0, -1.8), (-1.8, -1.8), (1.8, -1.8), (0.0, -2.8)]
    elif kind == "table":
        candidates = [(0.0, 0.65), (1.15, 0.25), (-1.15, 0.25), (0.0, -0.95)]
    else:
        candidates = [(-1.15, 0.75), (1.15, 0.75), (-1.45, -0.85), (1.45, -0.85), (0.0, -1.25), (2.0, 0.0)]

    def _min_dist(px: float, pz: float) -> float:
        d_min = 99.0
        for p in props:
            d_min = min(d_min, math.hypot(px - float(p.get("x", 0.0)), pz - float(p.get("z", 0.0))))
        if kind not in ("doorway", "window", "wall"):
            for a in actors:
                d_min = min(d_min, math.hypot(px - float(a.get("x", 0.0)), pz - float(a.get("z", 0.0))))
        return d_min

    best: Optional[Tuple[float, float, float]] = None
    for px, pz in candidates:
        clr = _min_dist(px, pz)
        if clr >= 0.75:
            return (px, pz)
        if best is None or clr > best[0]:
            best = (clr, px, pz)
    return (best[1], best[2]) if best is not None else (0.0, 1.2)


# ---------------------------------------------------------------------------
# Factory helpers & 10 physical 3D presets
# ---------------------------------------------------------------------------

def make_actor(
    actor_id: str,
    character_id: Optional[str] = None,
    x: float = 0.0,
    y: float = 0.0,
    z: float = 0.0,
    yaw: float = 0.0,
    head_yaw: float = 0.0,
    pose: str = "standing",
    sub_pose: Optional[str] = None,
    expression: str = "calm",
    scale: float = 1.0,
    action: str = "",
    color: str = "#2E8B7A",
) -> Dict[str, Any]:
    eff_pose = pose if pose in ACTOR_POSE_KEYS else "standing"
    if sub_pose in SUB_POSE_TO_BASE:
        eff_sub = str(sub_pose)
        eff_pose = SUB_POSE_TO_BASE[eff_sub]
    else:
        eff_sub = DEFAULT_SUB_POSE_BY_POSE[eff_pose]
    eff_expr = expression if expression in ACTOR_EXPRESSION_KEYS else "calm"
    return {
        "id": str(actor_id),
        "character_id": str(character_id) if character_id else None,
        "x": float(x),
        "y": float(y),
        "z": float(z),
        "yaw": float(yaw),
        "head_yaw": float(head_yaw),
        "pose": eff_pose,
        "sub_pose": eff_sub,
        "expression": eff_expr,
        "scale": float(scale),
        "action": str(action or ""),
        "color": _normalize_color(color, "#2E8B7A"),
    }


def make_prop(
    prop_id: str,
    kind: str = "doorway",
    label: str = "",
    x: float = 0.0,
    y: Optional[float] = None,
    z: float = 1.5,
    yaw: float = 0.0,
    w: Optional[float] = None,
    h: Optional[float] = None,
    d: Optional[float] = None,
    color: Optional[str] = None,
) -> Dict[str, Any]:
    k = kind if kind in PROP_KIND_KEYS else "block"
    dw, dh, dd, dc = PROP_DEFAULTS[k]
    return {
        "id": str(prop_id),
        "kind": k,
        "label": str(label or ""),
        "x": float(x),
        "y": float(PROP_DEFAULT_Y.get(k, 0.0) if y is None else y),
        "z": float(z),
        "yaw": float(yaw),
        "w": float(dw if w is None else w),
        "h": float(dh if h is None else h),
        "d": float(dd if d is None else d),
        "color": _normalize_color(color if color else dc, dc),
    }


def _build_preset_3d(template: str) -> Dict[str, Any]:
    """Return a clean, physically calibrated version-2 spec for any of the 10 presets."""
    tmpl = resolve_core_template(template)
    guide_mode = "thirds"
    props: List[Dict[str, Any]] = []

    if tmpl == "rule_of_thirds":
        cam = {"x": 0.30, "y": 1.44, "z": 3.45, "target_x": 0.30, "target_y": 1.18, "target_z": 0.0, "focal_mm": 35, "roll_deg": 0.0}
        actors = [make_actor("a1", x=-0.26, z=0.0, yaw=28.0, color=ACTOR_DEFAULT_COLORS[0])]
    elif tmpl == "center":
        guide_mode = "center"
        cam = {"x": 0.0, "y": 1.48, "z": 3.35, "target_x": 0.0, "target_y": 1.24, "target_z": 0.0, "focal_mm": 50, "roll_deg": 0.0}
        actors = [make_actor("a1", x=0.0, z=0.0, yaw=0.0, color=ACTOR_DEFAULT_COLORS[0])]
    elif tmpl == "symmetry":
        guide_mode = "center"
        cam = {"x": 0.0, "y": 1.44, "z": 4.35, "target_x": 0.0, "target_y": 1.22, "target_z": -1.5, "focal_mm": 24, "roll_deg": 0.0}
        actors = [make_actor("a1", x=0.0, z=-0.35, yaw=0.0, color=ACTOR_DEFAULT_COLORS[0])]
        props = [
            make_prop("p1", "pillar", "", x=-1.95, y=0.0, z=0.4, w=0.42, h=2.9, d=0.42, color="#546070"),
            make_prop("p2", "pillar", "", x=1.95, y=0.0, z=0.4, w=0.42, h=2.9, d=0.42, color="#546070"),
            make_prop("p3", "pillar", "", x=-1.95, y=0.0, z=-2.1, w=0.42, h=2.9, d=0.42, color="#64748B"),
            make_prop("p4", "pillar", "", x=1.95, y=0.0, z=-2.1, w=0.42, h=2.9, d=0.42, color="#64748B"),
        ]
    elif tmpl == "foreground_frame":
        cam = {"x": 0.0, "y": 1.42, "z": 4.35, "target_x": 0.0, "target_y": 1.20, "target_z": -0.5, "focal_mm": 35, "roll_deg": 0.0}
        actors = [make_actor("a1", x=0.0, z=-0.65, yaw=0.0, color=ACTOR_DEFAULT_COLORS[0])]
        props = [
            make_prop("p1", "doorway", "", x=0.0, y=0.0, z=1.45, yaw=0.0, w=1.70, h=2.18, d=0.22, color="#6E523F"),
        ]
    elif tmpl == "over_shoulder":
        cam = {"x": -1.02, "y": 1.48, "z": 3.05, "target_x": 0.24, "target_y": 1.32, "target_z": -0.55, "focal_mm": 50, "roll_deg": 0.0}
        actors = [
            make_actor("a1", x=0.38, z=-0.55, yaw=-26.0, color=ACTOR_DEFAULT_COLORS[0]),
            make_actor("a2", x=-0.72, z=1.45, yaw=146.0, color=ACTOR_DEFAULT_COLORS[2]),
        ]
    elif tmpl == "negative_space":
        cam = {"x": 0.68, "y": 1.45, "z": 3.95, "target_x": 0.68, "target_y": 1.26, "target_z": -0.2, "focal_mm": 35, "roll_deg": 0.0}
        actors = [make_actor("a1", x=-0.62, z=-0.25, yaw=46.0, color=ACTOR_DEFAULT_COLORS[0])]
    elif tmpl == "low_angle":
        cam = {"x": 0.0, "y": 0.42, "z": 2.45, "target_x": 0.0, "target_y": 1.38, "target_z": 0.0, "focal_mm": 24, "roll_deg": 0.0}
        actors = [make_actor("a1", x=0.0, z=0.0, yaw=14.0, color=ACTOR_DEFAULT_COLORS[0])]
    elif tmpl == "high_angle":
        cam = {"x": 0.0, "y": 3.15, "z": 2.75, "target_x": 0.0, "target_y": 0.90, "target_z": 0.0, "focal_mm": 28, "roll_deg": 0.0}
        actors = [make_actor("a1", x=0.0, z=0.0, yaw=0.0, color=ACTOR_DEFAULT_COLORS[0])]
    elif tmpl == "pov":
        guide_mode = "center"
        cam = {"x": 0.0, "y": 1.56, "z": 2.25, "target_x": 0.0, "target_y": 1.42, "target_z": -0.35, "focal_mm": 28, "roll_deg": 0.0}
        actors = [make_actor("a1", x=0.0, z=-0.25, yaw=0.0, color=ACTOR_DEFAULT_COLORS[0])]
    else:  # diagonal
        guide_mode = "diagonal"
        cam = {"x": -1.25, "y": 1.55, "z": 3.25, "target_x": 0.20, "target_y": 1.22, "target_z": -0.35, "focal_mm": 35, "roll_deg": -10.0}
        actors = [
            make_actor("a1", x=-0.52, z=0.52, yaw=36.0, color=ACTOR_DEFAULT_COLORS[0]),
            make_actor("a2", x=0.68, z=-1.05, yaw=-32.0, color=ACTOR_DEFAULT_COLORS[1]),
        ]

    return {
        "version": 2,
        "template": tmpl,
        "aspect_ratio": "16:9",
        "show_guides": True,
        "guide_mode": guide_mode,
        "camera_motion": "static",
        "lighting": "front",
        "camera": cam,
        "actors": actors,
        "props": props,
        "environment": "",
        "backdrop_char_id": "",
        "backdrop_opacity": 0.45,
    }


def _normalize_camera(raw: Any, fallback: Dict[str, Any]) -> Dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    return {
        "x": _clamp_float(src.get("x"), -8.0, 8.0, fallback["x"]),
        "y": _clamp_float(src.get("y"), 0.20, 4.50, fallback["y"]),
        "z": _clamp_float(src.get("z"), -8.0, 9.0, fallback["z"]),
        "target_x": _clamp_float(src.get("target_x"), -12.0, 12.0, fallback["target_x"]),
        "target_y": _clamp_float(src.get("target_y"), -6.0, 9.0, fallback["target_y"]),
        "target_z": _clamp_float(src.get("target_z"), -14.0, 12.0, fallback["target_z"]),
        "focal_mm": _clamp_int(src.get("focal_mm"), 18, 135, fallback["focal_mm"]),
        "roll_deg": _clamp_float(src.get("roll_deg"), -30.0, 30.0, fallback["roll_deg"]),
    }


def _normalize_actor(raw: Any, idx: int) -> Dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    default_color = ACTOR_DEFAULT_COLORS[idx % len(ACTOR_DEFAULT_COLORS)]
    aid = str(src.get("id") or f"a{idx + 1}").strip() or f"a{idx + 1}"
    cid = src.get("character_id")
    pose = str(src.get("pose") or "standing").strip()
    if pose not in ACTOR_POSE_KEYS:
        pose = "standing"
    sub_pose = str(src.get("sub_pose") or "").strip()
    if sub_pose not in SUB_POSES_BY_POSE[pose]:
        if sub_pose in SUB_POSE_TO_BASE:
            pose = SUB_POSE_TO_BASE[sub_pose]
        else:
            sub_pose = DEFAULT_SUB_POSE_BY_POSE[pose]
    expr = str(src.get("expression") or src.get("expr") or "calm").strip()
    if expr not in ACTOR_EXPRESSION_KEYS:
        expr = "calm"
    return {
        "id": aid,
        "character_id": str(cid) if cid else None,
        "x": _clamp_float(src.get("x"), -5.5, 5.5, 0.0),
        "y": _clamp_float(src.get("y"), -1.5, 4.5, 0.0),
        "z": _clamp_float(src.get("z"), -6.5, 5.5, 0.0),
        "yaw": _wrap_deg(_clamp_float(src.get("yaw"), -360.0, 360.0, 0.0)),
        "head_yaw": _clamp_float(src.get("head_yaw"), -60.0, 60.0, 0.0),
        "pose": pose,
        "sub_pose": sub_pose,
        "expression": expr,
        "scale": _clamp_float(src.get("scale"), 0.50, 1.35, 1.0),
        "action": str(src.get("action") or "").strip(),
        "color": _normalize_color(src.get("color"), default_color),
    }


def _normalize_prop(raw: Any, idx: int) -> Dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    kind = str(src.get("kind") or "block").strip()
    if kind not in PROP_KIND_KEYS:
        kind = "block"
    dw, dh, dd, dc = PROP_DEFAULTS[kind]
    pid = str(src.get("id") or f"p{idx + 1}").strip() or f"p{idx + 1}"
    default_y = PROP_DEFAULT_Y.get(kind, 0.0)
    return {
        "id": pid,
        "kind": kind,
        "label": str(src.get("label") or "").strip(),
        "x": _clamp_float(src.get("x"), -6.0, 6.0, 0.0),
        "y": _clamp_float(src.get("y"), -1.0, 4.5, default_y),
        "z": _clamp_float(src.get("z"), -7.5, 6.5, 1.2),
        "yaw": _wrap_deg(_clamp_float(src.get("yaw"), -360.0, 360.0, 0.0)),
        "w": _clamp_float(src.get("w"), 0.2, 6.0, dw),
        "h": _clamp_float(src.get("h"), 0.2, 4.0, dh),
        "d": _clamp_float(src.get("d"), 0.1, 4.0, dd),
        "color": _normalize_color(src.get("color"), dc),
    }


# ---------------------------------------------------------------------------
# Lossless v1 -> v2 upgrade
# ---------------------------------------------------------------------------

_V1_FACING_TO_YAW: Dict[str, Tuple[float, float]] = {
    "front": (0.0, 0.0),
    "three_quarter_left": (-32.0, -8.0),
    "three_quarter_right": (32.0, 8.0),
    "left": (-88.0, 0.0),
    "right": (88.0, 0.0),
    "back": (180.0, 0.0),
    "over_shoulder_look": (140.0, -48.0),
}

_V1_FRAMING_DIST_50MM: Dict[str, float] = {
    "full_body": 4.90,
    "knees": 3.85,
    "half_body": 2.90,
    "bust": 1.85,
    "head_closeup": 1.15,
}

_V1_EXTRA_OFFSET: Dict[str, Tuple[float, float]] = {
    "left": (-0.95, 0.05),
    "center": (0.0, 0.10),
    "right": (0.95, 0.05),
    "back_left": (-1.10, -1.25),
    "back_right": (1.10, -1.25),
}

_V1_FG_VISUAL_TO_PROP: Dict[str, str] = {
    "door_frame": "doorway",
    "window_frame": "window",
    "table_cup": "table",
    "roadside_tree": "pillar",
    "railing": "wall",
}


def _apply_camera_distance_preserving_direction(cam: Dict[str, Any], new_dist: float) -> None:
    dx = cam["x"] - cam["target_x"]
    dy = cam["y"] - cam["target_y"]
    dz = cam["z"] - cam["target_z"]
    cur = math.sqrt(dx * dx + dy * dy + dz * dz)
    if cur < 1e-4:
        cam["z"] = cam["target_z"] + new_dist
        return
    ratio = new_dist / cur
    cam["x"] = _clamp_float(cam["target_x"] + dx * ratio, -8.0, 8.0, cam["x"])
    cam["y"] = _clamp_float(cam["target_y"] + dy * ratio, 0.20, 4.50, cam["y"])
    cam["z"] = _clamp_float(cam["target_z"] + dz * ratio, -8.0, 9.0, cam["z"])


def _upgrade_v1_to_v2(raw_v1: Dict[str, Any]) -> Dict[str, Any]:
    """Losslessly convert a legacy v1 2D composition spec into a v2 3D spec."""
    tmpl = resolve_core_template(str(raw_v1.get("template") or "rule_of_thirds"))
    spec = _build_preset_3d(tmpl)

    ar = str(raw_v1.get("aspect_ratio") or raw_v1.get("aspect") or "16:9")
    if ar in VALID_ASPECT_RATIOS:
        spec["aspect_ratio"] = ar
    spec["show_guides"] = bool(raw_v1.get("show_guides", True))

    params = raw_v1.get("params") if isinstance(raw_v1.get("params"), dict) else {}
    slots = raw_v1.get("slots") if isinstance(raw_v1.get("slots"), dict) else {}
    cam = spec["camera"]
    actors = spec["actors"]

    # Adjust camera placement from legacy template params
    if tmpl == "rule_of_thirds":
        anchor = params.get("anchor", "left_third")
        if anchor == "right_third":
            cam["x"] = -0.30
            cam["target_x"] = -0.30
            actors[0]["x"] = 0.23
            actors[0]["yaw"] = -28.0
    elif tmpl == "foreground_frame":
        fshape = params.get("frame_shape", "doorway")
        if fshape == "window":
            spec["props"] = [make_prop("p1", "window", "", x=0.0, y=0.72, z=1.55, w=1.75, h=1.45, d=0.20, color="#4F6478")]
        elif fshape == "sides":
            spec["props"] = [
                make_prop("p1", "pillar", "", x=-1.05, y=0.0, z=1.65, w=0.45, h=2.7, d=0.35, color="#4A5568"),
                make_prop("p2", "pillar", "", x=1.05, y=0.0, z=1.65, w=0.45, h=2.7, d=0.35, color="#4A5568"),
            ]
        anchor = params.get("anchor", "center")
        if anchor == "left_third":
            actors[0]["x"] = -0.32
        elif anchor == "right_third":
            actors[0]["x"] = 0.32
    elif tmpl == "over_shoulder":
        if params.get("shoulder_side") == "right":
            cam["x"] = 0.82
            cam["target_x"] = -0.22
            actors[0]["x"] = -0.34
            actors[0]["yaw"] = 26.0
            actors[1]["x"] = 0.66
            actors[1]["yaw"] = -154.0
    elif tmpl == "negative_space":
        side = params.get("space_side", "right")
        if side == "left":
            cam["x"] = -0.68
            cam["target_x"] = -0.68
            actors[0]["x"] = 0.62
            actors[0]["yaw"] = -46.0
        elif side == "top":
            cam["x"] = 0.0
            cam["target_x"] = 0.0
            cam["target_y"] = 1.92
            actors[0]["x"] = 0.0
            actors[0]["yaw"] = 0.0
    elif tmpl == "low_angle":
        if params.get("tilt") == "dramatic":
            cam["y"] = 0.28
            cam["z"] = 1.95
            cam["target_y"] = 1.50
    elif tmpl == "high_angle":
        if params.get("tilt") == "dramatic":
            cam["y"] = 3.85
            cam["z"] = 2.05
            cam["target_y"] = 0.82
    elif tmpl == "diagonal":
        if params.get("diag_dir") == "tl_br":
            cam["x"] = 1.25
            cam["target_x"] = -0.20
            cam["roll_deg"] = 10.0
            actors[0]["x"] = 0.52
            actors[0]["yaw"] = -36.0
            if len(actors) > 1:
                actors[1]["x"] = -0.68
                actors[1]["yaw"] = 32.0

    # Background slot -> environment text
    bg_slot = slots.get("background") if isinstance(slots.get("background"), dict) else {}
    bg_txt = str(bg_slot.get("text") or "").strip()
    if bg_txt:
        spec["environment"] = bg_txt

    # Subject slot -> primary actor (and co-stars)
    subj_slot = slots.get("subject") if isinstance(slots.get("subject"), dict) else {}
    if subj_slot:
        a0 = actors[0]
        if subj_slot.get("kind") == "character" and subj_slot.get("character_id"):
            a0["character_id"] = str(subj_slot["character_id"])
        if subj_slot.get("color"):
            a0["color"] = _normalize_color(subj_slot["color"], a0["color"])
        pose_txt = str(subj_slot.get("pose") or "").strip()
        if pose_txt:
            a0["action"] = pose_txt
        facing = str(subj_slot.get("facing") or "")
        if facing in _V1_FACING_TO_YAW:
            a0["yaw"], a0["head_yaw"] = _V1_FACING_TO_YAW[facing]
        framing = str(subj_slot.get("framing") or "")
        if framing in _V1_FRAMING_DIST_50MM and tmpl not in ("low_angle", "high_angle", "symmetry", "foreground_frame"):
            dist_50 = _V1_FRAMING_DIST_50MM[framing]
            scaled_dist = dist_50 * (cam["focal_mm"] / 50.0)
            if tmpl == "over_shoulder":
                # Keep subtle depth separation while respecting requested framing moderately
                scaled_dist = max(2.2, min(4.8, scaled_dist + 0.55))
            _apply_camera_distance_preserving_direction(cam, max(0.85, min(6.5, scaled_dist)))

        # Migrate extra co-stars (support both extra_characters and legacy extras)
        raw_extras = subj_slot.get("extra_characters")
        if not isinstance(raw_extras, list):
            raw_extras = subj_slot.get("extras")
        if isinstance(raw_extras, list):
            for idx, ex in enumerate(raw_extras):
                if not isinstance(ex, dict) or len(actors) >= MAX_ACTORS:
                    break
                pos_key = str(ex.get("position") or "right")
                ox, oz = _V1_EXTRA_OFFSET.get(pos_key, (0.95, 0.05))
                ex_yaw, ex_hy = _V1_FACING_TO_YAW.get(str(ex.get("facing") or "front"), (0.0, 0.0))
                # If diagonal/OTS already put a placeholder a2 without character_id, reuse it cleanly
                if tmpl in ("diagonal",) and idx == 0 and len(actors) > 1 and not actors[1].get("character_id"):
                    target_actor = actors[1]
                    target_actor["character_id"] = str(ex["character_id"]) if ex.get("character_id") else None
                    target_actor["x"] = _clamp_float(a0["x"] + ox, -5.5, 5.5, target_actor["x"])
                    target_actor["z"] = _clamp_float(a0["z"] + oz, -6.5, 5.5, target_actor["z"])
                    target_actor["yaw"] = ex_yaw
                    target_actor["head_yaw"] = ex_hy
                    target_actor["action"] = str(ex.get("pose") or "").strip()
                    if ex.get("color"):
                        target_actor["color"] = _normalize_color(ex["color"], target_actor["color"])
                else:
                    actors.append(
                        make_actor(
                            f"a{len(actors) + 1}",
                            character_id=str(ex["character_id"]) if ex.get("character_id") else None,
                            x=_clamp_float(a0["x"] + ox, -5.5, 5.5, ox),
                            z=_clamp_float(a0["z"] + oz, -6.5, 5.5, oz),
                            yaw=ex_yaw,
                            head_yaw=ex_hy,
                            action=str(ex.get("pose") or "").strip(),
                            color=str(ex.get("color") or ACTOR_DEFAULT_COLORS[len(actors) % len(ACTOR_DEFAULT_COLORS)]),
                        )
                    )

    # Foreground slot -> either foreground character (OTS) or foreground prop
    fg_slot = slots.get("foreground") if isinstance(slots.get("foreground"), dict) else {}
    if fg_slot:
        if fg_slot.get("kind") == "character":
            fg_cid = str(fg_slot["character_id"]) if fg_slot.get("character_id") else None
            fg_yaw, fg_hy = _V1_FACING_TO_YAW.get(str(fg_slot.get("facing") or "back"), (180.0, 0.0))
            if tmpl == "over_shoulder" and len(actors) >= 2:
                actors[1]["character_id"] = fg_cid
                if fg_slot.get("color"):
                    actors[1]["color"] = _normalize_color(fg_slot["color"], actors[1]["color"])
                actors[1]["action"] = str(fg_slot.get("pose") or "").strip()
            elif len(actors) < MAX_ACTORS and (fg_cid or tmpl == "over_shoulder"):
                side_x = -0.62 if params.get("shoulder_side", "left") == "left" else 0.62
                actors.append(
                    make_actor(
                        f"a{len(actors) + 1}",
                        character_id=fg_cid,
                        x=side_x,
                        z=1.30,
                        yaw=fg_yaw,
                        head_yaw=fg_hy,
                        action=str(fg_slot.get("pose") or "").strip(),
                        color=str(fg_slot.get("color") or ACTOR_DEFAULT_COLORS[2]),
                    )
                )
        else:
            fg_txt = str(fg_slot.get("text") or "").strip()
            fg_vis = str(fg_slot.get("visual") or "auto")
            fg_kind = _V1_FG_VISUAL_TO_PROP.get(fg_vis)
            if not fg_kind and fg_txt:
                low = fg_txt.lower()
                if any(k in low for k in ("门", "door", "ドア")):
                    fg_kind = "doorway"
                elif any(k in low for k in ("窗", "window", "窓")):
                    fg_kind = "window"
                elif any(k in low for k in ("桌", "茶", "杯", "table", "desk", "cup", "卓")):
                    fg_kind = "table"
                elif any(k in low for k in ("椅", "chair", "椅子")):
                    fg_kind = "chair"
                elif any(k in low for k in ("树", "柱", "杆", "tree", "pillar", "pole", "木")):
                    fg_kind = "pillar"
                elif any(k in low for k in ("墙", "栏", "wall", "railing", "壁", "手すり")):
                    fg_kind = "wall"
            if fg_kind:
                if spec["props"] and tmpl == "foreground_frame":
                    spec["props"][0]["label"] = fg_txt
                    if fg_slot.get("color"):
                        spec["props"][0]["color"] = _normalize_color(fg_slot["color"], spec["props"][0]["color"])
                elif len(spec["props"]) < MAX_PROPS:
                    pz = 1.45 if fg_kind in ("doorway", "window") else 1.15
                    px = 0.0 if fg_kind in ("doorway", "window", "table") else -0.85
                    spec["props"].append(
                        make_prop(
                            f"p{len(spec['props']) + 1}",
                            kind=fg_kind,
                            label=fg_txt,
                            x=px,
                            z=pz,
                            color=str(fg_slot.get("color") or PROP_DEFAULTS[fg_kind][3]),
                        )
                    )

    return spec


# ---------------------------------------------------------------------------
# Public spec lifecycle API
# ---------------------------------------------------------------------------

def create_default_spec(template: str = "rule_of_thirds") -> Dict[str, Any]:
    return _build_preset_3d(template)


def normalize_spec(
    raw: Optional[Dict[str, Any]],
    fallback_template: str = "rule_of_thirds",
) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return create_default_spec(fallback_template)

    is_v2 = (
        raw.get("version") == 2
        or raw.get("v") == 2
        or ("camera" in raw and isinstance(raw.get("camera"), dict))
        or ("actors" in raw and isinstance(raw.get("actors"), list))
    )
    src = raw if is_v2 else _upgrade_v1_to_v2(raw)

    tmpl = resolve_core_template(str(src.get("template") or fallback_template))
    preset = _build_preset_3d(tmpl)

    ar = str(src.get("aspect_ratio") or src.get("aspect") or "16:9")
    if ar not in VALID_ASPECT_RATIOS:
        ar = "16:9"

    guide_mode = str(src.get("guide_mode") or preset["guide_mode"])
    if guide_mode not in GUIDE_MODE_KEYS:
        guide_mode = preset["guide_mode"]

    show_guides = bool(src.get("show_guides", True))
    camera = _normalize_camera(src.get("camera"), preset["camera"])

    raw_actors = src.get("actors")
    actors: List[Dict[str, Any]] = []
    if isinstance(raw_actors, list):
        for idx, item in enumerate(raw_actors[:MAX_ACTORS]):
            if isinstance(item, dict):
                actors.append(_normalize_actor(item, idx))
    if not actors:
        actors = copy.deepcopy(preset["actors"])

    raw_props = src.get("props")
    props: List[Dict[str, Any]] = []
    if isinstance(raw_props, list):
        for idx, item in enumerate(raw_props[:MAX_PROPS]):
            if isinstance(item, dict):
                props.append(_normalize_prop(item, idx))

    env = str(src.get("environment") if "environment" in src else (src.get("env") or "")).strip()
    cam_motion = str(src.get("camera_motion") or src.get("motion") or "static").strip()
    if cam_motion not in CAMERA_MOTION_KEYS:
        cam_motion = "static"
    lighting = str(src.get("lighting") or src.get("light") or "front").strip()
    if lighting not in LIGHTING_KEY_KEYS:
        lighting = "front"
    backdrop_cid = str(src.get("backdrop_char_id") or "").strip()
    backdrop_op = round(_clamp_float(src.get("backdrop_opacity"), 0.0, 1.0, 0.45), 2)

    return {
        "version": 2,
        "template": tmpl,
        "aspect_ratio": ar,
        "show_guides": show_guides,
        "guide_mode": guide_mode,
        "camera_motion": cam_motion,
        "lighting": lighting,
        "camera": camera,
        "actors": actors,
        "props": props,
        "environment": env,
        "backdrop_char_id": backdrop_cid,
        "backdrop_opacity": backdrop_op,
    }


def switch_spec_template(spec: Dict[str, Any], new_template: str) -> Dict[str, Any]:
    """Apply a 3D cinematography preset while preserving bound characters and environment."""
    cur = normalize_spec(spec)
    tmpl = resolve_core_template(new_template)
    fresh = _build_preset_3d(tmpl)
    fresh["aspect_ratio"] = cur["aspect_ratio"]
    fresh["show_guides"] = cur["show_guides"]
    fresh["environment"] = cur["environment"]
    fresh["camera_motion"] = cur["camera_motion"]
    fresh["lighting"] = cur["lighting"]
    fresh["backdrop_char_id"] = cur.get("backdrop_char_id", "")
    fresh["backdrop_opacity"] = cur.get("backdrop_opacity", 0.45)

    old_actors = cur["actors"]
    new_actors = fresh["actors"]

    # Preserve bound character metadata onto preset slots
    for idx, dst in enumerate(new_actors):
        if idx < len(old_actors):
            src = old_actors[idx]
            dst["character_id"] = src.get("character_id")
            dst["color"] = src.get("color", dst["color"])
            dst["action"] = src.get("action", "")
            dst["scale"] = src.get("scale", 1.0)
            dst["pose"] = src.get("pose", "standing")
            dst["sub_pose"] = src.get("sub_pose", DEFAULT_SUB_POSE_BY_POSE[dst["pose"]])
            dst["expression"] = src.get("expression", "calm")

    # Preserve additional actors beyond preset count (up to MAX_ACTORS)
    for idx in range(len(new_actors), min(len(old_actors), MAX_ACTORS)):
        new_actors.append(copy.deepcopy(old_actors[idx]))

    return normalize_spec(fresh, fallback_template=tmpl)


def extract_spec_character_ids(spec: Optional[Dict[str, Any]]) -> List[str]:
    """Extract unique CharacterAsset IDs from either v2 or legacy v1 specs."""
    if not isinstance(spec, dict):
        return []
    ids: List[str] = []

    def _push(cid: Any) -> None:
        if cid:
            s = str(cid)
            if s not in ids:
                ids.append(s)

    if isinstance(spec.get("actors"), list):
        for actor in spec["actors"]:
            if isinstance(actor, dict):
                _push(actor.get("character_id"))
        return ids

    raw_slots = spec.get("slots")
    if isinstance(raw_slots, dict):
        for key in ("background", "subject", "foreground"):
            slot = raw_slots.get(key)
            if not isinstance(slot, dict):
                continue
            if slot.get("kind") == "character":
                _push(slot.get("character_id"))
            for list_key in ("extra_characters", "extras"):
                extras = slot.get(list_key)
                if isinstance(extras, list):
                    for ex in extras:
                        if isinstance(ex, dict):
                            _push(ex.get("character_id"))
    return ids


# ---------------------------------------------------------------------------
# Shot Telemetry & Cinematography Analysis
# ---------------------------------------------------------------------------

def _classify_angle(pitch_deg: float) -> str:
    if pitch_deg <= -35.0:
        return "bird_eye"
    if pitch_deg <= -12.0:
        return "high_angle"
    if pitch_deg < 10.0:
        return "eye_level"
    if pitch_deg < 30.0:
        return "low_angle"
    return "worm_eye"


def _classify_screen_zone(ndc_x: float) -> str:
    if abs(ndc_x) > 1.08:
        return "offscreen"
    if ndc_x < -0.58:
        return "far_left"
    if ndc_x < -0.18:
        return "left_third"
    if ndc_x <= 0.18:
        return "center"
    if ndc_x <= 0.58:
        return "right_third"
    return "far_right"


def _classify_shot_size(height_frac: float) -> str:
    if height_frac >= 2.25:
        return "head_closeup"
    if height_frac >= 1.50:
        return "bust"
    if height_frac >= 1.02:
        return "half_body"
    if height_frac >= 0.72:
        return "knees"
    if height_frac >= 0.42:
        return "full_body"
    return "wide"


_SHOT_SIZE_TARGET_FRAC: Dict[str, float] = {
    "wide": 0.30,
    "full_body": 0.58,
    "knees": 0.86,
    "half_body": 1.24,
    "bust": 1.82,
    "head_closeup": 2.65,
}
_SHOT_SIZE_AIM_RATIO: Dict[str, float] = {
    "wide": 0.50,
    "full_body": 0.50,
    "knees": 0.58,
    "half_body": 0.66,
    "bust": 0.76,
    "head_closeup": 0.87,
}


def apply_shot_size_to_camera(
    spec: Dict[str, Any],
    shot_size: str,
    actor_id: Optional[str] = None,
) -> bool:
    """Move camera along current viewing axis to physically match the requested shot size."""
    actors = spec.get("actors", [])
    if not actors or shot_size not in _SHOT_SIZE_TARGET_FRAC:
        return False
    target_actor = None
    if actor_id:
        target_actor = next((a for a in actors if a["id"] == actor_id), None)
    if target_actor is None:
        target_actor = actors[0]

    cam = spec["camera"]
    _sw, sh = sensor_size_mm(spec.get("aspect_ratio", "16:9"))
    focal_mm = max(18.0, float(cam.get("focal_mm", 35.0)))
    sc = float(target_actor.get("scale", 1.0))
    pose = str(target_actor.get("pose", "standing"))
    total_h = ACTOR_HEIGHT_M.get(pose, 1.70) * sc
    ax = float(target_actor.get("x", 0.0))
    ay = float(target_actor.get("y", 0.0))
    az = float(target_actor.get("z", 0.0))

    aim_y = ay + total_h * _SHOT_SIZE_AIM_RATIO[shot_size]
    desired_dist = max(0.65, min(8.8, (total_h * focal_mm) / (sh * _SHOT_SIZE_TARGET_FRAC[shot_size])))

    dx = float(cam.get("x", 0.0)) - float(cam.get("target_x", ax))
    dy = float(cam.get("y", 1.48)) - float(cam.get("target_y", aim_y))
    dz = float(cam.get("z", 3.15)) - float(cam.get("target_z", az))
    dir_v = _v_norm((dx, dy, dz), (0.0, 0.0, 1.0))

    cam["target_x"] = round(ax, 3)
    cam["target_y"] = round(aim_y, 3)
    cam["target_z"] = round(az, 3)
    cam["x"] = round(_clamp_float(ax + dir_v[0] * desired_dist, -8.0, 8.0, 0.0), 3)
    cam["y"] = round(_clamp_float(aim_y + dir_v[1] * desired_dist, 0.20, 4.50, 1.48), 3)
    cam["z"] = round(_clamp_float(az + dir_v[2] * desired_dist, -8.0, 9.0, 3.15), 3)
    return True


def apply_camera_angle_preset(
    spec: Dict[str, Any],
    angle_preset: str,
    actor_id: Optional[str] = None,
) -> bool:
    """Apply eye_level / low_angle / high_angle / dutch camera angle around current subject."""
    if angle_preset not in CAMERA_ANGLE_PRESET_KEYS:
        return False
    cam = spec["camera"]
    actors = spec.get("actors", [])
    target_actor = next((a for a in actors if a["id"] == actor_id), None) if actor_id else None
    if target_actor is None and actors:
        target_actor = actors[0]

    if target_actor is not None:
        tx = float(target_actor.get("x", 0.0))
        ty = float(target_actor.get("y", 0.0)) + ACTOR_FOCUS_Y.get(str(target_actor.get("pose", "standing")), 1.38) * float(target_actor.get("scale", 1.0))
        tz = float(target_actor.get("z", 0.0))
    else:
        tx = float(cam.get("target_x", 0.0))
        ty = float(cam.get("target_y", 1.24))
        tz = float(cam.get("target_z", 0.0))

    if angle_preset == "dutch":
        cur_roll = float(cam.get("roll_deg", 0.0))
        cam["roll_deg"] = 14.0 if cur_roll < -4.0 else -14.0
        return True

    cx = float(cam.get("x", 0.0))
    cy = float(cam.get("y", 1.48))
    cz = float(cam.get("z", 3.15))
    dist = max(0.85, math.sqrt((cx - tx) ** 2 + (cy - ty) ** 2 + (cz - tz) ** 2))
    horiz_x, horiz_z = cx - tx, cz - tz
    horiz_len = math.hypot(horiz_x, horiz_z)
    if horiz_len < 1e-4:
        ux, uz = 0.0, 1.0
    else:
        ux, uz = horiz_x / horiz_len, horiz_z / horiz_len

    if angle_preset == "eye_level":
        pitch_rad = 0.0
    elif angle_preset == "low_angle":
        pitch_rad = math.radians(-22.0)  # camera below target looking up
    else:  # high_angle
        pitch_rad = math.radians(28.0)   # camera above target looking down

    new_h = max(0.55, dist * math.cos(pitch_rad))
    new_y = _clamp_float(ty + dist * math.sin(pitch_rad), 0.25, 4.35, 1.48)
    cam["target_x"] = round(tx, 3)
    cam["target_y"] = round(ty, 3)
    cam["target_z"] = round(tz, 3)
    cam["x"] = round(_clamp_float(tx + ux * new_h, -8.0, 8.0, 0.0), 3)
    cam["y"] = round(new_y, 3)
    cam["z"] = round(_clamp_float(tz + uz * new_h, -8.0, 9.0, 3.15), 3)
    cam["roll_deg"] = 0.0
    return True


def apply_reverse_shot(
    spec: Dict[str, Any],
    active_actor_id: Optional[str] = None,
) -> bool:
    """Flip camera to the opposite reverse shot while strictly obeying the 180-degree axis rule."""
    cam = spec["camera"]
    actors = spec.get("actors", [])
    cx, cy, cz = float(cam.get("x", 0.0)), float(cam.get("y", 1.48)), float(cam.get("z", 3.15))
    tx, ty, tz = float(cam.get("target_x", 0.0)), float(cam.get("target_y", 1.24)), float(cam.get("target_z", 0.0))

    if len(actors) >= 2:
        a = actors[0]
        b = actors[1]
        if active_actor_id:
            sel = next((act for act in actors if act["id"] == active_actor_id), None)
            if sel is not None:
                others = [act for act in actors if act["id"] != sel["id"]]
                if others:
                    nearest = min(
                        others,
                        key=lambda o: math.hypot(float(o["x"]) - float(sel["x"]), float(o["z"]) - float(sel["z"])),
                    )
                    a, b = sel, nearest

        ax, az = float(a["x"]), float(a["z"])
        bx, bz = float(b["x"]), float(b["z"])
        abx, abz = bx - ax, bz - az
        ab_len = math.hypot(abx, abz)
        if ab_len >= 0.15:
            ux, uz = abx / ab_len, abz / ab_len
            mx, mz = (ax + bx) * 0.5, (az + bz) * 0.5
            # Unit normal perpendicular to 180-degree axis
            nx, nz = -uz, ux
            vcx, vcz = cx - mx, cz - mz
            along_c = vcx * ux + vcz * uz
            perp_c = vcx * nx + vcz * nz
            # Reflect ONLY along the axis so camera stays strictly on the SAME side of the 180-degree line
            new_cx = mx - along_c * ux + perp_c * nx
            new_cz = mz - along_c * uz + perp_c * nz

            vtx, vtz = tx - mx, tz - mz
            along_t = vtx * ux + vtz * uz
            perp_t = vtx * nx + vtz * nz
            new_tx = mx - along_t * ux + perp_t * nx
            new_tz = mz - along_t * uz + perp_t * nz

            # Pick the newly-targeted actor's eye/focus height for clean vertical framing
            d_a = math.hypot(new_tx - ax, new_tz - az)
            d_b = math.hypot(new_tx - bx, new_tz - bz)
            tgt_act = a if d_a <= d_b else b
            new_ty = float(tgt_act.get("y", 0.0)) + ACTOR_FOCUS_Y.get(str(tgt_act.get("pose", "standing")), 1.38) * float(tgt_act.get("scale", 1.0))

            cam["x"] = round(_clamp_float(new_cx, -8.0, 8.0, 0.0), 3)
            cam["z"] = round(_clamp_float(new_cz, -8.0, 9.0, 3.15), 3)
            cam["target_x"] = round(_clamp_float(new_tx, -6.0, 6.0, 0.0), 3)
            cam["target_y"] = round(_clamp_float(new_ty, 0.25, 3.5, ty), 3)
            cam["target_z"] = round(_clamp_float(new_tz, -7.5, 6.0, 0.0), 3)
            cam["roll_deg"] = round(-float(cam.get("roll_deg", 0.0)), 1)
            return True

    # Single-actor or coincident fallback: orbit 180 degrees across target in XZ
    new_cx = 2.0 * tx - cx
    new_cz = 2.0 * tz - cz
    cam["x"] = round(_clamp_float(new_cx, -8.0, 8.0, 0.0), 3)
    cam["z"] = round(_clamp_float(new_cz, -8.0, 9.0, 3.15), 3)
    cam["roll_deg"] = round(-float(cam.get("roll_deg", 0.0)), 1)
    return True


def mirror_spec_horizontal(spec: Dict[str, Any]) -> None:
    """Mirror the entire stage (camera, actors, props) horizontally across X = 0."""
    cam = spec["camera"]
    cam["x"] = round(_clamp_float(-float(cam.get("x", 0.0)), -8.0, 8.0, 0.0), 3)
    cam["target_x"] = round(_clamp_float(-float(cam.get("target_x", 0.0)), -6.0, 6.0, 0.0), 3)
    cam["roll_deg"] = round(-float(cam.get("roll_deg", 0.0)), 1)
    for actor in spec.get("actors", []):
        actor["x"] = round(_clamp_float(-float(actor.get("x", 0.0)), -5.5, 5.5, 0.0), 3)
        actor["yaw"] = round(_wrap_deg(-float(actor.get("yaw", 0.0))), 1)
        actor["head_yaw"] = round(_clamp_float(-float(actor.get("head_yaw", 0.0)), -60.0, 60.0, 0.0), 1)
    for prop in spec.get("props", []):
        prop["x"] = round(_clamp_float(-float(prop.get("x", 0.0)), -6.0, 6.0, 0.0), 3)
        prop["yaw"] = round(_wrap_deg(-float(prop.get("yaw", 0.0))), 1)


def face_actor_toward_camera(spec: Dict[str, Any], actor_id: str) -> bool:
    """Rotate *actor_id* to face directly toward the current camera position."""
    actor = next((a for a in spec.get("actors", []) if a["id"] == actor_id), None)
    if actor is None:
        return False
    cam = spec["camera"]
    dx = float(cam.get("x", 0.0)) - float(actor.get("x", 0.0))
    dz = float(cam.get("z", 3.15)) - float(actor.get("z", 0.0))
    if math.hypot(dx, dz) < 1e-4:
        return False
    actor["yaw"] = round(_wrap_deg(math.degrees(math.atan2(dx, dz))), 1)
    actor["head_yaw"] = 0.0
    return True


def face_actor_toward_other(spec: Dict[str, Any], actor_id: str) -> bool:
    """Rotate *actor_id* to face the nearest other actor on stage."""
    actors = spec.get("actors", [])
    actor = next((a for a in actors if a["id"] == actor_id), None)
    if actor is None or len(actors) < 2:
        return False
    others = [a for a in actors if a["id"] != actor_id]
    ax, az = float(actor.get("x", 0.0)), float(actor.get("z", 0.0))
    other = min(others, key=lambda o: math.hypot(float(o.get("x", 0.0)) - ax, float(o.get("z", 0.0)) - az))
    dx = float(other.get("x", 0.0)) - ax
    dz = float(other.get("z", 0.0)) - az
    if math.hypot(dx, dz) < 1e-4:
        return False
    actor["yaw"] = round(_wrap_deg(math.degrees(math.atan2(dx, dz))), 1)
    actor["head_yaw"] = 0.0
    return True


def evaluate_motion_camera(spec: Dict[str, Any], t_norm: float) -> Dict[str, Any]:
    """Return a non-mutating copy of *spec* with its camera animated at progress t_norm in [0, 1]."""
    motion = str(spec.get("camera_motion") or "static")
    t = max(0.0, min(1.0, float(t_norm)))
    if motion == "static" or t <= 1e-4:
        return spec
    ease = t * t * (3.0 - 2.0 * t)
    cam = dict(spec.get("camera", {}))
    cx, cy, cz = float(cam.get("x", 0.0)), float(cam.get("y", 1.48)), float(cam.get("z", 3.15))
    tx, ty, tz = float(cam.get("target_x", 0.0)), float(cam.get("target_y", 1.24)), float(cam.get("target_z", 0.0))
    basis = compute_camera_basis(cam)
    dist = max(0.4, basis["dist"])
    fx, fy, fz = basis["forward"]
    rx, ry, rz = basis["right"]

    if motion == "dolly_in":
        delta = min(max(0.0, dist - 0.72), dist * 0.34) * ease
        cam["x"] = round(_clamp_float(cx + fx * delta, -8.0, 8.0, cx), 3)
        cam["y"] = round(_clamp_float(cy + fy * delta, 0.20, 4.50, cy), 3)
        cam["z"] = round(_clamp_float(cz + fz * delta, -8.0, 9.0, cz), 3)
    elif motion == "dolly_out":
        delta = min(2.4, dist * 0.38) * ease
        cam["x"] = round(_clamp_float(cx - fx * delta, -8.0, 8.0, cx), 3)
        cam["y"] = round(_clamp_float(cy - fy * delta, 0.20, 4.50, cy), 3)
        cam["z"] = round(_clamp_float(cz - fz * delta, -8.0, 9.0, cz), 3)
    elif motion in ("truck_left", "truck_right"):
        sgn = 1.0 if motion == "truck_right" else -1.0
        delta = min(1.5, max(0.75, dist * 0.32)) * ease * sgn
        cam["x"] = round(_clamp_float(cx + rx * delta, -8.0, 8.0, cx), 3)
        cam["z"] = round(_clamp_float(cz + rz * delta, -8.0, 9.0, cz), 3)
        cam["target_x"] = round(_clamp_float(tx + rx * delta, -6.0, 6.0, tx), 3)
        cam["target_z"] = round(_clamp_float(tz + rz * delta, -7.5, 6.0, tz), 3)
    elif motion in ("tilt_up", "tilt_down"):
        sgn = 1.0 if motion == "tilt_up" else -1.0
        cur_p = camera_to_blender_params(cam)["pitch_deg"]
        apply_camera_rotation(cam, pitch_deg=max(-70.0, min(70.0, cur_p + 18.0 * ease * sgn)))
    elif motion == "orbit":
        # Match blocking map's CCW orbit arc (~52 degrees around target)
        ang = math.radians(52.0) * ease
        vx, vz = cx - tx, cz - tz
        cos_a, sin_a = math.cos(ang), math.sin(ang)
        new_cx = tx + vx * cos_a - vz * sin_a
        new_cz = tz + vx * sin_a + vz * cos_a
        cam["x"] = round(_clamp_float(new_cx, -8.0, 8.0, cx), 3)
        cam["z"] = round(_clamp_float(new_cz, -8.0, 9.0, cz), 3)

    out = dict(spec)
    out["camera"] = cam
    return out


def _classify_relative_facing(
    actor_x: float,
    actor_z: float,
    actor_yaw_deg: float,
    head_yaw_deg: float,
    cam_x: float,
    cam_z: float,
) -> str:
    to_cam_x = cam_x - actor_x
    to_cam_z = cam_z - actor_z
    if math.hypot(to_cam_x, to_cam_z) < 1e-4:
        return "front"
    to_cam_angle = math.degrees(math.atan2(to_cam_x, to_cam_z))
    body_rel = _wrap_deg(to_cam_angle - actor_yaw_deg)
    # Positive body_rel means camera is to actor's left, so actor faces right of camera frame.
    if abs(body_rel) > 125.0 and abs(head_yaw_deg) >= 28.0:
        return "over_shoulder_look"
    eff_rel = _wrap_deg(to_cam_angle - (actor_yaw_deg + head_yaw_deg * 0.6))
    a = abs(eff_rel)
    if a <= 24.0:
        return "front"
    if a <= 65.0:
        return "three_quarter_right" if eff_rel > 0 else "three_quarter_left"
    if a <= 115.0:
        return "right" if eff_rel > 0 else "left"
    return "back"


def analyze_shot_metrics(raw_spec: Dict[str, Any]) -> Dict[str, Any]:
    """Compute physical lens/angle/shot-size/facing metrics directly from 3D geometry."""
    spec = normalize_spec(raw_spec)
    cam = spec["camera"]
    basis = compute_camera_basis(cam)
    sw, sh = sensor_size_mm(spec["aspect_ratio"])

    actor_metrics: List[Dict[str, Any]] = []
    shot_warnings: List[Dict[str, Any]] = []
    is_ots = spec.get("template") == "over_shoulder"
    for idx, actor in enumerate(spec["actors"]):
        ax = float(actor["x"])
        ay = float(actor.get("y", 0.0))
        az = float(actor["z"])
        sc = float(actor["scale"])
        pose = actor["pose"]
        total_h = ACTOR_HEIGHT_M.get(pose, 1.70) * sc
        focus_y = ay + ACTOR_FOCUS_Y.get(pose, 1.38) * sc
        eye_y = ay + ACTOR_EYE_Y.get(pose, 1.58) * sc
        shoulder_y = ay + total_h * (0.81 if pose in ("standing", "walking", "leaning") else 0.72)
        yaw_rad = math.radians(float(actor.get("yaw", 0.0)))
        sh_rx = 0.21 * sc * math.cos(yaw_rad)
        sh_rz = -0.21 * sc * math.sin(yaw_rad)

        dist_m = math.sqrt(
            (ax - cam["x"]) ** 2 + (focus_y - cam["y"]) ** 2 + (az - cam["z"]) ** 2
        )
        proj_c = project_point_3d((ax, focus_y, az), basis, sw, sh)
        proj_top = project_point_3d((ax, ay + total_h, az), basis, sw, sh)
        proj_eye = project_point_3d((ax, eye_y, az), basis, sw, sh)
        proj_bot = project_point_3d((ax, ay, az), basis, sw, sh)
        proj_sl = project_point_3d((ax - sh_rx, shoulder_y, az - sh_rz), basis, sw, sh)
        proj_sr = project_point_3d((ax + sh_rx, shoulder_y, az + sh_rz), basis, sw, sh)

        if proj_c is not None:
            ndc_x, ndc_y, cz = proj_c
            zone = _classify_screen_zone(ndc_x)
        else:
            ndc_x, ndc_y, cz = 0.0, 0.0, -1.0
            zone = "offscreen"

        if proj_top is not None and proj_bot is not None:
            height_frac = abs(proj_top[1] - proj_bot[1]) * 0.5
        elif cz > 0.15:
            # Analytic vertical coverage when feet/head extend past camera plane
            height_frac = (total_h / cz) * (basis["focal_mm"] / sh)
        else:
            height_frac = 0.0

        head_top_pct: Optional[int] = (
            int(round((proj_top[1] * 0.5 + 0.5) * 100.0)) if proj_top is not None else None
        )
        actor_warns: List[str] = []
        is_ots_fg = is_ots and idx == 1

        any_shoulder_in_x = any(
            sp is not None and abs(sp[0]) <= 1.02 for sp in (proj_sl, proj_sr)
        )
        eye_in_y = proj_eye is not None and abs(proj_eye[1]) <= 1.02
        offscreen = (
            cz <= 0.15
            or (abs(ndc_x) > 1.08 and not any_shoulder_in_x)
            or (abs(ndc_y) > 1.10 and not eye_in_y)
        )

        if offscreen:
            code = "fg_offscreen" if is_ots_fg else "offscreen"
            actor_warns.append(code)
            shot_warnings.append(
                {
                    "actor_idx": idx,
                    "actor_id": actor["id"],
                    "character_id": actor["character_id"],
                    "code": code,
                    "head_top_pct": head_top_pct,
                }
            )
        elif not is_ots_fg:
            if (proj_top is None or proj_top[1] > 0.99) and proj_eye is not None:
                actor_warns.append("head_clipped")
                shot_warnings.append(
                    {
                        "actor_idx": idx,
                        "actor_id": actor["id"],
                        "character_id": actor["character_id"],
                        "code": "head_clipped",
                        "head_top_pct": head_top_pct,
                    }
                )
            if height_frac >= 3.60:
                actor_warns.append("too_close")
                shot_warnings.append(
                    {
                        "actor_idx": idx,
                        "actor_id": actor["id"],
                        "character_id": actor["character_id"],
                        "code": "too_close",
                        "head_top_pct": head_top_pct,
                    }
                )
            if pose != "lying" and abs(ndc_x) <= 1.0:
                sh_clip = any(
                    sp is not None and abs(sp[1]) <= 0.98 and abs(sp[0]) > 1.03
                    for sp in (proj_sl, proj_sr)
                )
                if sh_clip:
                    actor_warns.append("shoulder_clipped")
                    shot_warnings.append(
                        {
                            "actor_idx": idx,
                            "actor_id": actor["id"],
                            "character_id": actor["character_id"],
                            "code": "shoulder_clipped",
                            "head_top_pct": head_top_pct,
                        }
                    )

        shot_size = _classify_shot_size(height_frac) if cz > 0.15 else "wide"
        rel_facing = _classify_relative_facing(
            ax, az, float(actor["yaw"]), float(actor["head_yaw"]), cam["x"], cam["z"]
        )
        actor_metrics.append({
            "id": actor["id"],
            "character_id": actor["character_id"],
            "dist_m": dist_m,
            "cam_z": cz,
            "screen_x_ndc": ndc_x,
            "screen_y_ndc": ndc_y,
            "screen_zone": zone,
            "height_frac": height_frac,
            "head_top_pct": head_top_pct,
            "warnings": actor_warns,
            "shot_size": shot_size,
            "relative_facing": rel_facing,
        })

    # Determine primary shot size from actor closest to frame center (fallback actor 0)
    visible = [m for m in actor_metrics if m["screen_zone"] != "offscreen"]
    primary = min(visible, key=lambda m: abs(m["screen_x_ndc"])) if visible else (actor_metrics[0] if actor_metrics else None)

    return {
        "focal_mm": int(cam["focal_mm"]),
        "cam_height_m": float(cam["y"]),
        "cam_dist_m": float(basis["dist"]),
        "pitch_deg": float(basis["pitch_deg"]),
        "yaw_deg": float(basis["yaw_deg"]),
        "roll_deg": float(cam["roll_deg"]),
        "fov_h_deg": camera_horizontal_fov_deg(cam["focal_mm"], spec["aspect_ratio"]),
        "angle_key": _classify_angle(basis["pitch_deg"]),
        "primary_shot_size": primary["shot_size"] if primary else "wide",
        "actors": actor_metrics,
        "warnings": shot_warnings,
    }


# ---------------------------------------------------------------------------
# Localized Labels & AI / Summary Serialization
# ---------------------------------------------------------------------------

def template_label(tmpl: str, lang: str) -> str:
    table = {
        "rule_of_thirds": {"zh": "三分构图", "en": "Rule of Thirds", "ja": "三分割構図"},
        "center": {"zh": "中心构图", "en": "Center", "ja": "中央構図"},
        "symmetry": {"zh": "对称构图", "en": "Symmetry", "ja": "対称構図"},
        "foreground_frame": {"zh": "前景框架", "en": "Foreground Frame", "ja": "前景フレーム"},
        "over_shoulder": {"zh": "过肩镜头", "en": "Over-the-Shoulder", "ja": "肩越しショット"},
        "negative_space": {"zh": "留白构图", "en": "Negative Space", "ja": "余白構図"},
        "low_angle": {"zh": "仰视构图", "en": "Low Angle", "ja": "ローアングル"},
        "high_angle": {"zh": "俯视构图", "en": "High Angle", "ja": "ハイアングル"},
        "pov": {"zh": "第一视角 POV", "en": "POV", "ja": "一人称 POV"},
        "diagonal": {"zh": "对角线构图", "en": "Diagonal", "ja": "対角線構図"},
    }
    return table.get(tmpl, table["rule_of_thirds"]).get(lang, tmpl)


def angle_label(angle_key: str, lang: str) -> str:
    table = {
        "bird_eye": {"zh": "大俯拍", "en": "bird's-eye", "ja": "俯瞰"},
        "high_angle": {"zh": "俯拍", "en": "high angle", "ja": "ハイアングル"},
        "eye_level": {"zh": "平视", "en": "eye-level", "ja": "アイレベル"},
        "low_angle": {"zh": "仰拍", "en": "low angle", "ja": "ローアングル"},
        "worm_eye": {"zh": "大仰拍", "en": "worm's-eye", "ja": "煽り"},
    }
    return table.get(angle_key, table["eye_level"]).get(lang, angle_key)


def shot_size_label(key: str, lang: str) -> str:
    table = {
        "wide": {"zh": "远景", "en": "wide", "ja": "ロング"},
        "full_body": {"zh": "全身", "en": "full shot", "ja": "全身"},
        "knees": {"zh": "七分景", "en": "3/4 shot", "ja": "ニーショット"},
        "half_body": {"zh": "半身中景", "en": "medium", "ja": "ウエスト"},
        "bust": {"zh": "胸像近景", "en": "MCU", "ja": "バスト"},
        "head_closeup": {"zh": "特写", "en": "close-up", "ja": "アップ"},
    }
    return table.get(key, table["half_body"]).get(lang, key)


def zone_label(zone: str, lang: str) -> str:
    table = {
        "far_left": {"zh": "最左侧", "en": "far left", "ja": "左端"},
        "left_third": {"zh": "左三分", "en": "left third", "ja": "左三分"},
        "center": {"zh": "画面中央", "en": "center", "ja": "中央"},
        "right_third": {"zh": "右三分", "en": "right third", "ja": "右三分"},
        "far_right": {"zh": "最右侧", "en": "far right", "ja": "右端"},
        "offscreen": {"zh": "画外", "en": "offscreen", "ja": "画外"},
    }
    return table.get(zone, table["center"]).get(lang, zone)


def _facing_text(key: str, lang: str) -> str:
    table = {
        "front": {"zh": "正面朝镜头", "en": "facing camera", "ja": "正面向き"},
        "three_quarter_left": {"zh": "左前 3/4", "en": "3/4 left", "ja": "左斜め前 3/4"},
        "three_quarter_right": {"zh": "右前 3/4", "en": "3/4 right", "ja": "右斜め前 3/4"},
        "left": {"zh": "侧身朝左", "en": "profile left", "ja": "横顔・左"},
        "right": {"zh": "侧身朝右", "en": "profile right", "ja": "横顔・右"},
        "back": {"zh": "背对镜头", "en": "back view", "ja": "後ろ姿"},
        "over_shoulder_look": {"zh": "回眸侧视", "en": "looking over shoulder", "ja": "振り返り"},
    }
    return table.get(key, table["front"]).get(lang, key)


def _pose_label(pose: str, lang: str) -> str:
    table = {
        "standing": {"zh": "站立", "en": "standing", "ja": "立ち"},
        "walking": {"zh": "行进", "en": "walking", "ja": "歩行"},
        "sitting": {"zh": "坐姿", "en": "sitting", "ja": "座り"},
        "crouching": {"zh": "蹲姿", "en": "crouching", "ja": "しゃがみ"},
        "leaning": {"zh": "侧倚", "en": "leaning", "ja": "寄りかかり"},
        "lying": {"zh": "躺姿", "en": "lying", "ja": "横臥"},
    }
    return table.get(pose, table["standing"]).get(lang, pose)


def sub_pose_label(sub_pose: str, lang: str) -> str:
    table = {
        "neutral": {"zh": "自然站立", "en": "neutral stand", "ja": "自然立ち"},
        "arms_crossed": {"zh": "双臂抱胸", "en": "arms crossed", "ja": "腕組み"},
        "hands_hips": {"zh": "双手叉腰", "en": "hands on hips", "ja": "腰に手"},
        "reaching_out": {"zh": "抬手前伸", "en": "reaching out", "ja": "手を伸ばす"},
        "hand_to_hair": {"zh": "抬手撩发", "en": "brushing hair", "ja": "髪を触る"},
        "stroll": {"zh": "缓步前行", "en": "strolling", "ja": "歩行"},
        "running": {"zh": "奔跑冲刺", "en": "running", "ja": "走り"},
        "turn_back": {"zh": "行进回眸", "en": "walking look-back", "ja": "歩き振り返り"},
        "sit_relaxed": {"zh": "放松端坐", "en": "relaxed sit", "ja": "リラックス座り"},
        "sit_desk": {"zh": "伏案撑桌", "en": "leaning on desk", "ja": "机に頬杖"},
        "sit_crossed": {"zh": "翘腿斜坐", "en": "legs crossed", "ja": "脚組み座り"},
        "sit_hug_knees": {"zh": "抱膝蜷坐", "en": "hugging knees", "ja": "体育座り"},
        "crouch_inspect": {"zh": "蹲地查看", "en": "crouch inspecting", "ja": "しゃがみ観察"},
        "kneel_one": {"zh": "单膝跪地", "en": "one-knee kneel", "ja": "片膝立ち"},
        "crouch_hide": {"zh": "低伏躲避", "en": "low tuck", "ja": "身を潜める"},
        "lean_wall": {"zh": "慵懒倚墙", "en": "leaning on wall", "ja": "壁もたれ"},
        "lean_railing": {"zh": "凭栏远眺", "en": "leaning on rail", "ja": "手すりもたれ"},
        "lie_supine": {"zh": "仰卧平躺", "en": "lying supine", "ja": "仰向け"},
        "lie_side": {"zh": "侧卧蜷躺", "en": "lying on side", "ja": "横向き寝"},
        "lie_prop": {"zh": "半躺撑肘", "en": "propped on elbows", "ja": "肘つき横臥"},
    }
    return table.get(sub_pose, table["neutral"]).get(lang, sub_pose)


def expression_label(expr: str, lang: str) -> str:
    table = {
        "calm": {"zh": "平静自然", "en": "calm", "ja": "穏やか"},
        "gentle_smile": {"zh": "轻笑温柔", "en": "gentle smile", "ja": "微笑み"},
        "focused": {"zh": "专注凝视", "en": "focused", "ja": "集中"},
        "melancholy": {"zh": "低落惆怅", "en": "melancholy", "ja": "憂い"},
        "surprised": {"zh": "微怔惊讶", "en": "surprised", "ja": "驚き"},
        "alert": {"zh": "警觉凛然", "en": "alert", "ja": "警戒"},
        "eyes_closed": {"zh": "闭目沉思", "en": "eyes closed", "ja": "目を閉じる"},
        "shy_avert": {"zh": "微赧移目", "en": "shy gaze away", "ja": "照れ視線逸らし"},
    }
    return table.get(expr, table["calm"]).get(lang, expr)


def prop_kind_label(kind: str, lang: str) -> str:
    table = {
        "doorway": {"zh": "门框", "en": "doorway", "ja": "ドア枠"},
        "window": {"zh": "窗框", "en": "window", "ja": "窓枠"},
        "pillar": {"zh": "立柱", "en": "pillar", "ja": "柱"},
        "wall": {"zh": "墙面", "en": "wall", "ja": "壁"},
        "table": {"zh": "桌子", "en": "table", "ja": "机"},
        "chair": {"zh": "椅子", "en": "chair", "ja": "椅子"},
        "sofa": {"zh": "沙发", "en": "sofa", "ja": "ソファ"},
        "railing": {"zh": "栏杆", "en": "railing", "ja": "手すり"},
        "stairs": {"zh": "台阶", "en": "stairs", "ja": "階段"},
        "block": {"zh": "参考块", "en": "block", "ja": "ブロック"},
    }
    return table.get(kind, table["block"]).get(lang, kind)


def camera_motion_label(key: str, lang: str = "zh") -> str:
    table = {
        "static": {"zh": "静止", "en": "Static", "ja": "固定"},
        "dolly_in": {"zh": "慢推", "en": "Dolly In", "ja": "ドリーイン"},
        "dolly_out": {"zh": "缓拉", "en": "Dolly Out", "ja": "ドリーアウト"},
        "truck_left": {"zh": "左移", "en": "Truck Left", "ja": "左移動"},
        "truck_right": {"zh": "右移", "en": "Truck Right", "ja": "右移動"},
        "tilt_up": {"zh": "上摇", "en": "Tilt Up", "ja": "チルトアップ"},
        "tilt_down": {"zh": "下摇", "en": "Tilt Down", "ja": "チルトダウン"},
        "orbit": {"zh": "环绕", "en": "Orbit", "ja": "回り込み"},
    }
    return table.get(key, table["static"]).get(lang, key)


def lighting_label(key: str, lang: str = "zh") -> str:
    table = {
        "front": {"zh": "顺光", "en": "Front Key", "ja": "順光"},
        "side_left": {"zh": "左侧光", "en": "Left Side", "ja": "左サイド光"},
        "side_right": {"zh": "右侧光", "en": "Right Side", "ja": "右サイド光"},
        "backlight": {"zh": "逆光轮廓", "en": "Backlight", "ja": "逆光リム"},
        "top": {"zh": "顶光", "en": "Top Light", "ja": "トップ光"},
        "soft": {"zh": "柔光", "en": "Soft Light", "ja": "ソフト光"},
    }
    return table.get(key, table["front"]).get(lang, key)


def _char_short_name(char_id: Optional[str], characters_map: Dict[str, Any], lang: str) -> str:
    char = characters_map.get(char_id) if char_id else None
    if char is not None:
        return getattr(char, "name", "") or getattr(char, "alias", "") or "?"
    return "通用人偶" if lang == "zh" else ("人物モデル" if lang == "ja" else "Mannequin")


def format_composition_summary(
    raw_spec: Optional[Dict[str, Any]],
    project: ScriptProject,
    lang: str = "zh",
) -> str:
    spec = normalize_spec(raw_spec)
    m = analyze_shot_metrics(spec)
    cmap = {c.id: c for c in project.characters}

    parts = [
        template_label(spec["template"], lang),
        spec["aspect_ratio"],
        f"{m['focal_mm']}mm",
        angle_label(m["angle_key"], lang),
        shot_size_label(m["primary_shot_size"], lang),
    ]
    names = [_char_short_name(a.get("character_id"), cmap, lang) for a in spec["actors"]]
    out = " · ".join(parts)
    if names:
        out += " | " + " + ".join(names)
    return out


def build_composition_summary_parts(
    raw_spec: Optional[Dict[str, Any]],
    project: ScriptProject,
    lang: str = "zh",
) -> Dict[str, str]:
    """Return structured single-line summary parts plus full AI summary for tooltip/copy."""
    spec = normalize_spec(raw_spec)
    m = analyze_shot_metrics(spec)
    cmap = {c.id: c for c in project.characters}

    meta_bits = [
        template_label(spec["template"], lang),
        spec["aspect_ratio"],
        f"{m['focal_mm']}mm",
        f"机高 {m['cam_height_m']:.2f}m" if lang == "zh" else (
            f"カメラ高 {m['cam_height_m']:.2f}m" if lang == "ja" else f"cam H {m['cam_height_m']:.2f}m"
        ),
        f"{angle_label(m['angle_key'], lang)} {m['pitch_deg']:+.0f}°",
    ]
    if abs(m["roll_deg"]) >= 1.5:
        meta_bits.append(
            f"滚转 {m['roll_deg']:+.0f}°" if lang == "zh" else (
                f"ロール {m['roll_deg']:+.0f}°" if lang == "ja" else f"roll {m['roll_deg']:+.0f}°"
            )
        )
    if spec["camera_motion"] != "static":
        m_pfx = "运镜 " if lang == "zh" else ("カメラワーク " if lang == "ja" else "motion ")
        meta_bits.append(m_pfx + camera_motion_label(spec["camera_motion"], lang))
    if spec["lighting"] != "front":
        l_pfx = "光位 " if lang == "zh" else ("ライティング " if lang == "ja" else "light ")
        meta_bits.append(l_pfx + lighting_label(spec["lighting"], lang))

    actor_items: List[str] = []
    for idx, (actor, am) in enumerate(zip(spec["actors"], m["actors"])):
        cid = actor.get("character_id")
        ch = cmap.get(cid) if cid else None
        who = (ch.name or ch.alias or "?") if ch is not None else _char_short_name(None, cmap, lang)
        sub_p = str(actor.get("sub_pose") or DEFAULT_SUB_POSE_BY_POSE.get(actor["pose"], "neutral"))
        if sub_p != DEFAULT_SUB_POSE_BY_POSE.get(actor["pose"]):
            pose_txt = f"{_pose_label(actor['pose'], lang)}·{sub_pose_label(sub_p, lang)}"
        else:
            pose_txt = _pose_label(actor["pose"], lang)
        bits = [
            f"B{idx + 1} {who}",
            zone_label(am["screen_zone"], lang),
            f"{am['dist_m']:.1f}m",
            shot_size_label(am["shot_size"], lang),
            pose_txt,
            _facing_text(am["relative_facing"], lang),
        ]
        expr = str(actor.get("expression") or "calm")
        if expr != "calm":
            bits.append(expression_label(expr, lang))
        elev = float(actor.get("y", 0.0))
        if abs(elev) >= 0.15:
            z_pfx = "离地 " if lang == "zh" else ("高さ " if lang == "ja" else "elev ")
            bits.append(f"{z_pfx}{elev:+.1f}m")
        if actor.get("action"):
            bits.append(actor["action"])
        actor_items.append(" · ".join(bits))

    stage_bits: List[str] = []
    if spec["props"]:
        prop_parts: List[str] = []
        for p in spec["props"]:
            lbl = p["label"] or prop_kind_label(p["kind"], lang)
            rel_d = math.hypot(p["x"] - spec["camera"]["x"], p["z"] - spec["camera"]["z"])
            prop_parts.append(f"{lbl} ({rel_d:.1f}m)")
        p_hdr = "景物：" if lang == "zh" else ("小物：" if lang == "ja" else "Props: ")
        stage_bits.append(p_hdr + " / ".join(prop_parts))
    if spec["environment"]:
        e_hdr = "环境：" if lang == "zh" else ("環境：" if lang == "ja" else "Env: ")
        stage_bits.append(e_hdr + spec["environment"])

    warn_line = format_framing_warnings(spec, m, project, lang=lang)
    return {
        "meta": " · ".join(meta_bits),
        "actors_line": "  ｜  ".join(actor_items),
        "stage_line": "  ｜  ".join(stage_bits),
        "warnings_line": warn_line,
        "full": serialize_composition_for_ai(spec, project, lang=lang),
    }


_WARN_LABELS: Dict[str, Dict[str, str]] = {
    "offscreen": {"zh": "画外", "en": "offscreen", "ja": "画外"},
    "fg_offscreen": {"zh": "前景角色画外", "en": "foreground offscreen", "ja": "前景キャラ画外"},
    "head_clipped": {"zh": "头顶裁切", "en": "head clipped", "ja": "頭頂切れ"},
    "too_close": {"zh": "过近(仅露局部头部)", "en": "too close (partial head only)", "ja": "近すぎ(頭部一部のみ)"},
    "shoulder_clipped": {"zh": "肩部出框", "en": "shoulder clipped", "ja": "肩が画枠外"},
}


def format_framing_warnings(
    spec: Dict[str, Any],
    metrics: Dict[str, Any],
    project: Optional[ScriptProject] = None,
    lang: str = "zh",
) -> str:
    """Format concise framing/clipping warnings for mirror comments and Composition Desk UI."""
    warnings = metrics.get("warnings") or []
    if not warnings:
        return ""
    cmap = {c.id: c for c in project.characters} if project is not None else {}
    parts: List[str] = []
    for w in warnings:
        idx = int(w.get("actor_idx", 0))
        code = str(w.get("code") or "")
        lbl = _WARN_LABELS.get(code, {}).get(lang, code)
        if code == "fg_offscreen":
            parts.append(f"B{idx + 1}{lbl}" if lang != "en" else f"B{idx + 1} {lbl}")
            continue
        cid = w.get("character_id")
        ch = cmap.get(cid) if cid else None
        if ch is not None and (ch.name or ch.alias):
            nm = ch.name or ch.alias
            who = f"B{idx + 1}「{nm}」" if lang != "en" else f"B{idx + 1} '{nm}' "
        else:
            who = f"B{idx + 1}" if lang != "en" else f"B{idx + 1} "
        if code == "head_clipped" and w.get("head_top_pct") is not None:
            lbl = f"{lbl}(y={int(w['head_top_pct'])}%)"
        parts.append(f"{who}{lbl}")
    if lang == "zh":
        return "⚠️ 告警：" + "、".join(parts)
    if lang == "ja":
        return "⚠️ 警告：" + "、".join(parts)
    return "⚠️ Warning: " + ", ".join(parts)


def serialize_composition_for_ai(
    raw_spec: Optional[Dict[str, Any]],
    project: ScriptProject,
    char_image_index: Optional[Dict[str, int]] = None,
    lang: str = "zh",
) -> str:
    """Serialize physical 3D camera & blocking data into unambiguous cinematography language."""
    spec = normalize_spec(raw_spec)
    m = analyze_shot_metrics(spec)
    cmap = {c.id: c for c in project.characters}
    img_map = char_image_index or {}

    lens_bits = [
        spec["aspect_ratio"],
        f"{m['focal_mm']}mm",
        f"机高 {m['cam_height_m']:.2f}m" if lang == "zh" else (
            f"カメラ高 {m['cam_height_m']:.2f}m" if lang == "ja" else f"cam H {m['cam_height_m']:.2f}m"
        ),
        f"{angle_label(m['angle_key'], lang)} {m['pitch_deg']:+.0f}°",
    ]
    if abs(m["roll_deg"]) >= 1.5:
        lens_bits.append(
            f"滚转 {m['roll_deg']:+.0f}°" if lang == "zh" else (
                f"ロール {m['roll_deg']:+.0f}°" if lang == "ja" else f"roll {m['roll_deg']:+.0f}°"
            )
        )
    if spec["camera_motion"] != "static":
        m_pfx = "运镜 " if lang == "zh" else ("カメラワーク " if lang == "ja" else "motion ")
        lens_bits.append(m_pfx + camera_motion_label(spec["camera_motion"], lang))
    if spec["lighting"] != "front":
        l_pfx = "光位 " if lang == "zh" else ("ライティング " if lang == "ja" else "light ")
        lens_bits.append(l_pfx + lighting_label(spec["lighting"], lang))

    clauses: List[str] = []
    for idx, (actor, am) in enumerate(zip(spec["actors"], m["actors"])):
        cid = actor.get("character_id")
        ch = cmap.get(cid) if cid else None
        if ch is not None:
            ref_idx = img_map.get(ch.id)
            ref_tag = f"<图片{ref_idx}>" if ref_idx else ""
            who = f"「{ch.name}」{ref_tag}" if lang != "en" else f"'{ch.name}'{ref_tag}"
        else:
            who = _char_short_name(None, cmap, lang)
        sub_p = str(actor.get("sub_pose") or DEFAULT_SUB_POSE_BY_POSE.get(actor["pose"], "neutral"))
        if sub_p != DEFAULT_SUB_POSE_BY_POSE.get(actor["pose"]):
            pose_txt = f"{_pose_label(actor['pose'], lang)}·{sub_pose_label(sub_p, lang)}"
        else:
            pose_txt = _pose_label(actor["pose"], lang)
        details = [
            zone_label(am["screen_zone"], lang),
            f"{am['dist_m']:.1f}m",
            shot_size_label(am["shot_size"], lang),
            pose_txt,
            _facing_text(am["relative_facing"], lang),
        ]
        expr = str(actor.get("expression") or "calm")
        if expr != "calm":
            e_pfx = "神态：" if lang == "zh" else ("表情：" if lang == "ja" else "expr: ")
            details.append(e_pfx + expression_label(expr, lang))
        elev = float(actor.get("y", 0.0))
        if abs(elev) >= 0.15:
            z_pfx = "离地 " if lang == "zh" else ("高さ " if lang == "ja" else "elev ")
            details.append(f"{z_pfx}{elev:+.1f}m")
        if actor.get("action"):
            details.append(actor["action"])
        sep = "，" if lang != "en" else ", "
        clauses.append(f"B{idx + 1}:{who}({sep.join(details)})")

    if spec["props"]:
        prop_parts: List[str] = []
        for p in spec["props"]:
            lbl = p["label"] or prop_kind_label(p["kind"], lang)
            rel_d = math.hypot(p["x"] - spec["camera"]["x"], p["z"] - spec["camera"]["z"])
            prop_parts.append(f"{lbl}({rel_d:.1f}m)")
        p_hdr = "景物：" if lang == "zh" else ("小物：" if lang == "ja" else "Props: ")
        clauses.append(p_hdr + "/".join(prop_parts))

    if spec["environment"]:
        e_hdr = "环境：" if lang == "zh" else ("環境：" if lang == "ja" else "Env: ")
        clauses.append(e_hdr + spec["environment"])

    hdr_word = "3D构图" if lang == "zh" else ("3D構図" if lang == "ja" else "3D Framing")
    sep_main = "；" if lang != "en" else "; "
    warn_txt = format_framing_warnings(spec, m, project, lang=lang)
    if warn_txt:
        clauses.append(warn_txt)
    return f"{hdr_word}[{template_label(spec['template'], lang)} | {' · '.join(lens_bits)}]：" + sep_main.join(clauses)


# ---------------------------------------------------------------------------
# AI Directive Parsing (supports BOTH v2 3D JSON and legacy v1 JSON)
# ---------------------------------------------------------------------------

def _resolve_enum_alias(raw: Any, alias_map: Dict[str, str], valid: Tuple[str, ...], default: str) -> str:
    txt = str(raw or "").strip()
    if not txt:
        return default
    low = txt.lower()
    if low in valid:
        return low
    if low in alias_map:
        return alias_map[low]
    for k, v in alias_map.items():
        if k in low:
            return v
    return default


_TEMPLATE_ALIASES: Dict[str, str] = {
    "三分构图": "rule_of_thirds", "三分": "rule_of_thirds", "rule of thirds": "rule_of_thirds", "三分割": "rule_of_thirds",
    "中心构图": "center", "居中构图": "center", "中心": "center", "center": "center", "中央構図": "center",
    "对称构图": "symmetry", "对称": "symmetry", "symmetry": "symmetry", "対称": "symmetry",
    "前景框架": "foreground_frame", "前景框式": "foreground_frame", "框架构图": "foreground_frame", "前景フレーム": "foreground_frame",
    "过肩镜头": "over_shoulder", "过肩构图": "over_shoulder", "过肩": "over_shoulder", "ots": "over_shoulder", "肩越し": "over_shoulder",
    "留白构图": "negative_space", "留白": "negative_space", "negative space": "negative_space", "余白": "negative_space",
    "仰视构图": "low_angle", "仰拍": "low_angle", "仰视": "low_angle", "low angle": "low_angle", "ローアングル": "low_angle",
    "俯视构图": "high_angle", "俯拍": "high_angle", "俯视": "high_angle", "high angle": "high_angle", "ハイアングル": "high_angle",
    "第一视角": "pov", "第一人称": "pov", "主观视角": "pov", "pov": "pov", "一人称": "pov",
    "对角线构图": "diagonal", "对角线": "diagonal", "diagonal": "diagonal", "対角線": "diagonal",
}
_POSE_ALIASES: Dict[str, str] = {
    "站立": "standing", "站": "standing", "stand": "standing", "立ち": "standing",
    "行进": "walking", "行走": "walking", "走": "walking", "跑": "walking", "walk": "walking", "run": "walking", "歩行": "walking",
    "坐姿": "sitting", "坐": "sitting", "sit": "sitting", "座り": "sitting",
    "蹲姿": "crouching", "蹲": "crouching", "跪": "crouching", "crouch": "crouching", "しゃがみ": "crouching",
    "侧倚": "leaning", "倚": "leaning", "靠": "leaning", "lean": "leaning", "寄りかかり": "leaning",
    "躺姿": "lying", "躺": "lying", "卧": "lying", "lie": "lying", "lying": "lying", "横臥": "lying",
}
_SUB_POSE_ALIASES: Dict[str, str] = {
    "自然站立": "neutral", "自然": "neutral", "arms_crossed": "arms_crossed", "抱胸": "arms_crossed", "双臂抱胸": "arms_crossed",
    "叉腰": "hands_hips", "双手叉腰": "hands_hips", "前伸": "reaching_out", "抬手前伸": "reaching_out",
    "撩发": "hand_to_hair", "抬手撩发": "hand_to_hair", "缓步": "stroll", "缓步前行": "stroll",
    "奔跑": "running", "冲刺": "running", "行进回眸": "turn_back", "端坐": "sit_relaxed",
    "伏案": "sit_desk", "撑桌": "sit_desk", "翘腿": "sit_crossed", "斜坐": "sit_crossed",
    "抱膝": "sit_hug_knees", "蜷坐": "sit_hug_knees", "蹲地查看": "crouch_inspect", "查看": "crouch_inspect",
    "单膝跪地": "kneel_one", "跪地": "kneel_one", "低伏": "crouch_hide", "躲避": "crouch_hide",
    "倚墙": "lean_wall", "凭栏": "lean_railing", "远眺": "lean_railing",
    "仰卧": "lie_supine", "平躺": "lie_supine", "侧卧": "lie_side", "蜷躺": "lie_side",
    "半躺": "lie_prop", "撑肘": "lie_prop",
}
_EXPR_ALIASES: Dict[str, str] = {
    "平静": "calm", "自然": "calm", "calm": "calm",
    "轻笑": "gentle_smile", "微笑": "gentle_smile", "温柔": "gentle_smile", "smile": "gentle_smile",
    "专注": "focused", "凝视": "focused", "focus": "focused",
    "低落": "melancholy", "惆怅": "melancholy", "sad": "melancholy",
    "微怔": "surprised", "惊讶": "surprised", "surprise": "surprised",
    "警觉": "alert", "凛然": "alert", "alert": "alert",
    "闭目": "eyes_closed", "闭眼": "eyes_closed", "沉思": "eyes_closed",
    "微赧": "shy_avert", "害羞": "shy_avert", "移目": "shy_avert", "shy": "shy_avert",
}
_PROP_ALIASES: Dict[str, str] = {
    "门框": "doorway", "门": "doorway", "door": "doorway", "door_frame": "doorway", "ドア": "doorway",
    "窗框": "window", "窗": "window", "window_frame": "window", "窓": "window",
    "立柱": "pillar", "柱": "pillar", "柱子": "pillar", "roadside_tree": "pillar", "tree": "pillar",
    "墙面": "wall", "墙": "wall", "壁": "wall",
    "桌子": "table", "桌": "table", "desk": "table", "table_cup": "table", "机": "table",
    "椅子": "chair", "椅": "chair",
    "沙发": "sofa", "couch": "sofa", "长椅": "sofa", "ソファ": "sofa",
    "栏杆": "railing", "护栏": "railing", "围栏": "railing", "阳台栏杆": "railing", "fence": "railing", "手すり": "railing",
    "台阶": "stairs", "楼梯": "stairs", "阶梯": "stairs", "steps": "stairs", "staircase": "stairs", "階段": "stairs",
    "参考块": "block", "方块": "block", "box": "block", "cube": "block",
}
_FRAMING_ALIASES: Dict[str, str] = {
    "全身": "full_body", "full": "full_body", "full body": "full_body",
    "七分": "knees", "七分身": "knees", "膝上": "knees", "3/4": "knees",
    "半身": "half_body", "中景": "half_body", "half": "half_body",
    "胸像": "bust", "近景": "bust", "bust": "bust",
    "特写": "head_closeup", "头部特写": "head_closeup", "head": "head_closeup", "closeup": "head_closeup",
}
_FACING_ALIASES: Dict[str, str] = {
    "正面": "front", "front": "front",
    "左前 3/4": "three_quarter_left", "左前3/4": "three_quarter_left", "左前": "three_quarter_left",
    "右前 3/4": "three_quarter_right", "右前3/4": "three_quarter_right", "右前": "three_quarter_right",
    "朝左": "left", "left": "left",
    "朝右": "right", "right": "right",
    "背影": "back", "背面": "back", "back": "back",
    "回眸": "over_shoulder_look", "回头": "over_shoulder_look",
}
_POS_ALIASES: Dict[str, str] = {
    "左后景": "back_left", "左后": "back_left", "back left": "back_left",
    "右后景": "back_right", "右后": "back_right", "back right": "back_right",
    "左侧": "left", "左": "left", "右侧": "right", "右": "right",
    "居中": "center", "中央": "center", "中": "center",
}
_MOTION_ALIASES: Dict[str, str] = {
    "静止": "static", "固定": "static", "static": "static",
    "慢推": "dolly_in", "推进": "dolly_in", "推镜": "dolly_in", "dolly in": "dolly_in", "dolly_in": "dolly_in", "ドリーイン": "dolly_in",
    "缓拉": "dolly_out", "拉远": "dolly_out", "拉镜": "dolly_out", "dolly out": "dolly_out", "dolly_out": "dolly_out", "ドリーアウト": "dolly_out",
    "左移": "truck_left", "向左平移": "truck_left", "truck left": "truck_left", "truck_left": "truck_left", "左移動": "truck_left",
    "右移": "truck_right", "向右平移": "truck_right", "truck right": "truck_right", "truck_right": "truck_right", "右移動": "truck_right",
    "上摇": "tilt_up", "向上摇": "tilt_up", "tilt up": "tilt_up", "tilt_up": "tilt_up", "チルトアップ": "tilt_up",
    "下摇": "tilt_down", "向下摇": "tilt_down", "tilt down": "tilt_down", "tilt_down": "tilt_down", "チルトダウン": "tilt_down",
    "环绕": "orbit", "绕拍": "orbit", "orbit": "orbit", "回り込み": "orbit",
}
_LIGHTING_ALIASES: Dict[str, str] = {
    "顺光": "front", "正面光": "front", "front": "front", "順光": "front",
    "左侧光": "side_left", "左光": "side_left", "side left": "side_left", "side_left": "side_left", "左サイド": "side_left",
    "右侧光": "side_right", "右光": "side_right", "side right": "side_right", "side_right": "side_right", "右サイド": "side_right",
    "逆光轮廓": "backlight", "逆光": "backlight", "轮廓光": "backlight", "backlight": "backlight", "逆光リム": "backlight",
    "顶光": "top", "top": "top", "トップ": "top",
    "柔光": "soft", "平光": "soft", "soft": "soft", "ソフト": "soft",
}


def _match_project_char_id(raw_name: Any, project: ScriptProject) -> Optional[str]:
    clean = str(raw_name or "").strip().lstrip("@＠").strip()
    if not clean or clean in ("通用人物", "通用人偶", "通用人物占位", "人物モデル", "generic", "character", "mannequin"):
        return None
    for ch in project.characters:
        if ch.id == clean or (ch.name and ch.name.strip() == clean):
            return ch.id
    for ch in project.characters:
        if ch.alias and ch.alias.strip() == clean:
            return ch.id
    low = clean.lower()
    for ch in project.characters:
        if ch.name and ch.name.strip().lower() == low:
            return ch.id
    return None


def _parse_v2_directive(data: Dict[str, Any], project: ScriptProject) -> Dict[str, Any]:
    tmpl = _resolve_enum_alias(data.get("template") or data.get("tmpl"), _TEMPLATE_ALIASES, ALL_COMPOSITION_TEMPLATES, "rule_of_thirds")
    spec = _build_preset_3d(tmpl)

    ar = str(data.get("aspect") or data.get("aspect_ratio") or "16:9").strip()
    if ar in VALID_ASPECT_RATIOS:
        spec["aspect_ratio"] = ar
    if "show_guides" in data:
        spec["show_guides"] = bool(data["show_guides"])
    if data.get("guide_mode") in GUIDE_MODE_KEYS:
        spec["guide_mode"] = str(data["guide_mode"])
    if "env" in data or "environment" in data:
        spec["environment"] = str(data.get("environment") if "environment" in data else (data.get("env") or "")).strip()
    if "motion" in data or "camera_motion" in data:
        m_raw = data.get("camera_motion") if "camera_motion" in data else data.get("motion")
        spec["camera_motion"] = _resolve_enum_alias(m_raw, _MOTION_ALIASES, CAMERA_MOTION_KEYS, "static")
    if "light" in data or "lighting" in data:
        l_raw = data.get("lighting") if "lighting" in data else data.get("light")
        spec["lighting"] = _resolve_enum_alias(l_raw, _LIGHTING_ALIASES, LIGHTING_KEY_KEYS, "front")

    if isinstance(data.get("camera"), dict):
        spec["camera"] = _normalize_camera(data["camera"], spec["camera"])

    if isinstance(data.get("actors"), list):
        parsed_actors: List[Dict[str, Any]] = []
        for idx, item in enumerate(data["actors"][:MAX_ACTORS]):
            if isinstance(item, str):
                item = {"character": item}
            if not isinstance(item, dict):
                continue
            preset_a = spec["actors"][idx] if idx < len(spec["actors"]) else make_actor(f"a{idx + 1}", color=ACTOR_DEFAULT_COLORS[idx % len(ACTOR_DEFAULT_COLORS)])
            raw_cid = item.get("character_id") if "character_id" in item else item.get("character")
            cid = _match_project_char_id(raw_cid, project) if raw_cid is not None else preset_a["character_id"]
            pose = _resolve_enum_alias(item.get("pose"), _POSE_ALIASES, ACTOR_POSE_KEYS, preset_a["pose"])
            sub_raw = item.get("sub_pose")
            if sub_raw:
                sub_pose = _resolve_enum_alias(sub_raw, _SUB_POSE_ALIASES, ALL_SUB_POSE_KEYS, DEFAULT_SUB_POSE_BY_POSE[pose])
                if sub_pose in SUB_POSE_TO_BASE:
                    pose = SUB_POSE_TO_BASE[sub_pose]
            else:
                sub_pose = DEFAULT_SUB_POSE_BY_POSE[pose]
            expr_raw = item.get("expr") if "expr" in item else item.get("expression")
            expr = _resolve_enum_alias(expr_raw, _EXPR_ALIASES, ACTOR_EXPRESSION_KEYS, "calm") if expr_raw else "calm"
            yaw = preset_a["yaw"]
            head_yaw = preset_a["head_yaw"]
            if "yaw" in item:
                yaw = _wrap_deg(_clamp_float(item.get("yaw"), -360.0, 360.0, yaw))
            elif "facing" in item:
                fk = _resolve_enum_alias(item.get("facing"), _FACING_ALIASES, FACING_KEYS, "front")
                yaw, head_yaw = _V1_FACING_TO_YAW.get(fk, (0.0, 0.0))
            if "head_yaw" in item:
                head_yaw = _clamp_float(item.get("head_yaw"), -60.0, 60.0, head_yaw)
            parsed_actors.append(
                make_actor(
                    str(item.get("id") or f"a{idx + 1}"),
                    character_id=cid,
                    x=_clamp_float(item.get("x"), -5.5, 5.5, preset_a["x"]),
                    y=_clamp_float(item.get("y"), -1.5, 4.5, 0.0),
                    z=_clamp_float(item.get("z"), -6.5, 5.5, preset_a["z"]),
                    yaw=yaw,
                    head_yaw=head_yaw,
                    pose=pose,
                    sub_pose=sub_pose,
                    expression=expr,
                    scale=_clamp_float(item.get("scale"), 0.50, 1.35, 1.0),
                    action=str(item.get("action") or "").strip(),
                    color=str(item.get("color") or preset_a["color"]),
                )
            )
        if parsed_actors:
            spec["actors"] = parsed_actors

    if "props" in data and isinstance(data["props"], list):
        parsed_props: List[Dict[str, Any]] = []
        for idx, item in enumerate(data["props"][:MAX_PROPS]):
            if not isinstance(item, dict):
                continue
            kind = _resolve_enum_alias(item.get("kind"), _PROP_ALIASES, PROP_KIND_KEYS, "block")
            dw, dh, dd, dc = PROP_DEFAULTS[kind]
            parsed_props.append(
                make_prop(
                    str(item.get("id") or f"p{idx + 1}"),
                    kind=kind,
                    label=str(item.get("label") or "").strip(),
                    x=_clamp_float(item.get("x"), -6.0, 6.0, 0.0),
                    y=_clamp_float(item.get("y"), -1.0, 4.5, PROP_DEFAULT_Y.get(kind, 0.0)),
                    z=_clamp_float(item.get("z"), -7.5, 6.5, 1.2),
                    yaw=_wrap_deg(_clamp_float(item.get("yaw"), -360.0, 360.0, 0.0)),
                    w=_clamp_float(item.get("w"), 0.2, 6.0, dw),
                    h=_clamp_float(item.get("h"), 0.2, 4.0, dh),
                    d=_clamp_float(item.get("d"), 0.1, 4.0, dd),
                    color=str(item.get("color") or dc),
                )
            )
        spec["props"] = parsed_props

    return normalize_spec(spec, fallback_template=tmpl)


def _parse_v1_directive_to_v2(data: Dict[str, Any], project: ScriptProject) -> Dict[str, Any]:
    """Parse legacy v1 `[构图台]` JSON (`A/B/C` / `slots`) and upgrade cleanly to v2."""
    tmpl = _resolve_enum_alias(data.get("template") or data.get("tmpl"), _TEMPLATE_ALIASES, ALL_COMPOSITION_TEMPLATES, "rule_of_thirds")
    ar = str(data.get("aspect") or data.get("aspect_ratio") or "16:9").strip()
    raw_params = data.get("params") if isinstance(data.get("params"), dict) else {}
    merged_params = dict(raw_params)
    for pk in ("anchor", "vertical", "horizon", "fg_ratio", "frame_shape", "fg_blur", "shoulder_side", "space_side", "space_ratio", "sym_mode", "vignette", "tilt", "pov_frame", "diag_dir"):
        if pk in data and pk not in merged_params:
            merged_params[pk] = data[pk]

    raw_slots = data.get("slots") if isinstance(data.get("slots"), dict) else {}
    slot_inputs = {
        "background": raw_slots.get("background") if "background" in raw_slots else data.get("A"),
        "subject": raw_slots.get("subject") if "subject" in raw_slots else data.get("B"),
        "foreground": raw_slots.get("foreground") if "foreground" in raw_slots else data.get("C"),
    }

    v1_slots: Dict[str, Dict[str, Any]] = {}
    for skey in ("background", "subject", "foreground"):
        item = slot_inputs[skey]
        slot: Dict[str, Any] = {"kind": "text", "text": "", "character_id": None, "facing": "front", "framing": "half_body", "pose": "", "color": "", "visual": "auto"}
        if isinstance(item, str):
            txt = item.strip()
            if skey == "subject":
                slot["kind"] = "character"
                slot["character_id"] = _match_project_char_id(txt, project)
            else:
                slot["text"] = txt
        elif isinstance(item, dict):
            if item.get("kind") == "character" or "character" in item or "character_id" in item:
                slot["kind"] = "character"
                raw_cid = item.get("character_id") if "character_id" in item else item.get("character")
                slot["character_id"] = _match_project_char_id(raw_cid, project)
            slot["text"] = str(item.get("text") or "").strip()
            slot["pose"] = str(item.get("pose") or "").strip()
            slot["visual"] = str(item.get("visual") or "auto").strip()
            if item.get("color"):
                slot["color"] = str(item["color"])
            if "framing" in item:
                slot["framing"] = _resolve_enum_alias(item.get("framing"), _FRAMING_ALIASES, FRAMING_KEYS, "half_body")
            if "facing" in item:
                slot["facing"] = _resolve_enum_alias(item.get("facing"), _FACING_ALIASES, FACING_KEYS, "front")
            if skey == "subject":
                raw_ex = item.get("extras") if "extras" in item else item.get("extra_characters")
                if isinstance(raw_ex, list):
                    ex_list: List[Dict[str, Any]] = []
                    for ex in raw_ex[:MAX_EXTRA_CHARACTERS]:
                        if isinstance(ex, str):
                            ex = {"character": ex}
                        if not isinstance(ex, dict):
                            continue
                        ex_raw_cid = ex.get("character_id") if "character_id" in ex else ex.get("character")
                        ex_list.append({
                            "character_id": _match_project_char_id(ex_raw_cid, project),
                            "position": _resolve_enum_alias(ex.get("position"), _POS_ALIASES, EXTRA_POS_KEYS, "right"),
                            "framing": _resolve_enum_alias(ex.get("framing"), _FRAMING_ALIASES, FRAMING_KEYS, slot["framing"]),
                            "facing": _resolve_enum_alias(ex.get("facing"), _FACING_ALIASES, FACING_KEYS, "three_quarter_left"),
                            "pose": str(ex.get("pose") or "").strip(),
                            "color": str(ex.get("color") or ""),
                        })
                    slot["extra_characters"] = ex_list
        v1_slots[skey] = slot

    raw_v1 = {
        "version": 1,
        "template": tmpl,
        "aspect_ratio": ar if ar in VALID_ASPECT_RATIOS else "16:9",
        "show_guides": bool(data.get("show_guides", True)),
        "params": merged_params,
        "slots": v1_slots,
    }
    return normalize_spec(_upgrade_v1_to_v2(raw_v1), fallback_template=tmpl)


def parse_ai_composition_directive(
    raw_json_or_dict: Any,
    project: ScriptProject,
) -> Optional[Dict[str, Any]]:
    """Forgivingly parse either v2 3D or legacy v1 `[构图台] {...}` directive into a v2 spec."""
    data: Any = raw_json_or_dict
    if isinstance(raw_json_or_dict, str):
        cleaned = raw_json_or_dict.strip().strip("`").strip()
        if not cleaned.startswith("{"):
            return None
        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError:
            return None
    if not isinstance(data, dict):
        return None

    is_v2 = (
        data.get("v") == 2
        or data.get("version") == 2
        or isinstance(data.get("camera"), dict)
        or isinstance(data.get("actors"), list)
    )
    if is_v2:
        return _parse_v2_directive(data, project)
    return _parse_v1_directive_to_v2(data, project)


def serialize_composition_directive(
    raw_spec: Optional[Dict[str, Any]],
    project: ScriptProject,
) -> str:
    """Serialize a v2 3D composition spec into compact single-line JSON for `[构图台]`."""
    spec = normalize_spec(raw_spec)
    name_counts: Dict[str, int] = {}
    for ch in project.characters:
        nm = (ch.name or "").strip()
        if nm:
            name_counts[nm] = name_counts.get(nm, 0) + 1

    def _char_token(cid: Optional[str]) -> str:
        if not cid:
            return ""
        ch = project.get_character(cid)
        if ch is None:
            return ""
        nm = (ch.name or "").strip()
        if nm and name_counts.get(nm, 0) == 1:
            return nm
        return ch.id

    cam = spec["camera"]
    payload: Dict[str, Any] = {
        "v": 2,
        "template": spec["template"],
        "aspect": spec["aspect_ratio"],
        "camera": {
            "x": _r2(cam["x"]),
            "y": _r2(cam["y"]),
            "z": _r2(cam["z"]),
            "target_x": _r2(cam["target_x"]),
            "target_y": _r2(cam["target_y"]),
            "target_z": _r2(cam["target_z"]),
            "focal_mm": int(cam["focal_mm"]),
            "roll_deg": _r2(cam["roll_deg"]),
        },
        "actors": [],
    }
    if not spec["show_guides"]:
        payload["show_guides"] = False
    if spec["guide_mode"] != _build_preset_3d(spec["template"])["guide_mode"]:
        payload["guide_mode"] = spec["guide_mode"]
    if spec["camera_motion"] != "static":
        payload["motion"] = spec["camera_motion"]
    if spec["lighting"] != "front":
        payload["light"] = spec["lighting"]

    for a in spec["actors"]:
        ao: Dict[str, Any] = {
            "character": _char_token(a.get("character_id")),
            "x": _r2(a["x"]),
            "z": _r2(a["z"]),
            "yaw": round(float(a["yaw"]), 1),
            "color": a["color"],
        }
        if abs(float(a.get("y", 0.0))) >= 0.005:
            ao["y"] = _r2(a["y"])
        if abs(float(a.get("head_yaw", 0.0))) >= 0.5:
            ao["head_yaw"] = round(float(a["head_yaw"]), 1)
        if a["pose"] != "standing":
            ao["pose"] = a["pose"]
        sub_p = a.get("sub_pose")
        if sub_p and sub_p != DEFAULT_SUB_POSE_BY_POSE.get(a["pose"]):
            ao["sub_pose"] = sub_p
        expr = a.get("expression")
        if expr and expr != "calm":
            ao["expr"] = expr
        if abs(float(a.get("scale", 1.0)) - 1.0) >= 0.01:
            ao["scale"] = _r2(a["scale"])
        if a.get("action"):
            ao["action"] = a["action"]
        payload["actors"].append(ao)

    if spec["props"]:
        props_out: List[Dict[str, Any]] = []
        for p in spec["props"]:
            po: Dict[str, Any] = {
                "kind": p["kind"],
                "x": _r2(p["x"]),
                "y": _r2(p["y"]),
                "z": _r2(p["z"]),
                "yaw": round(float(p["yaw"]), 1),
                "w": _r2(p["w"]),
                "h": _r2(p["h"]),
                "d": _r2(p["d"]),
                "color": p["color"],
            }
            if p.get("label"):
                po["label"] = p["label"]
            props_out.append(po)
        payload["props"] = props_out

    if spec["environment"]:
        payload["env"] = spec["environment"]

    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _unused_tr_check() -> str:
    return tr("block.composition")
