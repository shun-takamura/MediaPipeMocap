"""キャプチャ済みモーションをターゲットモデルの骨格へリターゲットする。

方式（グローバル空間での回転差分の転写）:
  ソース骨格（このアプリの21ジョイント）はバインド回転が常に単位なので、
  キャプチャ済みグローバル回転 q_src_global がそのまま「バインドからの回転差分」になる。
  これをターゲットジョイントのバインドグローバル回転に左から合成する:

      q_tgt_animated_global[k] = q_src_global[j] * q_corr[k] * q_tgt_bind_global[k]

  その後、ターゲット自身の階層でローカル回転に戻す:

      q_tgt_animated_local[k] = conj(resolved_global[parent]) * q_tgt_animated_global[k]

  未マッピングのジョイントはバインドのローカル回転のまま（resolved_global には
  バインド値を合成して子の計算に使う）。指ボーンなどソースに対応が無い部位は
  自然に「バインドポーズで固定」になる。

ひねり補正 q_corr は「ボーン軸（バインド時のジョイント→最初の子の方向）まわりの
回転角（度）」として指定する。子が無いジョイントはグローバルY軸を使う。
"""

from __future__ import annotations

import math

from rig import (Q_IDENTITY, q_conj, q_mul, q_normalize,
                 v_len, v_normalize, v_sub)
from gltf_import import TargetModel


def _rotate_vec(q, v):
    qv = (v[0], v[1], v[2], 0.0)
    r = q_mul(q_mul(q, qv), q_conj(q))
    return (r[0], r[1], r[2])


def _axis_angle_quat(axis, degrees):
    if abs(degrees) < 1e-9:
        return Q_IDENTITY
    half = math.radians(degrees) * 0.5
    s = math.sin(half)
    a = v_normalize(axis)
    return q_normalize((a[0] * s, a[1] * s, a[2] * s, math.cos(half)))


def _bone_axis(target: TargetModel, k: int) -> tuple:
    """ひねり補正の回転軸 = バインド時のボーン方向（ジョイント→最初の子）"""
    children = [c for c in range(len(target.joint_names)) if target.parent[c] == k]
    if not children:
        return (0.0, 1.0, 0.0)
    p0 = target.bind_global_position(k)
    p1 = target.bind_global_position(children[0])
    d = v_sub(p1, p0)
    if v_len(d) < 1e-8:
        return (0.0, 1.0, 0.0)
    return v_normalize(d)


def compute_auto_scale(mocap: dict, target: TargetModel, mapping: dict) -> float:
    """ルート移動量のスケール係数を Hips↔Head 間の距離比から自動算出する。
    どちらかが未マッピングなら 1.0。"""
    tgt_hips = mapping.get("Hips")
    tgt_head = mapping.get("Head")
    if not tgt_hips or not tgt_head:
        return 1.0

    src_by_name = {j["name"]: j for j in mocap["joints"]}
    src_len = v_len(v_sub(src_by_name["Head"]["bind_p"],
                          src_by_name["Hips"]["bind_p"]))
    tgt_len = v_len(v_sub(
        target.bind_global_position(target.joint_index(tgt_head)),
        target.bind_global_position(target.joint_index(tgt_hips))))
    if src_len < 1e-8:
        return 1.0
    return tgt_len / src_len


def retarget(mocap: dict, target: TargetModel, mapping: dict,
             corrections: dict | None = None,
             root_scale: float | None = None) -> dict:
    """リターゲットを実行し、エクスポータに渡せる結果 dict を返す。

    mocap:       rig.solve() / capture_project.load() の結果
    target:      gltf_import.load_gltf() で読んだターゲットモデル
    mapping:     {ソースジョイント名: ターゲットジョイント名}（未割当は含めない）
    corrections: {ターゲットジョイント名: ひねり補正角(度)}
    root_scale:  ルート移動のスケール係数（None なら自動算出）

    Returns dict:
        joint_names, parent, bind_local_t/r/s: ターゲット骨格の情報
        times, duration
        rot_local_keys: {tgt_name: [(t, quat)]}  マッピング済みジョイントのみ
        root_trans_keys: [(t, vec3)] or None     ルート（Hips対応先）のローカル並進
        root_joint: str or None
        root_scale: 使用したスケール係数
    """
    corrections = corrections or {}
    if root_scale is None:
        root_scale = compute_auto_scale(mocap, target, mapping)

    n = len(target.joint_names)
    times = mocap["times"]
    q_global_keys = mocap["q_global_keys"]

    # ターゲットジョイント index → ソースジョイント名
    tgt_to_src: dict[int, str] = {}
    for src_name, tgt_name in mapping.items():
        if not tgt_name:
            continue
        if tgt_name not in target.joint_names:
            raise ValueError(f"ターゲットにジョイント '{tgt_name}' がありません")
        tgt_to_src[target.joint_index(tgt_name)] = src_name

    # ひねり補正クォータニオンを事前計算
    q_corr = [Q_IDENTITY] * n
    for tgt_name, degrees in corrections.items():
        if tgt_name in target.joint_names:
            k = target.joint_index(tgt_name)
            q_corr[k] = _axis_angle_quat(_bone_axis(target, k), degrees)

    rot_local_keys: dict[str, list] = {target.joint_names[k]: []
                                       for k in tgt_to_src}
    prev_q: dict[int, tuple] = {}

    for fi, t in enumerate(times):
        resolved_global = [Q_IDENTITY] * n
        for k in range(n):  # 階層順（親が先）保証済み
            parent = target.parent[k]
            parent_g = resolved_global[parent] if parent >= 0 else Q_IDENTITY
            if k in tgt_to_src:
                src_name = tgt_to_src[k]
                q_src = q_global_keys[src_name][fi][1]
                g = q_mul(q_mul(q_src, q_corr[k]), target.bind_global_r[k])
                resolved_global[k] = q_normalize(g)
                q_local = q_normalize(q_mul(q_conj(parent_g), resolved_global[k]))
                # 符号の連続性（slerp反転防止）
                pq = prev_q.get(k)
                if pq is not None and (q_local[0] * pq[0] + q_local[1] * pq[1] +
                                       q_local[2] * pq[2] + q_local[3] * pq[3]) < 0.0:
                    q_local = (-q_local[0], -q_local[1], -q_local[2], -q_local[3])
                prev_q[k] = q_local
                rot_local_keys[target.joint_names[k]].append((t, q_local))
            else:
                resolved_global[k] = q_normalize(
                    q_mul(parent_g, target.bind_local_r[k]))

    # ルート並進: ソースHipsの移動量をスケールしてターゲットのローカル並進へ
    root_joint = mapping.get("Hips")
    root_trans_keys = None
    if root_joint and root_joint in target.joint_names:
        k = target.joint_index(root_joint)
        parent = target.parent[k]
        # 親のバインドグローバル回転の逆で、ワールド移動量を親ローカル空間へ
        parent_bind_g = target.bind_global_r[parent] if parent >= 0 else Q_IDENTITY
        inv_parent = q_conj(parent_bind_g)
        src_bind_pos = next(j["bind_p"] for j in mocap["joints"]
                            if j["name"] == "Hips")
        bind_t = target.bind_local_t[k]
        root_trans_keys = []
        for t, pos in mocap["root_trans_keys"]:
            delta_world = (
                (pos[0] - src_bind_pos[0]) * root_scale,
                (pos[1] - src_bind_pos[1]) * root_scale,
                (pos[2] - src_bind_pos[2]) * root_scale)
            d_local = _rotate_vec(inv_parent, delta_world)
            root_trans_keys.append((t, (bind_t[0] + d_local[0],
                                        bind_t[1] + d_local[1],
                                        bind_t[2] + d_local[2])))

    return {
        "joint_names": list(target.joint_names),
        "parent": list(target.parent),
        "bind_local_t": list(target.bind_local_t),
        "bind_local_r": list(target.bind_local_r),
        "bind_local_s": list(target.bind_local_s),
        "times": list(times),
        "duration": mocap["duration"],
        "rot_local_keys": rot_local_keys,
        "root_trans_keys": root_trans_keys,
        "root_joint": root_joint,
        "root_scale": root_scale,
    }
