# -*- coding: utf-8 -*-

"""
音·创 v3 内置的 红石中继器结构生成插件的附加包打包与自动加载功能

本模块只做「文件组织 + 导入流程」的便利化，绝不改变结构的形状：
沿「前」轴把整块结构切成若干小段（每段仍与原结构逐格一致），
并生成一段自动加载函数，逐段使用 ``structure load`` 载入、
在需要时先把玩家传送到下一段位置并等待该区域加载完成再载入。

为避免额外内存占用，切片与写出采用流式处理：一次只切出一段、
直接写入 .mcpack（zip）对应条目后即释放，不整体缓存所有分段的字节。
"""

"""
版权所有 © 2026 金羿
Copyright © 2026 Eilles

开源相关声明请见 仓库根目录下的 License.md
Terms & Conditions: License.md in the root directory
"""

# 睿乐组织 开发交流群 861684859
# Email TriM-Organization@hotmail.com
# 若需转载或借鉴 许可声明请查看仓库根目录下的 License.md

import json
import re
import zipfile
from typing import BinaryIO, Dict, Iterator

from TrimMCStruct import Structure

from Musicreater.builtin_plugins.mcstructure_common.packaging import (
    behavior_mcpack_manifest,
)

from .redstone_chain import ChainAxisFrame

STRUCTURE_NAMESPACE = "mystructure"
"""
行为包 ``structures`` 目录下的结构在 ``/structure`` 命令中的默认命名空间
"""


def _sanitize_mcname(name: str, fallback: str) -> str:
    """把任意字符串清洗为可用于《我的世界》资源标识的名称（仅字母、数字、下划线）"""
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", name or "")
    return cleaned or fallback


def _slice_structure_along_axis(
    structure: Structure, axis_index: int, start: int, end: int
) -> Structure:
    """
    沿指定轴截取结构 [start, end) 区间，得到一个新的子结构

    仅做数组切片与索引重映射，逐格保留原方块、状态与方块实体数据（NBT），
    不改变任何方块之间的相对位置关系。

    Parameters
    ------------
    structure: Structure
        原始结构
    axis_index: int
        截取所用的结构轴索引（0 为 x，1 为 y，2 为 z）
    start: int
        截取区间起点（含）
    end: int
        截取区间终点（不含）

    Returns
    ---------
    Structure
        截取所得的子结构
    """

    old_size = structure.size
    new_size = list(old_size)
    new_size[axis_index] = end - start
    new_size_tuple = (new_size[0], new_size[1], new_size[2])

    sliced = Structure(
        size=new_size_tuple,
        fill=None,
        compability_version=structure.compability_version,
    )

    # 截取方块索引数组（直接对内部 numpy 数组切片，避免逐格 get/set）
    indices = structure.structure_indecis
    if axis_index == 0:
        sub_indices = indices[start:end, :, :]
    elif axis_index == 1:
        sub_indices = indices[:, start:end, :]
    else:
        sub_indices = indices[:, :, start:end]
    sliced.structure_indecis = sub_indices.copy()

    # 复制调色板（索引与原件一致）
    sliced._palette = [block.copy() for block in structure._palette]

    # 重映射方块实体数据（附加 NBT）的平铺索引
    old_sy = old_size[1]
    old_sz = old_size[2]
    new_sy = new_size_tuple[1]
    new_sz = new_size_tuple[2]
    remapped: Dict[int, Dict] = {}
    for old_index, extra_data in structure._special_blocks.items():
        old_x = old_index // (old_sy * old_sz)
        remainder = old_index % (old_sy * old_sz)
        old_y = remainder // old_sz
        old_z = remainder % old_sz
        coord = [old_x, old_y, old_z]
        value = coord[axis_index]
        if start <= value < end:
            coord[axis_index] = value - start
            new_index = coord[0] * new_sy * new_sz + coord[1] * new_sz + coord[2]
            remapped[new_index] = extra_data
    sliced._special_blocks = remapped

    return sliced


def iter_structure_slices(
    structure: Structure, axis_index: int, segment_length: int
) -> Iterator[Structure]:
    """
    沿指定轴把结构切成若干长度不超过 ``segment_length`` 的子结构（惰性生成，一次仅一片）

    Parameters
    ------------
    structure: Structure
        原始结构
    axis_index: int
        切分所用的结构轴索引（0 为 x，2 为 z）
    segment_length: int
        每段的最大长度（沿该轴）

    迭代
    ----
    Structure
        按原轴顺序逐段产出的子结构
    """

    total = structure.size[axis_index]
    step = max(1, segment_length)
    for start in range(0, total, step):
        yield _slice_structure_along_axis(
            structure, axis_index, start, min(start + step, total)
        )


def _segment_dims(
    full_size: tuple, axis_index: int, segment_length: int, index: int
) -> tuple:
    """解析计算第 index 段结构的各维尺寸（无需真正切片）"""
    dims = list(full_size)
    start = index * segment_length
    dims[axis_index] = min(segment_length, full_size[axis_index] - start)
    return tuple(dims)


def write_addon(
    target: BinaryIO,
    structure: Structure,
    axis: ChainAxisFrame,
    segment_length: int,
    music_name: str,
    pack_name: str = "",
    namespace: str = "mscr",
) -> None:
    """
    把切片结构、自动加载函数与清单流式写入 .mcpack（zip）目标流

    采用流式处理：一次仅切出一段并直接写入 zip 条目，写完即释放，
    不在内存中整体保留全部分段的字节。

    Parameters
    ------------
    target: BinaryIO
        可写的二进制文件对象（如已打开的 .mcpack 文件或 BytesIO）
    structure: Structure
        整块结构
    axis: ChainAxisFrame
        轴向框架（取其中的「前」轴用于切片与传送方向）
    segment_length: int
        每段沿「前」轴的最大长度（格）
    music_name: str
        乐曲名称，用于生成结构文件名
    pack_name: str
        行为包显示名称，留空则使用乐曲名称
    namespace: str
        自动加载函数所在命名空间（functions/<namespace>/）
    """

    segment_length = max(1, segment_length)
    front_axis = axis.front_axis
    full_size = structure.size
    front_total = full_size[front_axis]
    segment_count = (front_total + segment_length - 1) // segment_length

    slug = _sanitize_mcname(music_name, "music")
    func_ns = _sanitize_mcname(namespace, "mscr")

    def structure_name(index: int) -> str:
        return "{}_{}".format(slug, index)

    def load_line(index: int) -> str:
        return "execute at @s run structure load {}:{} ~ ~ ~".format(
            STRUCTURE_NAMESPACE, structure_name(index)
        )

    def tp_line() -> str:
        # 沿「前」轴前进一段（结构数组坐标沿轴向正方向递增）
        if front_axis == 0:
            return "execute at @s run tp @s ~{} ~ ~".format(segment_length)
        return "execute at @s run tp @s ~ ~ ~{}".format(segment_length)

    def schedule_line(next_index: int) -> str:
        dims = _segment_dims(full_size, front_axis, segment_length, next_index)
        return (
            "execute at @s run schedule on_area_loaded add "
            "~ ~ ~ ~{} ~{} ~{} {}/load_{}"
        ).format(dims[0] - 1, dims[1] - 1, dims[2] - 1, func_ns, next_index)

    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zip_file:

        # 行为包清单（复用 mcstructure_common 的 manifest 生成器）
        manifest = behavior_mcpack_manifest(
            format_version=2,
            pack_description="由 音·创 生成的红石中继器音乐结构及其自动加载函数",
            pack_name=pack_name or music_name or "Musicreater Redstone Music",
            modules_description="红石中继器音乐结构与自动加载函数",
            modules_version=[0, 0, 1],
            pack_engine_version=[1, 21, 0],
        )
        zip_file.writestr(
            "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=4)
        )

        # 入口函数
        entry_lines = [
            "# 自动加载红石音乐结构：请站在结构基准点（第 0 段最小角）执行 /function {}/load".format(
                func_ns
            ),
            load_line(0),
        ]
        if segment_count > 1:
            entry_lines.append(tp_line())
            entry_lines.append(schedule_line(1))
        zip_file.writestr(
            "functions/{}/load.mcfunction".format(func_ns),
            "\n".join(entry_lines) + "\n",
        )

        # 后续各段函数
        for i in range(1, segment_count):
            lines = [load_line(i)]
            if i < segment_count - 1:
                lines.append(tp_line())
                lines.append(schedule_line(i + 1))
            zip_file.writestr(
                "functions/{}/load_{}.mcfunction".format(func_ns, i),
                "\n".join(lines) + "\n",
            )

        # 各段结构：一次只切一片，直接流式写入 zip 条目后释放
        for i in range(segment_count):
            start = i * segment_length
            end = min(start + segment_length, front_total)
            segment = _slice_structure_along_axis(structure, front_axis, start, end)
            with zip_file.open(
                "structures/{}.mcstructure".format(structure_name(i)), "w"
            ) as entry:
                segment.dump(entry) # pyright: ignore[reportArgumentType]
            del segment
