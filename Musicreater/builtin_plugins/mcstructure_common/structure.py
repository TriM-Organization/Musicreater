# -*- coding: utf-8 -*-
"""
MCSTRUCTURE 共享结构原语库 - 结构组装函数
"""

"""
版权所有 © 2026 金羿、玉衡Alioth
Copyright © 2026 Eilles, YuhengAlioth

开源相关声明请见 仓库根目录下的 License.md
Terms & Conditions: License.md in the root directory
"""

# 睿乐组织 开发交流群 861684859
# Email TriM-Organization@hotmail.com
# 若需转载或借鉴 许可声明请查看仓库目录下的 License.md


import math
from typing import List, Literal, Tuple

from TrimMCStruct import Block, Structure

from Musicreater.builtin_plugins.to_commands import MineCommand

from .constants import x, y, z, AXIS_PARTICULAR_VALUE, COMPABILITY_VERSION_119
from .blocks import form_command_block_in_NBT_struct, form_repeater_in_NBT_struct


def antiaxis(axis: Literal["x", "z", "X", "Z"]):
    """
    在 x-z 平面上，返回指定轴的另一个轴
    """

    return z if axis == x else x


def forward_IER(forward: bool):
    """
    把用逻辑值标记的方向值转为正负单位，用以乘上增量
    """
    return 1 if forward else -1


def command_statevalue(axis_: Literal["x", "y", "z", "X", "Y", "Z"], forward_: bool):
    return AXIS_PARTICULAR_VALUE[axis_.lower()][forward_]


def bottem_side_length_of_smallest_square_bottom_box(
    _total_block_count: int, _max_height: int
):
    """
    给定结构的总方块数量和规定的最大高度，返回该结构应当构成的图形在底面的外切正方形之边长

    Parameters
    ------------
    _total_block_count: int
        总方块数量
    _max_height: int
        规定的结构最大高度

    Returns
    ---------
    int
        外切正方形的边长
    """
    return math.ceil(math.sqrt(math.ceil(_total_block_count / _max_height)))


def commands_to_structure(
    commands: List[MineCommand],
    max_height: int = 64,
    compability_version_: int = COMPABILITY_VERSION_119,
):
    """
    由指令列表生成(纯指令方块)结构

    Parameters
    ------------
    commands: list
        指令列表
    max_height: int
        生成结构最大高度

    Returns
    ---------
    Structure, tuple[int, int, int], tuple[int, int, int]
        结构类, 结构占用大小, 终点坐标
    """

    _side_length = bottem_side_length_of_smallest_square_bottom_box(
        len(commands), max_height
    )

    struct = Structure(
        size=(_side_length, max_height, _side_length),  # 声明结构大小
        compability_version=compability_version_,
    )

    y_forward = True
    z_forward = True

    now_y = 0
    now_z = 0
    now_x = 0

    for command in commands:
        coordinate = (now_x, now_y, now_z)
        struct.set_block(
            coordinate,
            form_command_block_in_NBT_struct(
                command=command.command,
                coordinate=coordinate,
                particularValue=(
                    (1 if y_forward else 0)
                    if (
                        ((now_y != 0) and (not y_forward))
                        or (y_forward and (now_y != (max_height - 1)))
                    )
                    else (
                        (3 if z_forward else 2)
                        if (
                            ((now_z != 0) and (not z_forward))
                            or (z_forward and (now_z != _side_length - 1))
                        )
                        else 5
                    )
                ),
                impluse=2,
                condition=False,
                alwaysRun=True,
                tickDelay=command.delay,
                customName=command.annotation,
                executeOnFirstTick=False,
                trackOutput=True,
                compability_version_number=compability_version_,
            ),
        )

        now_y += 1 if y_forward else -1

        if ((now_y >= max_height) and y_forward) or ((now_y < 0) and (not y_forward)):
            now_y -= 1 if y_forward else -1

            y_forward = not y_forward

            now_z += 1 if z_forward else -1

            if ((now_z >= _side_length) and z_forward) or (
                (now_z < 0) and (not z_forward)
            ):
                now_z -= 1 if z_forward else -1
                z_forward = not z_forward
                now_x += 1

    return (
        struct,
        (
            now_x + 1,
            max_height if now_x or now_z else now_y,
            _side_length if now_x else now_z,
        ),
        (now_x, now_y, now_z),
    )


def _build_command_chain_placements(
    commands: List[MineCommand],
    base_block: str,
    axis_: str,
    compability_version_: int,
):
    """
    生成直线红石链的全部放置（含负方向归一化），返回 (placements, end_pos)。

    垂直布局（高度 3）：
      - 指令格: 指令方块 y=1，红石粉 y=2
      - 中继器格: 基底 y=0，中继器 y=1
    和弦沿侧轴展开，共享主格的红石粉零延迟。
    """
    if axis_ in ["z+", "Z+"]:
        extensioon_direction = z
        aside_direction = x
        repeater_facing = 2
        forward = True
    elif axis_ in ["z-", "Z-"]:
        extensioon_direction = z
        aside_direction = x
        repeater_facing = 0
        forward = False
    elif axis_ in ["x+", "X+"]:
        extensioon_direction = x
        aside_direction = z
        repeater_facing = 3
        forward = True
    elif axis_ in ["x-", "X-"]:
        extensioon_direction = x
        aside_direction = z
        repeater_facing = 1
        forward = False
    else:
        raise ValueError(f"axis_({axis_}) 参数错误。")

    goahead = forward_IER(forward)

    placements: List[Tuple[Tuple[int, int, int], Block]] = []
    pos_now = {x: 0, y: 0, z: 0}
    last_main_pos = None
    chord_index = 0

    event_tick = 0
    signal_tick = 0
    command_tick_delay = 0

    def place_repeater(delay: int) -> None:
        placements.append(
            (
                (pos_now[x], 0, pos_now[z]),
                Block(
                    "minecraft",
                    base_block,
                    compability_version=compability_version_,
                ),
            )
        )
        placements.append(
            (
                (pos_now[x], 1, pos_now[z]),
                form_repeater_in_NBT_struct(
                    delay=delay,
                    facing=repeater_facing,
                    compability_version_number=compability_version_,
                ),
            )
        )
        pos_now[extensioon_direction] += goahead

    def place_command(cmd, coordinate, tick_delay) -> None:
        placements.append(
            (
                coordinate,
                form_command_block_in_NBT_struct(
                    command=cmd.command,
                    coordinate=coordinate,
                    particularValue=command_statevalue(
                        extensioon_direction, forward
                    ),
                    impluse=0,
                    condition=False,
                    alwaysRun=False,
                    tickDelay=tick_delay,
                    customName=cmd.annotation,
                    compability_version_number=compability_version_,
                ),
            )
        )
        placements.append(
            (
                (coordinate[0], 2, coordinate[2]),
                Block(
                    "minecraft",
                    "redstone_wire",
                    compability_version=compability_version_,
                ),
            )
        )

    for cmd in commands:
        if cmd.delay < 0:
            raise ValueError("指令延迟不能为负数。")
        event_tick += cmd.delay
        if last_main_pos is None or cmd.delay:
            redstone_ticks = (event_tick - signal_tick) // 2
            for _ in range(redstone_ticks // 4):
                place_repeater(3)
            if remaining_ticks := redstone_ticks % 4:
                place_repeater(remaining_ticks - 1)
            signal_tick += redstone_ticks * 2
            command_tick_delay = event_tick - signal_tick
            coordinate = (pos_now[x], 1, pos_now[z])
            place_command(cmd, coordinate, command_tick_delay)
            last_main_pos = pos_now.copy()
            pos_now[extensioon_direction] += goahead
            chord_index = 1
        else:
            chord_pos = last_main_pos.copy()
            chord_pos[aside_direction] += chord_index
            place_command(
                cmd, (chord_pos[x], 1, chord_pos[z]), command_tick_delay
            )
            chord_index += 1

    if not placements:
        return [], (0, 0, 0)

    min_x = min(c[0] for c, _ in placements)
    min_y = min(c[1] for c, _ in placements)
    min_z = min(c[2] for c, _ in placements)
    shift = (-min(0, min_x), -min(0, min_y), -min(0, min_z))
    if any(shift):
        normalized = []
        for coordinate, block in placements:
            nc = tuple(coordinate[i] + shift[i] for i in range(3))
            entity = block.extra_data.get("block_entity_data")
            if entity is not None:
                entity["x"], entity["y"], entity["z"] = nc
            normalized.append((nc, block))
        placements = normalized
        pos_now = {k: pos_now[k] + shift[i] for i, k in enumerate((x, y, z))}

    end_pos = (pos_now[x], pos_now[y], pos_now[z])
    return placements, end_pos


def _struct_from_placements(placements, compability_version_) -> Structure:
    size = (
        max(c[0] for c, _ in placements) + 1,
        max(c[1] for c, _ in placements) + 1,
        max(c[2] for c, _ in placements) + 1,
    )
    struct = Structure(
        size=size,
        fill=Block("minecraft", "air", compability_version=compability_version_),
        compability_version=compability_version_,
    )
    for coordinate, block in placements:
        struct.set_block(coordinate, block)
    return struct


def commands_to_redstone_delay_structure(
    commands: List[MineCommand],
    delay_length: int,
    max_multicmd_length: int,
    base_block: str = "concrete",
    axis_: Literal["z+", "z-", "Z+", "Z-", "x+", "x-", "X+", "X-"] = "z+",
    compability_version_: int = COMPABILITY_VERSION_119,
) -> Tuple[Structure, Tuple[int, int, int], Tuple[int, int, int]]:
    """
    由指令列表生成由红石中继器延迟的直线结构（单文件，可能超长）。

    指令的 delay 是与上一音符的游戏刻差。中继器承担其中完整的红石刻，
    指令方块的 TickDelay 承担红石信号到达后剩余的奇数游戏刻。
    连续的单刻间隔会累计到后续中继器中，不会被误判为同时播放的和弦。

    delay_length 与 max_multicmd_length 为兼容既有调用而保留；结构尺寸由
    实际放置的方块计算。长链建议改用 split_commands_to_redstone_segments。
    """
    if not commands:
        struct = Structure(
            size=(1, 1, 1),
            fill=Block(
                "minecraft", "air", compability_version=compability_version_
            ),
            compability_version=compability_version_,
        )
        return struct, struct.size, (0, 0, 0)

    placements, end_pos = _build_command_chain_placements(
        commands, base_block, axis_, compability_version_
    )
    struct = _struct_from_placements(placements, compability_version_)
    return struct, struct.size, end_pos


def split_commands_to_redstone_segments(
    commands: List[MineCommand],
    max_segment_length: int = 64,
    base_block: str = "concrete",
    axis_: Literal["z+", "z-", "Z+", "Z-", "x+", "x-", "X+", "X-"] = "z+",
    compability_version_: int = COMPABILITY_VERSION_119,
) -> List[dict]:
    """
    生成直线红石链并沿传播轴切分为多段，每段可单独装入结构方块。

    切分不改变全局时序（中继器 / TickDelay 在整链上累计），各段在世界中
    按 start_offset 依次首尾相接放置即可连续播放。和弦共享主格传播轴坐标，
    故不会被切分散落。

    Returns
    ---------
    List[dict]
        每段含 name / structure / size / start_offset / length。
    """
    if max_segment_length < 1:
        raise ValueError("max_segment_length 须为正整数。")

    placements, _end = _build_command_chain_placements(
        commands, base_block, axis_, compability_version_
    )
    if not placements:
        return []

    if axis_ in ["z+", "Z+", "z-", "Z-"]:
        ext_idx, aside_idx = 2, 0
    else:
        ext_idx, aside_idx = 0, 2

    ext_coords = [c[ext_idx] for c, _ in placements]
    ext_min, ext_max = min(ext_coords), max(ext_coords)

    segments: List[dict] = []
    window_start = ext_min
    seg_index = 0
    while window_start <= ext_max:
        window_end = min(window_start + max_segment_length - 1, ext_max)
        window_placements = [
            (c, b) for c, b in placements
            if window_start <= c[ext_idx] <= window_end
        ]
        if window_placements:
            aside_coords = [c[aside_idx] for c, _ in window_placements]
            aside_extent = max(aside_coords) - min(aside_coords) + 1
            window_length = window_end - window_start + 1
            if ext_idx == 2:
                seg_size = (aside_extent, 3, window_length)
            else:
                seg_size = (window_length, 3, aside_extent)
            seg_struct = Structure(
                size=seg_size,
                fill=Block(
                    "minecraft", "air", compability_version=compability_version_
                ),
                compability_version=compability_version_,
            )
            for coord, block in window_placements:
                nc = list(coord)
                nc[ext_idx] = coord[ext_idx] - window_start
                entity = block.extra_data.get("block_entity_data")
                if entity is not None:
                    entity["x"], entity["y"], entity["z"] = tuple(nc)
                seg_struct.set_block(tuple(nc), block)
            segments.append(
                {
                    "name": f"redstone_part_{seg_index + 1:03d}",
                    "structure": seg_struct,
                    "size": seg_size,
                    "start_offset": window_start - ext_min,
                    "length": window_length,
                }
            )
        window_start = window_end + 1
        seg_index += 1

    return segments

def track_relative_displacement(track) -> Tuple[int, int, int]:
    """
    联用 SoundAtmos 与 SingleTrack，返回音轨的相对坐标位置（取整）。

    以音轨的声源距离与声像方位构建 SoundAtmos，取其 position_displacement
    (^x ^y ^z) 并四舍五入为整数方块偏移。
    """
    from Musicreater.data import SoundAtmos

    atmos = SoundAtmos(track.sound_distance, track.sound_position)
    dx, dy, dz = atmos.position_displacement
    return (int(round(dx)), int(round(dy)), int(round(dz)))


def _split_placements_windows(
    placements, ext_idx: int, aside_idx: int,
    max_segment_length: int, compability_version_: int,
) -> List[dict]:
    """沿传播轴(ext_idx)把放置切分为 <=max_segment_length 的段。"""
    ext_coords = [c[ext_idx] for c, _ in placements]
    ext_min, ext_max = min(ext_coords), max(ext_coords)
    segments: List[dict] = []
    window_start = ext_min
    seg_index = 0
    while window_start <= ext_max:
        window_end = min(window_start + max_segment_length - 1, ext_max)
        window_placements = [
            (c, b) for c, b in placements
            if window_start <= c[ext_idx] <= window_end
        ]
        if window_placements:
            aside_coords = [c[aside_idx] for c, _ in window_placements]
            aside_min = min(aside_coords)
            aside_extent = max(aside_coords) - aside_min + 1
            y_extent = max(c[1] for c, _ in window_placements) + 1
            window_length = window_end - window_start + 1
            if ext_idx == 2:
                seg_size = (aside_extent, y_extent, window_length)
            else:
                seg_size = (window_length, y_extent, aside_extent)
            seg_struct = Structure(
                size=seg_size,
                fill=Block("minecraft", "air", compability_version=compability_version_),
                compability_version=compability_version_,
            )
            for coord, block in window_placements:
                nc = list(coord)
                nc[ext_idx] = coord[ext_idx] - window_start
                nc[aside_idx] = coord[aside_idx] - aside_min
                entity = block.extra_data.get("block_entity_data")
                if entity is not None:
                    entity["x"], entity["y"], entity["z"] = tuple(nc)
                seg_struct.set_block(tuple(nc), block)
            segments.append(
                {
                    "name": f"redstone_part_{seg_index + 1:03d}",
                    "structure": seg_struct,
                    "size": seg_size,
                    "start_offset": window_start - ext_min,
                    "length": window_length,
                }
            )
        window_start = window_end + 1
        seg_index += 1
    return segments


def split_music_to_redstone_segments(
    music,
    max_segment_length: int = 64,
    base_block: str = "concrete",
    axis_: Literal["z+", "z-", "Z+", "Z-", "x+", "x-", "X+", "X-"] = "z+",
    compability_version_: int = COMPABILITY_VERSION_119,
    lane_gap: int = 1,
    start_button: bool = True,
    max_structure_width: int = 64,
) -> List[dict]:
    """
    按音轨解构为平行水平轨道（与社区红石音乐多轨排布一致），再水平切段。

    - 每个音轨独立成一条水平红石链，所有轨道在同一高度、同刻启动，
      沿侧轴并排排布，轨道间留 lane_gap 间隙避免串电。
    - 联用 SoundAtmos + SingleTrack 取相对坐标，按其水平分量从左到右排序轨道。
    - 轨道宽度由该轨和弦侧向跨度决定，累加排布保证互不重叠；
      总侧轴跨度受结构方块水平上限(max_structure_width)约束。
    - 沿传播轴切分为 <=max_segment_length(<=64) 的段，段内包含全部轨道。

    Returns: List[dict] 每段含 name/structure/size/start_offset/length。
    """
    from Musicreater import SingleMusic
    from Musicreater.builtin_plugins.to_commands import (
        NoteDataConvert2CommandPlugin,
    )

    if max_segment_length < 1 or max_segment_length > 64:
        raise ValueError("max_segment_length 须在 1~64 之间。")

    if axis_ in ["z+", "Z+", "z-", "Z-"]:
        ext_idx, aside_idx = 2, 0
    else:
        ext_idx, aside_idx = 0, 2

    lanes = []
    for track in music.music_tracks:
        if not track.is_enabled or track.note_amount == 0:
            continue
        commands, _d, _m = NoteDataConvert2CommandPlugin.to_command_list_in_delay(
            SingleMusic.from_track_list([track]),
        )
        placements, _end = _build_command_chain_placements(
            commands, base_block, axis_, compability_version_
        )
        if not placements:
            continue
        dx, _dy, _dz = track_relative_displacement(track)
        side_extent = max(c[aside_idx] for c, _ in placements) + 1
        lanes.append((dx, side_extent, placements))

    if not lanes:
        return []

    # 按相对水平坐标排序，累加轨道宽度+间隙，保证平行且不串电。
    lanes.sort(key=lambda item: item[0])
    all_placements: List[Tuple[Tuple[int, int, int], Block]] = []
    aside_cursor = 0
    for _dx, side_extent, placements in lanes:
        for coord, block in placements:
            nc = list(coord)
            nc[aside_idx] += aside_cursor
            entity = block.extra_data.get("block_entity_data")
            if entity is not None:
                entity["x"], entity["y"], entity["z"] = tuple(nc)
            all_placements.append((tuple(nc), block))
        aside_cursor += side_extent + lane_gap

    width = max(c[aside_idx] for c, _ in all_placements) + 1

    if start_button:
        # 启动母线：传播轴 -1 处横跨全部轨道的 基底(y1)+红石粉(y2)，
        # 与每轨首格红石粉相邻；末端加 基底+按钮 作为总启动开关。
        def at(ext_v, aside_v, y_v):
            c = [0, 0, 0]
            c[ext_idx] = ext_v
            c[aside_idx] = aside_v
            c[1] = y_v
            return tuple(c)

        for a in range(width):
            all_placements.append(
                (at(-1, a, 1), Block("minecraft", base_block, compability_version=compability_version_))
            )
            all_placements.append(
                (at(-1, a, 2), Block("minecraft", "redstone_wire", compability_version=compability_version_))
            )
        all_placements.append(
            (at(-1, width, 1), Block("minecraft", base_block, compability_version=compability_version_))
        )
        all_placements.append(
            (
                at(-1, width, 2),
                Block(
                    "minecraft",
                    "stone_button",
                    {"attachment": "standing", "facing_direction": 1, "button_pressed_bit": False},
                    compability_version=compability_version_,
                ),
            )
        )
        width += 1

    if width > max_structure_width:
        raise ValueError(
            f"平行轨道总宽 {width} 超出结构方块水平上限 {max_structure_width}。"
        )

    return _split_placements_windows(
        all_placements, ext_idx, aside_idx, max_segment_length, compability_version_
    )