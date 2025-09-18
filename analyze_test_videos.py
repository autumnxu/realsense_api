"""
分析 Test 目录下的 RGB 视频：统计每个视频的帧数与时长，并输出汇总。

目录结构约定：
- static/videoStreams/Test/
  - test_0/ ... test_n/
    - 各 6 个视频，包含 3 路 RGB 与 3 路 Depth（本脚本仅处理 RGB_*）

输出：
- 每个 test_n/ 下生成 record.txt，记录该目录内所有 RGB_* 视频的帧数与时长
- 在 Test 根目录生成 summary.txt，统计所有 test_n 的三视角帧数差的平均值
"""

import os
import re
import cv2
from typing import Dict, List, Tuple


def list_test_directories(root_directory: str) -> List[str]:
    """列出 Test 根目录下的所有 test_* 子目录，按名称排序。"""
    if not os.path.isdir(root_directory):
        return []
    subdirectories = [
        os.path.join(root_directory, name)
        for name in os.listdir(root_directory)
        if os.path.isdir(os.path.join(root_directory, name)) and name.startswith("test_")
    ]
    subdirectories.sort()
    return subdirectories


def is_rgb_video_file(filename: str) -> bool:
    """判断是否为 RGB 视频文件。"""
    lowercase_name = filename.lower()
    return lowercase_name.endswith(".mp4") and ("rgb_" in lowercase_name)


def extract_camera_serial_from_filename(filename: str) -> str:
    """从文件名中提取相机序列号，匹配 RGB_<sn>_timestamp.mp4 格式。"""
    match = re.search(r"rgb_([0-9]+)_", filename.lower())
    if match:
        return match.group(1)
    return "unknown"


def analyze_video_file(video_path: str) -> Tuple[int, float, float, int, int]:
    """分析单个视频文件，返回 (frame_count, fps, duration_seconds, width, height)。

    优先逐帧计数确保准确性；若无法读取帧率则使用 30 作为默认帧率。
    """
    video_capture = cv2.VideoCapture(video_path)
    if not video_capture.isOpened():
        return 0, 0.0, 0.0, 0, 0

    reported_fps = float(video_capture.get(cv2.CAP_PROP_FPS) or 0.0)
    frame_width = int(video_capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    frame_height = int(video_capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

    frame_count = 0
    while True:
        success, _ = video_capture.read()
        if not success:
            break
        frame_count += 1

    video_capture.release()

    fps_for_duration = reported_fps if reported_fps and reported_fps > 0.0 else 30.0
    duration_seconds = frame_count / fps_for_duration if fps_for_duration > 0 else 0.0
    return frame_count, reported_fps, duration_seconds, frame_width, frame_height


def write_record_file(test_directory: str, records: List[Dict]) -> None:
    """将单个 test_n 的分析结果写入 record.txt。"""
    output_path = os.path.join(test_directory, "record.txt")
    lines: List[str] = []
    lines.append("RGB 视频统计\n")
    for record in records:
        lines.append(f"文件名: {record['filename']}")
        lines.append(
            f"相机SN: {record['camera_sn']} | 帧数: {record['frames']} | FPS(报告): {record['fps']:.3f}"
        )
        lines.append(
            f"分辨率: {record['width']}x{record['height']} | 时长: {record['duration_seconds']:.2f}s\n"
        )

    with open(output_path, "w", encoding="utf-8") as file:
        file.write("\n".join(lines))


def write_summary_file(
    test_root_directory: str,
    per_test_counts: Dict[str, Dict[str, int]],
) -> None:
    """在 Test 根目录写入 summary.txt，统计三视角帧数差的平均值。"""
    summary_output = os.path.join(test_root_directory, "summary.txt")

    all_tests = sorted(per_test_counts.keys())
    lines: List[str] = []
    lines.append("三视角帧数差值统计\n")

    per_test_average_differences: List[float] = []

    for test_name in all_tests:
        camera_to_frames = per_test_counts[test_name]
        camera_serials = sorted(camera_to_frames.keys())
        if len(camera_serials) < 3:
            lines.append(f"{test_name}: 视角不足 3 个，跳过差值统计\n")
            continue

        counts = [camera_to_frames[sn] for sn in camera_serials[:3]]
        diff_ab = abs(counts[0] - counts[1])
        diff_ac = abs(counts[0] - counts[2])
        diff_bc = abs(counts[1] - counts[2])
        average_diff = (diff_ab + diff_ac + diff_bc) / 3.0
        per_test_average_differences.append(average_diff)

        lines.append(
            f"{test_name}: SN={camera_serials[:3]} | 帧数={counts} | 差值: AB={diff_ab}, AC={diff_ac}, BC={diff_bc}, 平均={average_diff:.2f}"
        )

    if per_test_average_differences:
        overall_average = sum(per_test_average_differences) / len(per_test_average_differences)
        lines.append("\n总体结果")
        lines.append(f"测试组数: {len(per_test_average_differences)}")
        lines.append(f"三视角帧数差值的总体平均: {overall_average:.2f}")
    else:
        lines.append("\n未获得有效的三视角差值统计。")

    with open(summary_output, "w", encoding="utf-8") as file:
        file.write("\n".join(lines))


def analyze_test_root(test_root_directory: str) -> None:
    """遍历 Test 根目录，分析每个 test_n 的 RGB 视频并输出统计与汇总。"""
    test_directories = list_test_directories(test_root_directory)
    per_test_counts: Dict[str, Dict[str, int]] = {}

    for test_directory in test_directories:
        file_names = [
            name for name in os.listdir(test_directory) if is_rgb_video_file(name)
        ]
        file_names.sort()

        records: List[Dict] = []
        camera_to_frames: Dict[str, int] = {}

        for file_name in file_names:
            file_path = os.path.join(test_directory, file_name)
            frames, fps, duration_seconds, width, height = analyze_video_file(file_path)
            camera_sn = extract_camera_serial_from_filename(file_name)
            records.append(
                {
                    "filename": file_name,
                    "camera_sn": camera_sn,
                    "frames": frames,
                    "fps": fps,
                    "duration_seconds": duration_seconds,
                    "width": width,
                    "height": height,
                }
            )
            if camera_sn not in camera_to_frames:
                camera_to_frames[camera_sn] = frames
            else:
                camera_to_frames[camera_sn] += frames

        write_record_file(test_directory, records)
        per_test_counts[os.path.basename(test_directory)] = camera_to_frames

    write_summary_file(test_root_directory, per_test_counts)


def main() -> None:
    script_directory = os.path.dirname(os.path.abspath(__file__))
    test_root_directory = os.path.join(
        script_directory, "static", "videoStreams", "Test"
    )
    analyze_test_root(test_root_directory)


if __name__ == "__main__":
    main()


