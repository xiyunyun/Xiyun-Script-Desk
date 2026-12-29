"""Pure-Python Soft-3D clay studio geometry, articulated 20-pose mannequin & projection engine."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Dict, List, Optional, Tuple

from core.composition import (
    DEFAULT_SUB_POSE_BY_POSE,
    compute_camera_basis,
    normalize_spec,
    project_camera_point,
    sensor_size_mm,
    world_to_camera,
)

Vec3 = Tuple[float, float, float]
Pt2 = Tuple[float, float]
RGB = Tuple[int, int, int]

_NEAR_Z = 0.15


def _norm3(v: Vec3) -> Vec3:
    ln = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if ln < 1e-8:
        return (0.0, 1.0, 0.0)
    inv = 1.0 / ln
    return (v[0] * inv, v[1] * inv, v[2] * inv)


# (key_dir, fill_dir, amb_light, amb_dark, key_gain, fill_gain, rim_gain)
_LIGHTING_PROFILES: Dict[str, Tuple[Vec3, Vec3, float, float, float, float, float]] = {
    "front": (_norm3((0.35, 0.72, 0.60)), _norm3((-0.55, 0.35, -0.45)), 0.52, 0.44, 0.48, 0.16, 0.0),
    "side_left": (_norm3((-0.88, 0.40, 0.25)), _norm3((0.60, 0.25, 0.30)), 0.40, 0.32, 0.62, 0.14, 0.0),
    "side_right": (_norm3((0.88, 0.40, 0.25)), _norm3((-0.60, 0.25, 0.30)), 0.40, 0.32, 0.62, 0.14, 0.0),
    "backlight": (_norm3((0.0, 0.48, -0.88)), _norm3((0.0, 0.25, 0.60)), 0.34, 0.26, 0.42, 0.12, 0.42),
    "top": (_norm3((0.04, 0.99, 0.12)), _norm3((0.0, -0.30, 0.40)), 0.42, 0.34, 0.58, 0.12, 0.0),
    "soft": (_norm3((0.25, 0.75, 0.60)), _norm3((-0.45, 0.55, 0.45)), 0.66, 0.58, 0.24, 0.18, 0.0),
}


def _hex_to_rgb(hex_str: str, fallback: RGB = (91, 127, 166)) -> RGB:
    s = str(hex_str or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        return fallback
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return fallback


def _mix_rgb(a: RGB, b: RGB, t: float) -> RGB:
    tt = max(0.0, min(1.0, t))
    return (
        int(round(a[0] * (1.0 - tt) + b[0] * tt)),
        int(round(a[1] * (1.0 - tt) + b[1] * tt)),
        int(round(a[2] * (1.0 - tt) + b[2] * tt)),
    )


def _scale_rgb(c: RGB, factor: float) -> RGB:
    return (
        max(0, min(255, int(round(c[0] * factor)))),
        max(0, min(255, int(round(c[1] * factor)))),
        max(0, min(255, int(round(c[2] * factor)))),
    )


def _rot_y(pt: Vec3, yaw_rad: float) -> Vec3:
    cy, sy = math.cos(yaw_rad), math.sin(yaw_rad)
    return (
        pt[0] * cy + pt[2] * sy,
        pt[1],
        -pt[0] * sy + pt[2] * cy,
    )


def _rot_x(pt: Vec3, pitch_rad: float) -> Vec3:
    cp, sp = math.cos(pitch_rad), math.sin(pitch_rad)
    return (
        pt[0],
        pt[1] * cp - pt[2] * sp,
        pt[1] * sp + pt[2] * cp,
    )


def _rot_z(pt: Vec3, roll_rad: float) -> Vec3:
    cr, sr = math.cos(roll_rad), math.sin(roll_rad)
    return (
        pt[0] * cr - pt[1] * sr,
        pt[0] * sr + pt[1] * cr,
        pt[2],
    )


def _add3(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub3(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross3(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _dot3(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


@dataclass
class Face3D:
    verts: List[Vec3]
    color: RGB
    depth_bias: float = 0.0
    is_accent: bool = False
    alpha: int = 255


@dataclass
class ProjectedFace:
    points: List[Pt2]
    fill: RGB
    stroke: RGB
    depth: float
    alpha: int = 255
    entity_key: Optional[Tuple[str, str]] = None


@dataclass
class ProjectedLine:
    p0: Pt2
    p1: Pt2
    width: float
    alpha: float
    accent: bool = False
    axis_kind: Optional[str] = None


@dataclass
class ProjectedActorInfo:
    actor_id: str
    character_id: Optional[str]
    color_hex: str
    head_anchor: Optional[Pt2]
    gaze_seg: Optional[Tuple[Pt2, Pt2]]
    bbox: Optional[Tuple[float, float, float, float]]
    cam_z: float
    floor_ring: List[Pt2] = field(default_factory=list)
    plumb_seg: Optional[Tuple[Pt2, Pt2]] = None


@dataclass
class ProjectedPropInfo:
    prop_id: str
    kind: str
    label: str
    color_hex: str
    label_anchor: Optional[Pt2]
    bbox: Optional[Tuple[float, float, float, float]]
    cam_z: float
    floor_ring: List[Pt2] = field(default_factory=list)


@dataclass
class ProjectedScene:
    horizon_seg: Optional[Tuple[Pt2, Pt2]]
    grid_lines: List[ProjectedLine]
    shadows: List[List[Pt2]]
    faces: List[ProjectedFace]
    actors: List[ProjectedActorInfo]
    props: List[ProjectedPropInfo]


# ---------------------------------------------------------------------------
# Box / Oriented Limb Primitive Builders
# ---------------------------------------------------------------------------

_BOX_QUADS = (
    (0, 1, 2, 3),  # front (+Z / +fwd)
    (5, 4, 7, 6),  # back (-Z / -fwd)
    (1, 5, 6, 2),  # right (+X / +right)
    (4, 0, 3, 7),  # left (-X / -right)
    (3, 2, 6, 7),  # top (+Y / +up)
    (4, 5, 1, 0),  # bottom (-Y / -up)
)


def _make_tapered_box(
    cx: float,
    cy: float,
    cz: float,
    w_bot: float,
    d_bot: float,
    w_top: float,
    d_top: float,
    h: float,
    base_rgb: RGB,
    pitch_x: float = 0.0,
    roll_z: float = 0.0,
    local_yaw: float = 0.0,
    pivot: Optional[Vec3] = None,
    depth_bias: float = 0.0,
    alpha: int = 255,
) -> List[Face3D]:
    wb, db = w_bot * 0.5, d_bot * 0.5
    wt, dt = w_top * 0.5, d_top * 0.5
    piv = pivot if pivot is not None else (cx, cy, cz)
    local_pts: List[Vec3] = [
        (-wb, 0.0, db), (wb, 0.0, db), (wt, h, dt), (-wt, h, dt),
        (-wb, 0.0, -db), (wb, 0.0, -db), (wt, h, -dt), (-wt, h, -dt),
    ]
    world_pts: List[Vec3] = []
    for lp in local_pts:
        p = (lp[0] + cx - piv[0], lp[1] + cy - piv[1], lp[2] + cz - piv[2])
        if abs(pitch_x) > 1e-5:
            p = _rot_x(p, pitch_x)
        if abs(roll_z) > 1e-5:
            p = _rot_z(p, roll_z)
        if abs(local_yaw) > 1e-5:
            p = _rot_y(p, local_yaw)
        world_pts.append(_add3(p, piv))
    return [Face3D([world_pts[i] for i in q], base_rgb, depth_bias=depth_bias, alpha=alpha) for q in _BOX_QUADS]


def _make_limb_box(
    p0: Vec3,
    p1: Vec3,
    w0: float,
    d0: float,
    w1: float,
    d1: float,
    base_rgb: RGB,
    depth_bias: float = 0.0,
) -> List[Face3D]:
    """Create a guaranteed outward-CCW tapered box directly between 3D joints p0 -> p1."""
    axis = _sub3(p1, p0)
    ln = math.sqrt(_dot3(axis, axis))
    if ln < 1e-4:
        return []
    up = (axis[0] / ln, axis[1] / ln, axis[2] / ln)
    ref: Vec3 = (0.0, 0.0, 1.0) if abs(_dot3(up, (0.0, 0.0, 1.0))) < 0.90 else (1.0, 0.0, 0.0)
    right = _norm3(_cross3(up, ref))
    fwd = _norm3(_cross3(right, up))

    hw0, hd0 = w0 * 0.5, d0 * 0.5
    hw1, hd1 = w1 * 0.5, d1 * 0.5

    def _v(base: Vec3, sx: float, sz: float) -> Vec3:
        return (
            base[0] + right[0] * sx + fwd[0] * sz,
            base[1] + right[1] * sx + fwd[1] * sz,
            base[2] + right[2] * sx + fwd[2] * sz,
        )

    pts = [
        _v(p0, -hw0, hd0), _v(p0, hw0, hd0), _v(p1, hw1, hd1), _v(p1, -hw1, hd1),
        _v(p0, -hw0, -hd0), _v(p0, hw0, -hd0), _v(p1, hw1, -hd1), _v(p1, -hw1, -hd1),
    ]
    return [Face3D([pts[i] for i in q], base_rgb, depth_bias=depth_bias) for q in _BOX_QUADS]


def _xform_faces(
    faces: List[Face3D],
    origin: Vec3,
    yaw_rad: float,
    scale: float = 1.0,
) -> List[Face3D]:
    out: List[Face3D] = []
    for f in faces:
        verts = [
            _add3(_rot_y((v[0] * scale, v[1] * scale, v[2] * scale), yaw_rad), origin)
            for v in f.verts
        ]
        out.append(Face3D(verts, f.color, depth_bias=f.depth_bias, is_accent=f.is_accent, alpha=f.alpha))
    return out


def _transform_faces_local(
    faces: List[Face3D],
    pivot: Vec3,
    pitch_x: float = 0.0,
    yaw_y: float = 0.0,
    roll_z: float = 0.0,
    offset: Vec3 = (0.0, 0.0, 0.0),
) -> List[Face3D]:
    out: List[Face3D] = []
    for f in faces:
        verts: List[Vec3] = []
        for v in f.verts:
            p = _sub3(v, pivot)
            if abs(pitch_x) > 1e-5:
                p = _rot_x(p, pitch_x)
            if abs(roll_z) > 1e-5:
                p = _rot_z(p, roll_z)
            if abs(yaw_y) > 1e-5:
                p = _rot_y(p, yaw_y)
            verts.append(_add3(_add3(p, pivot), offset))
        out.append(Face3D(verts, f.color, depth_bias=f.depth_bias, is_accent=f.is_accent, alpha=f.alpha))
    return out


def _make_floor_disc(cx: float, cz: float, rx: float, rz: float, y: float = 0.004, segs: int = 12) -> List[Vec3]:
    pts: List[Vec3] = []
    for i in range(segs):
        ang = (2.0 * math.pi * i) / segs
        pts.append((cx + math.cos(ang) * rx, y, cz + math.sin(ang) * rz))
    return pts


def _make_prop_floor_ring(x: float, z: float, w: float, d: float, yaw_rad: float, pad: float = 0.10) -> List[Vec3]:
    hw, hd = w * 0.5 + pad, d * 0.5 + pad
    corners = [(-hw, 0.008, -hd), (hw, 0.008, -hd), (hw, 0.008, hd), (-hw, 0.008, hd)]
    return [_add3(_rot_y(c, yaw_rad), (x, 0.0, z)) for c in corners]


# ---------------------------------------------------------------------------
# Sculpted 8-Sided Clay Head (with pitch/roll/yaw + subtle closed-eye cue)
# ---------------------------------------------------------------------------

def _make_lathe_head(
    nx: float,
    ny: float,
    nz: float,
    head_yaw_rad: float,
    head_pitch_rad: float,
    head_roll_rad: float,
    pivot: Vec3,
    head_rgb: RGB,
    visor_rgb: RGB,
    eye_rgb: RGB,
    eyes_closed: bool = False,
    segs: int = 8,
) -> List[Face3D]:
    rings_def = (
        (0.055, 0.048, 0.054, 0.014),
        (0.095, 0.072, 0.088, 0.016),
        (0.165, 0.084, 0.100, 0.008),
        (0.228, 0.080, 0.095, -0.004),
        (0.268, 0.046, 0.054, -0.008),
    )

    def _xform(pt: Vec3) -> Vec3:
        rel = (pt[0] + nx - pivot[0], pt[1] + ny - pivot[1], pt[2] + nz - pivot[2])
        if abs(head_pitch_rad) > 1e-5:
            rel = _rot_x(rel, head_pitch_rad)
        if abs(head_roll_rad) > 1e-5:
            rel = _rot_z(rel, head_roll_rad)
        if abs(head_yaw_rad) > 1e-5:
            rel = _rot_y(rel, head_yaw_rad)
        return _add3(rel, pivot)

    rings: List[List[Vec3]] = []
    for y_off, rx, rz, z_sh in rings_def:
        ring: List[Vec3] = []
        for i in range(segs):
            ang = (2.0 * math.pi * (i + 0.5)) / segs
            ring.append(_xform((math.sin(ang) * rx, y_off, math.cos(ang) * rz + z_sh)))
        rings.append(ring)

    out: List[Face3D] = []
    for r_i in range(len(rings) - 1):
        r0, r1 = rings[r_i], rings[r_i + 1]
        for i in range(segs):
            j = (i + 1) % segs
            is_front = (i == segs - 1) and (r_i in (1, 2))
            out.append(Face3D([r0[i], r0[j], r1[j], r1[i]], visor_rgb if is_front else head_rgb))

    top_c = _xform((0.0, 0.278, -0.008))
    bot_c = _xform((0.0, 0.048, 0.010))
    last, first = rings[-1], rings[0]
    for i in range(segs):
        j = (i + 1) % segs
        out.append(Face3D([last[i], last[j], top_c], head_rgb))
        out.append(Face3D([first[j], first[i], bot_c], _scale_rgb(head_rgb, 0.88)))

    eye_h = 0.007 if eyes_closed else 0.015
    eye_col = _mix_rgb(eye_rgb, head_rgb, 0.35) if eyes_closed else eye_rgb
    eye_faces = _make_tapered_box(nx, ny + 0.160, nz + 0.099, 0.060, 0.008, 0.060, 0.008, eye_h, eye_col, depth_bias=-0.025)
    nose_faces = _make_tapered_box(nx, ny + 0.118, nz + 0.104, 0.016, 0.014, 0.011, 0.010, 0.044, visor_rgb, depth_bias=-0.032)
    out.extend(_transform_faces_local(eye_faces + nose_faces, pivot, pitch_x=head_pitch_rad, yaw_y=head_yaw_rad, roll_z=head_roll_rad))
    return out


def _append_head(
    faces: List[Face3D],
    neck_pos: Vec3,
    head_yaw_rad: float,
    head_rgb: RGB,
    visor_rgb: RGB,
    eye_rgb: RGB,
    head_pitch_rad: float = 0.0,
    head_roll_rad: float = 0.0,
    eyes_closed: bool = False,
) -> Tuple[Vec3, Vec3, Vec3]:
    """Append neck + sculpted head and return (head_top_local, eye_local, gaze_end_local)."""
    nx, ny, nz = neck_pos
    neck = _make_tapered_box(nx, ny, nz, 0.092, 0.092, 0.082, 0.082, 0.085, head_rgb)
    faces.extend(_transform_faces_local(neck, neck_pos, pitch_x=head_pitch_rad, yaw_y=head_yaw_rad, roll_z=head_roll_rad))
    faces.extend(
        _make_lathe_head(
            nx, ny, nz, head_yaw_rad, head_pitch_rad, head_roll_rad, neck_pos,
            head_rgb, visor_rgb, eye_rgb, eyes_closed=eyes_closed,
        )
    )

    def _xpt(rel: Vec3) -> Vec3:
        p = rel
        if abs(head_pitch_rad) > 1e-5:
            p = _rot_x(p, head_pitch_rad)
        if abs(head_roll_rad) > 1e-5:
            p = _rot_z(p, head_roll_rad)
        if abs(head_yaw_rad) > 1e-5:
            p = _rot_y(p, head_yaw_rad)
        return _add3(p, neck_pos)

    return (_xpt((0.0, 0.28, 0.0)), _xpt((0.0, 0.165, 0.10)), _xpt((0.0, 0.165, 0.86)))


# ---------------------------------------------------------------------------
# Articulated Clay Mannequin Builder (6 Base Postures × 20 Sub-Poses)
# ---------------------------------------------------------------------------

def _add_arm(faces: List[Face3D], shoulder: Vec3, elbow: Vec3, hand: Vec3, rgb: RGB) -> None:
    faces.extend(_make_limb_box(shoulder, elbow, 0.096, 0.096, 0.082, 0.082, rgb))
    faces.extend(_make_limb_box(elbow, hand, 0.080, 0.080, 0.068, 0.068, rgb))


def _add_leg(faces: List[Face3D], hip: Vec3, knee: Vec3, foot: Vec3, upper_rgb: RGB, lower_rgb: RGB) -> None:
    faces.extend(_make_limb_box(hip, knee, 0.132, 0.140, 0.114, 0.120, upper_rgb))
    faces.extend(_make_limb_box(knee, foot, 0.110, 0.114, 0.092, 0.106, lower_rgb))


def build_actor_geometry(
    actor: Dict[str, Any],
    is_dark: bool,
) -> Tuple[List[Face3D], List[Vec3], Tuple[Vec3, Vec3], Vec3, float]:
    """Return (world_faces, shadow_poly, gaze_world_seg, head_anchor_world, approx_height)."""
    pose = str(actor.get("pose") or "standing")
    sub_pose = str(actor.get("sub_pose") or DEFAULT_SUB_POSE_BY_POSE.get(pose, "neutral"))
    expr = str(actor.get("expression") or "calm")
    eyes_closed = (expr == "eyes_closed")
    sc = float(actor.get("scale", 1.0))
    ax = float(actor.get("x", 0.0))
    ay = float(actor.get("y", 0.0))
    az = float(actor.get("z", 0.0))
    yaw_rad = math.radians(float(actor.get("yaw", 0.0)))
    head_yaw_rad = math.radians(float(actor.get("head_yaw", 0.0)))

    accent = _hex_to_rgb(actor.get("color", "#2E8B7A"), (46, 139, 122))
    clay_base = (190, 198, 210) if is_dark else (218, 222, 229)
    torso_rgb = _mix_rgb(clay_base, accent, 0.46)
    pelvis_rgb = _mix_rgb(clay_base, accent, 0.30)
    limb_rgb = _mix_rgb(clay_base, accent, 0.20)
    head_rgb = _mix_rgb(clay_base, accent, 0.14)
    visor_rgb = _mix_rgb(head_rgb, (250, 252, 255), 0.56)
    lapel_rgb = _mix_rgb(accent, (255, 255, 255), 0.26)
    eye_rgb = (52, 60, 74) if not is_dark else (38, 44, 56)

    faces: List[Face3D] = []
    shadow_rx, shadow_rz = 0.28, 0.22
    h_pitch = 0.14 if expr == "melancholy" else (-0.06 if expr == "alert" else 0.0)
    h_roll = 0.0

    def _add_torso_std(cx: float = 0.0, cy: float = 0.99, cz: float = 0.0, pitch_x: float = 0.0, roll_z: float = 0.0, yaw_y: float = 0.0) -> Tuple[Vec3, Vec3, Vec3]:
        piv = (cx, cy, cz)
        torso = _make_tapered_box(cx, cy, cz, 0.285, 0.20, 0.43, 0.235, 0.43, torso_rgb)
        lapel = _make_tapered_box(cx, cy + 0.25, cz + 0.115, 0.24, 0.024, 0.31, 0.024, 0.14, lapel_rgb, depth_bias=-0.01)
        faces.extend(_transform_faces_local(torso + lapel, piv, pitch_x=pitch_x, yaw_y=yaw_y, roll_z=roll_z))

        def _xp(rel: Vec3) -> Vec3:
            p = rel
            if abs(pitch_x) > 1e-5:
                p = _rot_x(p, pitch_x)
            if abs(roll_z) > 1e-5:
                p = _rot_z(p, roll_z)
            if abs(yaw_y) > 1e-5:
                p = _rot_y(p, yaw_y)
            return _add3(p, piv)

        return (_xp((-0.245, 0.38, 0.0)), _xp((0.245, 0.38, 0.0)), _xp((0.0, 0.43, 0.0)))

    # =========================================================================
    # 1. STANDING (5 sub-poses)
    # =========================================================================
    if pose == "standing":
        _add_leg(faces, (-0.105, 0.84, 0.0), (-0.105, 0.42, 0.0), (-0.105, 0.0, 0.02), pelvis_rgb, limb_rgb)
        _add_leg(faces, (0.105, 0.84, 0.0), (0.105, 0.42, 0.0), (0.105, 0.0, 0.02), pelvis_rgb, limb_rgb)
        faces.extend(_make_tapered_box(0.0, 0.82, 0.0, 0.30, 0.215, 0.285, 0.20, 0.17, pelvis_rgb))
        sl, sr, neck = _add_torso_std(0.0, 0.99, 0.0, pitch_x=0.05 if sub_pose == "reaching_out" else 0.0)

        if sub_pose == "arms_crossed":
            _add_arm(faces, sl, (-0.25, 1.12, 0.12), (0.16, 1.14, 0.18), limb_rgb)
            _add_arm(faces, sr, (0.25, 1.10, 0.16), (-0.16, 1.12, 0.21), limb_rgb)
        elif sub_pose == "hands_hips":
            _add_arm(faces, sl, (-0.37, 1.13, 0.04), (-0.16, 0.96, 0.06), limb_rgb)
            _add_arm(faces, sr, (0.37, 1.13, 0.04), (0.16, 0.96, 0.06), limb_rgb)
        elif sub_pose == "reaching_out":
            _add_arm(faces, sl, (-0.27, 1.11, -0.04), (-0.29, 0.84, -0.06), limb_rgb)
            _add_arm(faces, sr, (0.28, 1.33, 0.28), (0.34, 1.47, 0.58), limb_rgb)
        elif sub_pose == "hand_to_hair":
            _add_arm(faces, sl, (-0.27, 1.11, -0.02), (-0.28, 0.84, 0.02), limb_rgb)
            _add_arm(faces, sr, (0.32, 1.36, 0.14), (0.15, 1.56, 0.13), limb_rgb)
            h_roll = 0.10
        else:  # neutral
            _add_arm(faces, sl, (-0.26, 1.10, 0.0), (-0.29, 0.83, 0.02), limb_rgb)
            _add_arm(faces, sr, (0.26, 1.10, 0.0), (0.29, 0.83, 0.02), limb_rgb)
        head_top, eye_local, gaze_end = _append_head(faces, neck, head_yaw_rad, head_rgb, visor_rgb, eye_rgb, head_pitch_rad=h_pitch, head_roll_rad=h_roll, eyes_closed=eyes_closed)

    # =========================================================================
    # 2. WALKING (3 sub-poses)
    # =========================================================================
    elif pose == "walking":
        if sub_pose == "running":
            shadow_rx, shadow_rz = 0.32, 0.48
            faces.extend(_make_tapered_box(0.0, 0.80, 0.0, 0.30, 0.215, 0.285, 0.20, 0.17, pelvis_rgb, pitch_x=0.20))
            _add_leg(faces, (0.105, 0.82, 0.04), (0.11, 0.56, 0.36), (0.11, 0.18, 0.26), pelvis_rgb, limb_rgb)
            _add_leg(faces, (-0.105, 0.82, -0.04), (-0.11, 0.46, -0.26), (-0.11, 0.24, -0.58), pelvis_rgb, limb_rgb)
            sl, sr, neck = _add_torso_std(0.0, 0.96, 0.04, pitch_x=0.28)
            _add_arm(faces, sl, (-0.25, 1.24, 0.26), (-0.20, 1.38, 0.44), limb_rgb)
            _add_arm(faces, sr, (0.25, 1.12, -0.18), (0.24, 1.06, 0.08), limb_rgb)
            head_top, eye_local, gaze_end = _append_head(faces, neck, head_yaw_rad, head_rgb, visor_rgb, eye_rgb, head_pitch_rad=0.06 + h_pitch, eyes_closed=eyes_closed)
        elif sub_pose == "turn_back":
            shadow_rx, shadow_rz = 0.30, 0.38
            faces.extend(_make_tapered_box(0.0, 0.82, 0.0, 0.30, 0.215, 0.285, 0.20, 0.17, pelvis_rgb))
            _add_leg(faces, (0.105, 0.83, 0.0), (0.105, 0.43, 0.18), (0.105, 0.0, 0.26), pelvis_rgb, limb_rgb)
            _add_leg(faces, (-0.105, 0.83, 0.0), (-0.105, 0.43, -0.16), (-0.105, 0.0, -0.24), pelvis_rgb, limb_rgb)
            sl, sr, neck = _add_torso_std(0.0, 0.99, 0.0, pitch_x=0.04, yaw_y=0.38)
            _add_arm(faces, sl, (-0.22, 1.12, 0.16), (-0.18, 0.88, 0.24), limb_rgb)
            _add_arm(faces, sr, (0.26, 1.10, -0.14), (0.28, 0.86, -0.18), limb_rgb)
            head_top, eye_local, gaze_end = _append_head(faces, neck, head_yaw_rad + 0.95, head_rgb, visor_rgb, eye_rgb, head_pitch_rad=h_pitch, eyes_closed=eyes_closed)
        else:  # stroll
            shadow_rx, shadow_rz = 0.30, 0.40
            faces.extend(_make_tapered_box(0.0, 0.82, 0.0, 0.30, 0.215, 0.285, 0.20, 0.17, pelvis_rgb))
            _add_leg(faces, (0.105, 0.83, 0.0), (0.105, 0.43, 0.18), (0.105, 0.0, 0.28), pelvis_rgb, limb_rgb)
            _add_leg(faces, (-0.105, 0.83, 0.0), (-0.105, 0.43, -0.18), (-0.105, 0.0, -0.26), pelvis_rgb, limb_rgb)
            sl, sr, neck = _add_torso_std(0.0, 0.99, 0.0, pitch_x=0.06)
            _add_arm(faces, sl, (-0.26, 1.12, 0.16), (-0.26, 0.88, 0.26), limb_rgb)
            _add_arm(faces, sr, (0.26, 1.10, -0.14), (0.27, 0.86, -0.22), limb_rgb)
            head_top, eye_local, gaze_end = _append_head(faces, neck, head_yaw_rad, head_rgb, visor_rgb, eye_rgb, head_pitch_rad=h_pitch, eyes_closed=eyes_closed)

    # =========================================================================
    # 3. SITTING (4 sub-poses)
    # =========================================================================
    elif pose == "sitting":
        shadow_rx, shadow_rz = 0.30, 0.34
        if sub_pose == "sit_hug_knees":
            faces.extend(_make_tapered_box(0.0, 0.06, -0.06, 0.30, 0.24, 0.28, 0.22, 0.16, pelvis_rgb))
            _add_leg(faces, (-0.105, 0.16, -0.02), (-0.105, 0.56, 0.20), (-0.105, 0.04, 0.30), pelvis_rgb, limb_rgb)
            _add_leg(faces, (0.105, 0.16, -0.02), (0.105, 0.56, 0.20), (0.105, 0.04, 0.30), pelvis_rgb, limb_rgb)
            sl, sr, neck = _add_torso_std(0.0, 0.20, -0.07, pitch_x=0.22)
            _add_arm(faces, sl, (-0.22, 0.44, 0.18), (0.09, 0.47, 0.26), limb_rgb)
            _add_arm(faces, sr, (0.22, 0.44, 0.18), (-0.09, 0.45, 0.28), limb_rgb)
            head_top, eye_local, gaze_end = _append_head(faces, neck, head_yaw_rad, head_rgb, visor_rgb, eye_rgb, head_pitch_rad=0.14 + h_pitch, eyes_closed=eyes_closed)
        elif sub_pose == "sit_desk":
            faces.extend(_make_tapered_box(0.0, 0.39, -0.02, 0.30, 0.24, 0.28, 0.22, 0.15, pelvis_rgb))
            _add_leg(faces, (-0.105, 0.45, 0.0), (-0.105, 0.44, 0.36), (-0.105, 0.0, 0.36), pelvis_rgb, limb_rgb)
            _add_leg(faces, (0.105, 0.45, 0.0), (0.105, 0.44, 0.36), (0.105, 0.0, 0.36), pelvis_rgb, limb_rgb)
            sl, sr, neck = _add_torso_std(0.0, 0.54, -0.01, pitch_x=0.24)
            _add_arm(faces, sl, (-0.23, 0.78, 0.24), (-0.12, 0.79, 0.48), limb_rgb)
            _add_arm(faces, sr, (0.23, 0.78, 0.24), (0.12, 0.79, 0.48), limb_rgb)
            head_top, eye_local, gaze_end = _append_head(faces, neck, head_yaw_rad, head_rgb, visor_rgb, eye_rgb, head_pitch_rad=0.10 + h_pitch, eyes_closed=eyes_closed)
        elif sub_pose == "sit_crossed":
            faces.extend(_make_tapered_box(0.0, 0.39, -0.02, 0.30, 0.24, 0.28, 0.22, 0.15, pelvis_rgb))
            _add_leg(faces, (-0.10, 0.45, 0.0), (-0.09, 0.44, 0.36), (-0.09, 0.0, 0.36), pelvis_rgb, limb_rgb)
            _add_leg(faces, (0.10, 0.47, 0.02), (-0.04, 0.55, 0.34), (-0.24, 0.22, 0.46), pelvis_rgb, limb_rgb)
            sl, sr, neck = _add_torso_std(0.0, 0.54, -0.02, pitch_x=-0.06, roll_z=-0.05)
            _add_arm(faces, sl, (-0.24, 0.68, 0.08), (-0.14, 0.56, 0.28), limb_rgb)
            _add_arm(faces, sr, (0.24, 0.68, 0.08), (0.12, 0.56, 0.28), limb_rgb)
            head_top, eye_local, gaze_end = _append_head(faces, neck, head_yaw_rad, head_rgb, visor_rgb, eye_rgb, head_pitch_rad=h_pitch, head_roll_rad=0.06, eyes_closed=eyes_closed)
        else:  # sit_relaxed
            faces.extend(_make_tapered_box(0.0, 0.39, -0.02, 0.30, 0.24, 0.28, 0.22, 0.15, pelvis_rgb))
            _add_leg(faces, (-0.105, 0.45, 0.0), (-0.105, 0.44, 0.36), (-0.105, 0.0, 0.36), pelvis_rgb, limb_rgb)
            _add_leg(faces, (0.105, 0.45, 0.0), (0.105, 0.44, 0.36), (0.105, 0.0, 0.36), pelvis_rgb, limb_rgb)
            sl, sr, neck = _add_torso_std(0.0, 0.54, -0.02, pitch_x=0.05)
            _add_arm(faces, sl, (-0.24, 0.68, 0.06), (-0.16, 0.54, 0.28), limb_rgb)
            _add_arm(faces, sr, (0.24, 0.68, 0.06), (0.16, 0.54, 0.28), limb_rgb)
            head_top, eye_local, gaze_end = _append_head(faces, neck, head_yaw_rad, head_rgb, visor_rgb, eye_rgb, head_pitch_rad=h_pitch, eyes_closed=eyes_closed)

    # =========================================================================
    # 4. CROUCHING (3 sub-poses)
    # =========================================================================
    elif pose == "crouching":
        shadow_rx, shadow_rz = 0.31, 0.32
        if sub_pose == "kneel_one":
            faces.extend(_make_tapered_box(0.0, 0.41, -0.04, 0.30, 0.22, 0.28, 0.20, 0.15, pelvis_rgb))
            _add_leg(faces, (-0.105, 0.44, -0.04), (-0.105, 0.055, -0.10), (-0.105, 0.055, -0.52), pelvis_rgb, limb_rgb)
            _add_leg(faces, (0.105, 0.44, 0.02), (0.105, 0.46, 0.34), (0.105, 0.0, 0.36), pelvis_rgb, limb_rgb)
            sl, sr, neck = _add_torso_std(0.0, 0.56, -0.02, pitch_x=0.08)
            _add_arm(faces, sl, (-0.25, 0.68, 0.02), (-0.24, 0.42, 0.04), limb_rgb)
            _add_arm(faces, sr, (0.23, 0.68, 0.16), (0.12, 0.52, 0.34), limb_rgb)
            head_top, eye_local, gaze_end = _append_head(faces, neck, head_yaw_rad, head_rgb, visor_rgb, eye_rgb, head_pitch_rad=h_pitch, eyes_closed=eyes_closed)
        elif sub_pose == "crouch_hide":
            faces.extend(_make_tapered_box(0.0, 0.30, -0.10, 0.30, 0.22, 0.28, 0.20, 0.14, pelvis_rgb))
            _add_leg(faces, (-0.11, 0.36, -0.08), (-0.12, 0.40, 0.22), (-0.11, 0.0, 0.14), pelvis_rgb, limb_rgb)
            _add_leg(faces, (0.11, 0.36, -0.08), (0.12, 0.40, 0.22), (0.11, 0.0, 0.14), pelvis_rgb, limb_rgb)
            sl, sr, neck = _add_torso_std(0.0, 0.42, -0.08, pitch_x=0.56)
            _add_arm(faces, sl, (-0.20, 0.62, 0.20), (0.04, 0.76, 0.22), limb_rgb)
            _add_arm(faces, sr, (0.20, 0.62, 0.20), (-0.04, 0.76, 0.24), limb_rgb)
            head_top, eye_local, gaze_end = _append_head(faces, neck, head_yaw_rad, head_rgb, visor_rgb, eye_rgb, head_pitch_rad=0.22 + h_pitch, eyes_closed=eyes_closed)
        else:  # crouch_inspect
            faces.extend(_make_tapered_box(0.0, 0.36, -0.09, 0.30, 0.22, 0.28, 0.20, 0.14, pelvis_rgb))
            _add_leg(faces, (-0.115, 0.42, -0.07), (-0.125, 0.38, 0.22), (-0.115, 0.0, 0.14), pelvis_rgb, limb_rgb)
            _add_leg(faces, (0.115, 0.42, -0.07), (0.125, 0.38, 0.22), (0.115, 0.0, 0.14), pelvis_rgb, limb_rgb)
            sl, sr, neck = _add_torso_std(0.0, 0.48, -0.05, pitch_x=0.38)
            _add_arm(faces, sl, (-0.22, 0.56, 0.12), (-0.16, 0.40, 0.24), limb_rgb)
            _add_arm(faces, sr, (0.22, 0.52, 0.18), (0.10, 0.18, 0.36), limb_rgb)
            head_top, eye_local, gaze_end = _append_head(faces, neck, head_yaw_rad, head_rgb, visor_rgb, eye_rgb, head_pitch_rad=0.24 + h_pitch, eyes_closed=eyes_closed)

    # =========================================================================
    # 5. LEANING (2 sub-poses)
    # =========================================================================
    elif pose == "leaning":
        if sub_pose == "lean_railing":
            shadow_rx, shadow_rz = 0.29, 0.30
            _add_leg(faces, (-0.105, 0.82, -0.04), (-0.105, 0.42, -0.02), (-0.105, 0.0, -0.02), pelvis_rgb, limb_rgb)
            _add_leg(faces, (0.105, 0.82, -0.04), (0.105, 0.42, -0.02), (0.105, 0.0, -0.02), pelvis_rgb, limb_rgb)
            faces.extend(_make_tapered_box(0.0, 0.80, -0.04, 0.30, 0.21, 0.28, 0.20, 0.16, pelvis_rgb))
            sl, sr, neck = _add_torso_std(0.0, 0.96, -0.03, pitch_x=0.26)
            _add_arm(faces, sl, (-0.24, 1.08, 0.22), (-0.12, 1.07, 0.46), limb_rgb)
            _add_arm(faces, sr, (0.24, 1.08, 0.22), (0.12, 1.07, 0.46), limb_rgb)
            head_top, eye_local, gaze_end = _append_head(faces, neck, head_yaw_rad, head_rgb, visor_rgb, eye_rgb, head_pitch_rad=h_pitch, eyes_closed=eyes_closed)
        else:  # lean_wall
            _add_leg(faces, (-0.10, 0.82, 0.0), (-0.12, 0.42, 0.02), (-0.14, 0.0, 0.02), pelvis_rgb, limb_rgb)
            _add_leg(faces, (0.11, 0.82, 0.0), (0.04, 0.42, 0.12), (-0.06, 0.0, 0.16), pelvis_rgb, limb_rgb)
            faces.extend(_make_tapered_box(0.01, 0.80, 0.0, 0.30, 0.21, 0.28, 0.20, 0.16, pelvis_rgb))
            sl, sr, neck = _add_torso_std(0.04, 0.96, 0.0, roll_z=-0.11)
            _add_arm(faces, sl, (-0.18, 1.12, 0.12), (0.10, 1.08, 0.16), limb_rgb)
            _add_arm(faces, sr, (0.30, 1.12, 0.02), (0.28, 0.84, 0.04), limb_rgb)
            head_top, eye_local, gaze_end = _append_head(faces, neck, head_yaw_rad, head_rgb, visor_rgb, eye_rgb, head_pitch_rad=h_pitch, head_roll_rad=-0.06, eyes_closed=eyes_closed)

    # =========================================================================
    # 6. LYING (3 sub-poses)
    # =========================================================================
    else:
        shadow_rx, shadow_rz = 0.38, 0.90
        if sub_pose == "lie_prop":
            # Legs flat along +Z, torso propped ~40° upright on elbows, facing +Z
            faces.extend(_make_tapered_box(0.0, 0.04, -0.02, 0.30, 0.20, 0.28, 0.20, 0.16, pelvis_rgb, pitch_x=-1.15))
            _add_leg(faces, (-0.105, 0.10, 0.06), (-0.105, 0.08, 0.46), (-0.105, 0.06, 0.86), pelvis_rgb, limb_rgb)
            _add_leg(faces, (0.105, 0.10, 0.06), (0.105, 0.08, 0.46), (0.105, 0.06, 0.86), pelvis_rgb, limb_rgb)
            sl, sr, neck = _add_torso_std(0.0, 0.12, -0.08, pitch_x=-0.92)
            _add_arm(faces, sl, (-0.28, 0.08, -0.34), (-0.22, 0.06, -0.06), limb_rgb)
            _add_arm(faces, sr, (0.28, 0.08, -0.34), (0.22, 0.06, -0.06), limb_rgb)
            head_top, eye_local, gaze_end = _append_head(faces, neck, head_yaw_rad, head_rgb, visor_rgb, eye_rgb, head_pitch_rad=0.10 + h_pitch, eyes_closed=eyes_closed)
        elif sub_pose == "lie_side":
            shadow_rx, shadow_rz = 0.56, 0.78
            # Build curled side-lying figure cleanly in local space then roll onto right side above floor
            sub_faces: List[Face3D] = []
            sub_faces.extend(_make_tapered_box(0.0, 0.82, 0.0, 0.30, 0.21, 0.28, 0.20, 0.16, pelvis_rgb))
            _add_leg(sub_faces, (-0.10, 0.82, 0.0), (-0.10, 0.56, 0.30), (-0.10, 0.18, 0.14), pelvis_rgb, limb_rgb)
            _add_leg(sub_faces, (0.10, 0.82, 0.0), (0.10, 0.56, 0.32), (0.10, 0.18, 0.16), pelvis_rgb, limb_rgb)
            t_piv = (0.0, 0.99, 0.0)
            torso = _make_tapered_box(0.0, 0.99, 0.0, 0.285, 0.20, 0.43, 0.235, 0.43, torso_rgb)
            lapel = _make_tapered_box(0.0, 1.24, 0.115, 0.24, 0.024, 0.31, 0.024, 0.14, lapel_rgb, depth_bias=-0.01)
            sub_faces.extend(_transform_faces_local(torso + lapel, t_piv, pitch_x=0.14))
            # Lower (right) arm bends forward under cheek as support; upper (left) arm drapes softly along torso
            _add_arm(sub_faces, (0.24, 1.36, 0.0), (0.24, 1.50, 0.26), (0.14, 1.54, 0.16), limb_rgb)
            _add_arm(sub_faces, (-0.24, 1.36, 0.0), (-0.25, 1.12, 0.12), (-0.10, 0.96, 0.22), limb_rgb)
            ht, el, ge = _append_head(sub_faces, (0.0, 1.42, 0.06), head_yaw_rad, head_rgb, visor_rgb, eye_rgb, head_pitch_rad=0.06, eyes_closed=eyes_closed)
            # Lay back (-pi/2 around X), then roll onto right side (-pi/2 around Z); lift spine center to y=0.28
            piv0: Vec3 = (0.0, 0.85, 0.0)
            placed = _transform_faces_local(sub_faces, piv0, pitch_x=-math.pi * 0.5, roll_z=-math.pi * 0.5, offset=(0.0, -0.57, 0.0))
            faces.extend(placed)

            def _map_side(p: Vec3) -> Vec3:
                q = _sub3(p, piv0)
                q = _rot_x(q, -math.pi * 0.5)
                q = _rot_z(q, -math.pi * 0.5)
                return _add3(_add3(q, piv0), (0.0, -0.57, 0.0))

            head_top, eye_local, gaze_end = _map_side(ht), _map_side(el), _map_side(ge)
            head_top = (head_top[0], max(head_top[1], 0.44), head_top[2])
        else:  # lie_supine (flat on back, face looking straight up +Y!)
            sub_faces = []
            sub_faces.extend(_make_tapered_box(0.0, 0.82, 0.0, 0.30, 0.21, 0.28, 0.20, 0.16, pelvis_rgb))
            _add_leg(sub_faces, (-0.105, 0.84, 0.0), (-0.105, 0.42, 0.0), (-0.105, 0.0, 0.02), pelvis_rgb, limb_rgb)
            _add_leg(sub_faces, (0.105, 0.84, 0.0), (0.105, 0.42, 0.0), (0.105, 0.0, 0.02), pelvis_rgb, limb_rgb)
            sub_faces.extend(_make_tapered_box(0.0, 0.99, 0.0, 0.285, 0.20, 0.43, 0.235, 0.43, torso_rgb))
            sub_faces.extend(_make_tapered_box(0.0, 1.24, 0.115, 0.24, 0.024, 0.31, 0.024, 0.14, lapel_rgb, depth_bias=-0.01))
            _add_arm(sub_faces, (-0.25, 1.36, 0.0), (-0.30, 1.08, 0.0), (-0.32, 0.80, 0.02), limb_rgb)
            _add_arm(sub_faces, (0.25, 1.36, 0.0), (0.30, 1.08, 0.0), (0.32, 0.80, 0.02), limb_rgb)
            ht, el, ge = _append_head(sub_faces, (0.0, 1.42, 0.0), head_yaw_rad, head_rgb, visor_rgb, eye_rgb, eyes_closed=eyes_closed)
            piv0 = (0.0, 0.85, 0.0)
            placed = _transform_faces_local(sub_faces, piv0, pitch_x=-math.pi * 0.5, offset=(0.0, -0.71, 0.0))
            faces.extend(placed)

            def _map_sup(p: Vec3) -> Vec3:
                q = _rot_x(_sub3(p, piv0), -math.pi * 0.5)
                return _add3(_add3(q, piv0), (0.0, -0.71, 0.0))

            head_top, eye_local, gaze_end = _map_sup(ht), _map_sup(el), _map_sup(ge)
            head_top = (head_top[0], max(head_top[1], 0.32), head_top[2])

    origin = (ax, ay, az)
    world_faces = _xform_faces(faces, origin, yaw_rad, scale=sc)
    sh_mul = 1.0 + min(0.55, max(0.0, ay) * 0.12)
    shadow_poly = _make_floor_disc(ax, az, shadow_rx * sc * sh_mul, shadow_rz * sc * sh_mul)
    gaze_start = _add3(_rot_y((eye_local[0] * sc, eye_local[1] * sc, eye_local[2] * sc), yaw_rad), origin)
    gaze_end_w = _add3(_rot_y((gaze_end[0] * sc, gaze_end[1] * sc, gaze_end[2] * sc), yaw_rad), origin)
    head_anchor = _add3(_rot_y((head_top[0] * sc, (head_top[1] + 0.14) * sc, head_top[2] * sc), yaw_rad), origin)
    return (world_faces, shadow_poly, (gaze_start, gaze_end_w), head_anchor, head_top[1] * sc)


# ---------------------------------------------------------------------------
# Minimal Architectural Prop Builder
# ---------------------------------------------------------------------------

def build_prop_geometry(prop: Dict[str, Any], is_dark: bool) -> Tuple[List[Face3D], List[Vec3], Vec3]:
    kind = str(prop.get("kind", "block"))
    px = float(prop.get("x", 0.0))
    py = float(prop.get("y", 0.0))
    pz = float(prop.get("z", 0.0))
    w = float(prop.get("w", 1.0))
    h = float(prop.get("h", 1.0))
    d = float(prop.get("d", 0.25))
    yaw_rad = math.radians(float(prop.get("yaw", 0.0)))

    raw_rgb = _hex_to_rgb(prop.get("color", "#64748B"))
    studio_neutral = (108, 118, 134) if is_dark else (188, 194, 204)
    base_rgb = _mix_rgb(studio_neutral, raw_rgb, 0.45)

    faces: List[Face3D] = []
    if kind == "doorway":
        jamb_w = max(0.11, min(w * 0.18, 0.22))
        lintel_h = max(0.12, min(h * 0.12, 0.24))
        side_h = max(0.2, h - lintel_h)
        faces.extend(_make_tapered_box(-(w - jamb_w) * 0.5, py, 0.0, jamb_w, d, jamb_w, d, side_h, base_rgb))
        faces.extend(_make_tapered_box((w - jamb_w) * 0.5, py, 0.0, jamb_w, d, jamb_w, d, side_h, base_rgb))
        faces.extend(_make_tapered_box(0.0, py + side_h, 0.0, w, d, w, d, lintel_h, _scale_rgb(base_rgb, 0.94)))
    elif kind == "window":
        frame_t = max(0.09, min(min(w, h) * 0.11, 0.16))
        inner_h = max(0.2, h - frame_t * 2.0)
        faces.extend(_make_tapered_box(0.0, py, 0.0, w, d, w, d, frame_t, base_rgb))
        faces.extend(_make_tapered_box(0.0, py + h - frame_t, 0.0, w, d, w, d, frame_t, base_rgb))
        faces.extend(_make_tapered_box(-(w - frame_t) * 0.5, py + frame_t, 0.0, frame_t, d, frame_t, d, inner_h, base_rgb))
        faces.extend(_make_tapered_box((w - frame_t) * 0.5, py + frame_t, 0.0, frame_t, d, frame_t, d, inner_h, base_rgb))
        mull_w = max(0.04, frame_t * 0.45)
        faces.extend(_make_tapered_box(0.0, py + frame_t, 0.0, mull_w, d * 0.7, mull_w, d * 0.7, inner_h, _scale_rgb(base_rgb, 1.05)))
    elif kind == "table":
        top_h = min(0.07, h * 0.14)
        leg_h = max(0.15, h - top_h)
        leg_w = max(0.05, min(w, d) * 0.09)
        lx = max(0.08, (w - leg_w) * 0.5 - 0.04)
        lz = max(0.08, (d - leg_w) * 0.5 - 0.04)
        for sx in (-lx, lx):
            for sz in (-lz, lz):
                faces.extend(_make_tapered_box(sx, py, sz, leg_w, leg_w, leg_w, leg_w, leg_h, _scale_rgb(base_rgb, 0.88)))
        faces.extend(_make_tapered_box(0.0, py + leg_h, 0.0, w, d, w, d, top_h, base_rgb))
    elif kind == "chair":
        seat_y = py + h * 0.50
        seat_h = 0.05
        leg_w = 0.045
        lx = max(0.06, w * 0.5 - 0.05)
        lz = max(0.06, d * 0.5 - 0.05)
        for sx in (-lx, lx):
            for sz in (-lz, lz):
                faces.extend(_make_tapered_box(sx, py, sz, leg_w, leg_w, leg_w, leg_w, seat_y - py, _scale_rgb(base_rgb, 0.86)))
        faces.extend(_make_tapered_box(0.0, seat_y, 0.0, w, d, w, d, seat_h, base_rgb))
        back_h = max(0.18, h - (seat_y - py) - seat_h)
        faces.extend(_make_tapered_box(0.0, seat_y + seat_h, -(d * 0.5 - 0.03), w, 0.055, w, 0.055, back_h, _scale_rgb(base_rgb, 0.94)))
    elif kind == "sofa":
        arm_w = max(0.12, min(w * 0.14, 0.24))
        back_d = max(0.14, min(d * 0.24, 0.24))
        seat_h = max(0.24, h * 0.46)
        arm_h = max(seat_h + 0.12, h * 0.72)
        inner_w = max(0.3, w - arm_w * 2.0)
        # Seat cushion & base
        faces.extend(_make_tapered_box(0.0, py, back_d * 0.35, inner_w, max(0.2, d - back_d * 0.7), inner_w, max(0.2, d - back_d * 0.7), seat_h, base_rgb))
        # Backrest
        faces.extend(_make_tapered_box(0.0, py, -(d - back_d) * 0.5, w, back_d, w, back_d, h, _scale_rgb(base_rgb, 0.92)))
        # Left & right armrests
        arm_x = (w - arm_w) * 0.5
        faces.extend(_make_tapered_box(-arm_x, py, back_d * 0.25, arm_w, max(0.2, d - back_d * 0.5), arm_w, max(0.2, d - back_d * 0.5), arm_h, _scale_rgb(base_rgb, 0.96)))
        faces.extend(_make_tapered_box(arm_x, py, back_d * 0.25, arm_w, max(0.2, d - back_d * 0.5), arm_w, max(0.2, d - back_d * 0.5), arm_h, _scale_rgb(base_rgb, 0.96)))
    elif kind == "railing":
        rail_h = max(0.05, min(0.08, h * 0.08))
        post_w = max(0.045, min(0.08, d * 0.65))
        # Top handrail & low baseboard rail
        faces.extend(_make_tapered_box(0.0, py + h - rail_h, 0.0, w, d, w, d, rail_h, base_rgb))
        faces.extend(_make_tapered_box(0.0, py + 0.06, 0.0, w, d * 0.7, w, d * 0.7, rail_h * 0.75, _scale_rgb(base_rgb, 0.90)))
        n_posts = max(2, min(8, int(round(w / 0.55)) + 1))
        inner_h = max(0.15, h - rail_h)
        for pi in range(n_posts):
            frac = pi / float(n_posts - 1)
            px_l = -w * 0.5 + post_w * 0.5 + frac * max(0.0, w - post_w)
            faces.extend(_make_tapered_box(px_l, py, 0.0, post_w, post_w, post_w, post_w, inner_h, _scale_rgb(base_rgb, 0.88)))
    elif kind == "stairs":
        steps = 5
        step_d = d / float(steps)
        step_h = h / float(steps)
        for si in range(steps):
            cur_h = step_h * (si + 1)
            sz = (d * 0.5) - step_d * (si + 0.5)
            tone = 1.0 - si * 0.025
            faces.extend(_make_tapered_box(0.0, py, sz, w, step_d, w, step_d, cur_h, _scale_rgb(base_rgb, tone)))
    else:
        faces.extend(_make_tapered_box(0.0, py, 0.0, w, d, w, d, h, base_rgb))

    world_faces = _xform_faces(faces, (px, 0.0, pz), yaw_rad, scale=1.0)
    ring = _make_prop_floor_ring(px, pz, w, d, yaw_rad, pad=0.08)
    label_anchor = _add3(_rot_y((0.0, py + h + 0.12, 0.0), yaw_rad), (px, 0.0, pz))
    return (world_faces, ring, label_anchor)


# ---------------------------------------------------------------------------
# Clipping, Shading & Projection Pipeline
# ---------------------------------------------------------------------------

def _clip_poly_near(pts: List[Vec3], near_z: float = _NEAR_Z) -> List[Vec3]:
    if not pts:
        return []
    out: List[Vec3] = []
    n = len(pts)
    for i in range(n):
        a = pts[i]
        b = pts[(i + 1) % n]
        a_in = a[2] >= near_z
        b_in = b[2] >= near_z
        if a_in and b_in:
            out.append(b)
        elif a_in and not b_in:
            t = (near_z - a[2]) / (b[2] - a[2] - 1e-9)
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, near_z))
        elif not a_in and b_in:
            t = (near_z - a[2]) / (b[2] - a[2] + 1e-9)
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, near_z))
            out.append(b)
    return out


def _clip_seg_near(a: Vec3, b: Vec3, near_z: float = _NEAR_Z) -> Optional[Tuple[Vec3, Vec3]]:
    a_in = a[2] >= near_z
    b_in = b[2] >= near_z
    if not a_in and not b_in:
        return None
    if a_in and b_in:
        return (a, b)
    dz = b[2] - a[2]
    if abs(dz) < 1e-9:
        return None
    t = (near_z - a[2]) / dz
    mid = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, near_z)
    return (a, mid) if a_in else (mid, b)


def _to_screen(ndc_x: float, ndc_y: float, frame_x: float, frame_y: float, frame_w: float, frame_h: float) -> Pt2:
    return (
        frame_x + (ndc_x * 0.5 + 0.5) * frame_w,
        frame_y + (0.5 - ndc_y * 0.5) * frame_h,
    )


def _shade_face(
    base: RGB,
    world_normal: Vec3,
    view_dir: Vec3,
    lighting_key: str,
    is_dark: bool,
) -> Tuple[RGB, RGB]:
    key_l, fill_l, amb_light, amb_dark, key_gain, fill_gain, rim_gain = _LIGHTING_PROFILES.get(
        lighting_key, _LIGHTING_PROFILES["front"]
    )
    nd_key = max(0.0, _dot3(world_normal, key_l))
    nd_fill = max(0.0, _dot3(world_normal, fill_l))
    ambient = amb_dark if is_dark else amb_light
    intensity = ambient + nd_key * key_gain + nd_fill * fill_gain
    if rim_gain > 0.0:
        nd_view = max(0.0, _dot3(world_normal, view_dir))
        intensity += ((1.0 - nd_view) ** 1.7) * rim_gain
    fill = _scale_rgb(base, min(1.26, intensity))
    stroke = _scale_rgb(fill, 0.62 if is_dark else 0.68)
    return (fill, stroke)


def _compute_horizon_seg(
    basis: Dict[str, Any],
    sensor_w: float,
    sensor_h: float,
    frame_x: float,
    frame_y: float,
    frame_w: float,
    frame_h: float,
) -> Optional[Tuple[Pt2, Pt2]]:
    fwd = basis["forward"]
    yaw = math.atan2(fwd[0], fwd[2])
    h_fwd = (math.sin(yaw), 0.0, math.cos(yaw))
    h_right = (math.cos(yaw), 0.0, -math.sin(yaw))
    p_left = _add3(basis["pos"], (h_fwd[0] * 100.0 - h_right[0] * 140.0, 0.0, h_fwd[2] * 100.0 - h_right[2] * 140.0))
    p_right = _add3(basis["pos"], (h_fwd[0] * 100.0 + h_right[0] * 140.0, 0.0, h_fwd[2] * 100.0 + h_right[2] * 140.0))
    c0 = world_to_camera(p_left, basis)
    c1 = world_to_camera(p_right, basis)
    clipped = _clip_seg_near(c0, c1, _NEAR_Z)
    if clipped is None:
        return None
    pr0 = project_camera_point(clipped[0], basis["focal_mm"], sensor_w, sensor_h, _NEAR_Z)
    pr1 = project_camera_point(clipped[1], basis["focal_mm"], sensor_w, sensor_h, _NEAR_Z)
    if pr0 is None or pr1 is None:
        return None
    return (
        _to_screen(pr0[0], pr0[1], frame_x, frame_y, frame_w, frame_h),
        _to_screen(pr1[0], pr1[1], frame_x, frame_y, frame_w, frame_h),
    )


def _update_bbox(bbox: Optional[Tuple[float, float, float, float]], pts: List[Pt2]) -> Optional[Tuple[float, float, float, float]]:
    if not pts:
        return bbox
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    mnx, mny, mxx, mxy = min(xs), min(ys), max(xs), max(ys)
    if bbox is None:
        return (mnx, mny, mxx, mxy)
    return (min(bbox[0], mnx), min(bbox[1], mny), max(bbox[2], mxx), max(bbox[3], mxy))


def project_3d_scene(
    raw_spec: Dict[str, Any],
    frame_x: float,
    frame_y: float,
    frame_w: float,
    frame_h: float,
    is_dark: bool = False,
) -> ProjectedScene:
    spec = normalize_spec(raw_spec)
    basis = compute_camera_basis(spec["camera"])
    sw, sh = sensor_size_mm(spec["aspect_ratio"])
    focal = basis["focal_mm"]
    cam_pos = basis["pos"]

    horizon_seg = _compute_horizon_seg(basis, sw, sh, frame_x, frame_y, frame_w, frame_h)

    grid_lines: List[ProjectedLine] = []
    for gx in range(-6, 7):
        c0 = world_to_camera((float(gx), 0.0, -8.0), basis)
        c1 = world_to_camera((float(gx), 0.0, 6.0), basis)
        clipped = _clip_seg_near(c0, c1, _NEAR_Z)
        if clipped is None:
            continue
        pr0 = project_camera_point(clipped[0], focal, sw, sh, _NEAR_Z)
        pr1 = project_camera_point(clipped[1], focal, sw, sh, _NEAR_Z)
        if pr0 and pr1:
            is_axis = (gx == 0)
            grid_lines.append(
                ProjectedLine(
                    _to_screen(pr0[0], pr0[1], frame_x, frame_y, frame_w, frame_h),
                    _to_screen(pr1[0], pr1[1], frame_x, frame_y, frame_w, frame_h),
                    width=1.35 if is_axis else 0.75,
                    alpha=0.58 if is_axis else 0.20,
                    accent=is_axis,
                    axis_kind="y" if is_axis else None,
                )
            )
    for gz in range(-8, 7):
        c0 = world_to_camera((-6.0, 0.0, float(gz)), basis)
        c1 = world_to_camera((6.0, 0.0, float(gz)), basis)
        clipped = _clip_seg_near(c0, c1, _NEAR_Z)
        if clipped is None:
            continue
        pr0 = project_camera_point(clipped[0], focal, sw, sh, _NEAR_Z)
        pr1 = project_camera_point(clipped[1], focal, sw, sh, _NEAR_Z)
        if pr0 and pr1:
            is_axis = (gz == 0)
            grid_lines.append(
                ProjectedLine(
                    _to_screen(pr0[0], pr0[1], frame_x, frame_y, frame_w, frame_h),
                    _to_screen(pr1[0], pr1[1], frame_x, frame_y, frame_w, frame_h),
                    width=1.35 if is_axis else 0.75,
                    alpha=0.58 if is_axis else 0.20,
                    accent=is_axis,
                    axis_kind="x" if is_axis else None,
                )
            )

    def _project_world_poly(verts: List[Vec3]) -> Optional[List[Pt2]]:
        cam_pts = [world_to_camera(v, basis) for v in verts]
        clipped = _clip_poly_near(cam_pts, _NEAR_Z)
        if len(clipped) < 3:
            return None
        pts2: List[Pt2] = []
        for cp in clipped:
            pr = project_camera_point(cp, focal, sw, sh, _NEAR_Z)
            if pr is None:
                return None
            pts2.append(_to_screen(pr[0], pr[1], frame_x, frame_y, frame_w, frame_h))
        return pts2

    def _collect_faces(
        world_faces: List[Face3D],
        out_faces: List[ProjectedFace],
        entity_key: Optional[Tuple[str, str]] = None,
    ) -> Tuple[Optional[Tuple[float, float, float, float]], float]:
        bbox: Optional[Tuple[float, float, float, float]] = None
        best_z = 9999.0
        for f in world_faces:
            if len(f.verts) < 3:
                continue
            v0, v1, v2 = f.verts[0], f.verts[1], f.verts[2]
            wn = _norm3(_cross3(_sub3(v1, v0), _sub3(v2, v0)))
            fc = (
                sum(v[0] for v in f.verts) / len(f.verts),
                sum(v[1] for v in f.verts) / len(f.verts),
                sum(v[2] for v in f.verts) / len(f.verts),
            )
            to_cam = _sub3(cam_pos, fc)
            if _dot3(wn, to_cam) <= 0.0:
                continue
            view_dir = _norm3(to_cam)
            cam_pts = [world_to_camera(v, basis) for v in f.verts]
            clipped = _clip_poly_near(cam_pts, _NEAR_Z)
            if len(clipped) < 3:
                continue
            pts2: List[Pt2] = []
            z_sum = 0.0
            for cp in clipped:
                pr = project_camera_point(cp, focal, sw, sh, _NEAR_Z)
                if pr is None:
                    break
                pts2.append(_to_screen(pr[0], pr[1], frame_x, frame_y, frame_w, frame_h))
                z_sum += cp[2]
            if len(pts2) < 3:
                continue
            avg_z = z_sum / len(pts2)
            fill, stroke = _shade_face(f.color, wn, view_dir, spec["lighting"], is_dark)
            out_faces.append(ProjectedFace(pts2, fill, stroke, avg_z + f.depth_bias, alpha=f.alpha, entity_key=entity_key))
            bbox = _update_bbox(bbox, pts2)
            if avg_z < best_z:
                best_z = avg_z
        return (bbox, best_z)

    shadows: List[List[Pt2]] = []
    faces_out: List[ProjectedFace] = []
    actors_info: List[ProjectedActorInfo] = []
    props_info: List[ProjectedPropInfo] = []

    for actor in spec["actors"]:
        w_faces, shadow_poly, gaze_seg, head_anchor, _ht = build_actor_geometry(actor, is_dark)
        sp = _project_world_poly(shadow_poly)
        if sp:
            shadows.append(sp)
        bbox, best_z = _collect_faces(w_faces, faces_out, entity_key=("actor", actor["id"]))

        ay_val = float(actor.get("y", 0.0))
        ring_r = 0.72 if actor.get("pose") == "lying" else 0.36
        ring_pts = _project_world_poly(
            _make_floor_disc(float(actor["x"]), float(actor["z"]), ring_r * float(actor["scale"]), ring_r * float(actor["scale"]), y=ay_val + 0.010, segs=16)
        ) or []

        plumb_2d: Optional[Tuple[Pt2, Pt2]] = None
        if abs(ay_val) >= 0.05:
            pb_clip = _clip_seg_near(
                world_to_camera((float(actor["x"]), 0.0, float(actor["z"])), basis),
                world_to_camera((float(actor["x"]), ay_val, float(actor["z"])), basis),
                _NEAR_Z,
            )
            if pb_clip is not None:
                p0 = project_camera_point(pb_clip[0], focal, sw, sh, _NEAR_Z)
                p1 = project_camera_point(pb_clip[1], focal, sw, sh, _NEAR_Z)
                if p0 and p1:
                    plumb_2d = (
                        _to_screen(p0[0], p0[1], frame_x, frame_y, frame_w, frame_h),
                        _to_screen(p1[0], p1[1], frame_x, frame_y, frame_w, frame_h),
                    )

        ha_pr = project_camera_point(world_to_camera(head_anchor, basis), focal, sw, sh, _NEAR_Z)
        ha_2d = _to_screen(ha_pr[0], ha_pr[1], frame_x, frame_y, frame_w, frame_h) if ha_pr else None

        g_clip = _clip_seg_near(world_to_camera(gaze_seg[0], basis), world_to_camera(gaze_seg[1], basis), _NEAR_Z)
        gaze_2d: Optional[Tuple[Pt2, Pt2]] = None
        if g_clip is not None:
            gp0 = project_camera_point(g_clip[0], focal, sw, sh, _NEAR_Z)
            gp1 = project_camera_point(g_clip[1], focal, sw, sh, _NEAR_Z)
            if gp0 and gp1:
                gaze_2d = (
                    _to_screen(gp0[0], gp0[1], frame_x, frame_y, frame_w, frame_h),
                    _to_screen(gp1[0], gp1[1], frame_x, frame_y, frame_w, frame_h),
                )

        actors_info.append(
            ProjectedActorInfo(
                actor_id=actor["id"],
                character_id=actor.get("character_id"),
                color_hex=actor["color"],
                head_anchor=ha_2d,
                gaze_seg=gaze_2d,
                bbox=bbox,
                cam_z=best_z,
                floor_ring=ring_pts,
                plumb_seg=plumb_2d,
            )
        )

    for prop in spec["props"]:
        w_faces, floor_ring, label_anchor = build_prop_geometry(prop, is_dark)
        bbox, best_z = _collect_faces(w_faces, faces_out, entity_key=("prop", prop["id"]))
        ring_2d = _project_world_poly(floor_ring) or []
        la_pr = project_camera_point(world_to_camera(label_anchor, basis), focal, sw, sh, _NEAR_Z)
        la_2d = _to_screen(la_pr[0], la_pr[1], frame_x, frame_y, frame_w, frame_h) if la_pr else None

        props_info.append(
            ProjectedPropInfo(
                prop_id=prop["id"],
                kind=prop["kind"],
                label=prop.get("label", ""),
                color_hex=prop["color"],
                label_anchor=la_2d,
                bbox=bbox,
                cam_z=best_z,
                floor_ring=ring_2d,
            )
        )

    faces_out.sort(key=lambda pf: pf.depth, reverse=True)
    return ProjectedScene(
        horizon_seg=horizon_seg,
        grid_lines=grid_lines,
        shadows=shadows,
        faces=faces_out,
        actors=actors_info,
        props=props_info,
    )
