import os
import subprocess
import tkinter as tk
from tkinter import messagebox, filedialog
import threading
import random

selected_folder = ""

TRANS_DURATION = 0.6
TRANSITION = "dissolve"

# ✅ TỐI ƯU HOÁ: Cache thông tin ffprobe để không phải gọi subprocess nhiều lần cho cùng 1 file
probe_cache = {}

def get_file_info(file_path):
    if file_path in probe_cache:
        return probe_cache[file_path]
    
    duration = 0.0
    has_audio = False
    try:
        cmd = [
            "ffprobe", "-v", "quiet",
            "-print_format", "json",
            "-show_format", "-show_streams",
            file_path
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        import json
        data = json.loads(result.stdout)
        if "format" in data and "duration" in data["format"]:
            duration = float(data["format"]["duration"])
        if "streams" in data:
            for s in data["streams"]:
                if s.get("codec_type") == "audio":
                    has_audio = True
                    break
    except Exception:
        pass
    
    probe_cache[file_path] = (duration, has_audio)
    return duration, has_audio

def get_video_duration(file_path):
    duration, _ = get_file_info(file_path)
    return duration

def check_audio(file_path):
    _, has_audio = get_file_info(file_path)
    return has_audio

def choose_folder():
    global selected_folder
    folder = filedialog.askdirectory()
    if folder:
        selected_folder = folder
        folder_label.config(text=folder)

def get_encoder_args():
    # 1. Thử NVIDIA NVENC (VGA rời NVIDIA - Xuất video siêu tốc trên Card màn hình)
    try:
        res = subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "nullsrc=s=640x360:d=0.1", "-c:v", "h264_nvenc", "-f", "null", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )
        if res.returncode == 0:
            return ["-c:v", "h264_nvenc", "-preset", "p1", "-rc", "vbr", "-cq", "19", "-b:v", "35M", "-maxrate", "50M", "-bufsize", "100M"]
    except Exception:
        pass

    # 2. Thử Intel QSV (VGA Intel)
    try:
        res = subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "nullsrc=s=640x360:d=0.1", "-c:v", "h264_qsv", "-f", "null", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )
        if res.returncode == 0:
            return ["-c:v", "h264_qsv", "-preset", "veryfast", "-global_quality", "20", "-b:v", "35M"]
    except Exception:
        pass

    # 3. Fallback sang CPU ultrafast
    return ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-maxrate", "50M", "-bufsize", "100M"]

def merge_videos_thread():
    threading.Thread(target=run_merge_process, daemon=True).start()

def process_video_group(index_and_group):
    index, group = index_and_group
    global selected_folder
    OUTPUT_FOLDER = os.path.join(selected_folder, "fashion_reel_output")
    encoder_flags = get_encoder_args()

    input_cmd = []
    filter_complex = ""

    for i, video in enumerate(group):
        path = os.path.join(selected_folder, video)
        input_cmd.extend(["-i", path])

        # ✅ SIÊU TỐC ĐỘ X4: Chạy zoompan trên bề mặt 1080x1920 thay vì 4K trực tiếp (giảm 75% tải tính toán frame)
        # sau đó scale lên 2160x3840 4K siêu mượt.
        filter_complex += (
            f"[{i}:v]"
            f"scale=1080:1920:force_original_aspect_ratio=increase:flags=fast_bilinear,"
            f"crop=1080:1920,"
            f"setsar=1,"
            f"fps=60,"
            f"eq=contrast=1.06:saturation=1.10:brightness=0.01,"
            f"zoompan=z='min(zoom+0.0008,1.05)':d=1:s=1080x1920:fps=60,"
            f"scale=2160:3840:flags=fast_bilinear,"
            f"format=yuv420p,setpts=PTS-STARTPTS"
            f"[v{i}];"
        )

        # ✅ FIX LỖI AUDIO: Nếu không có audio, tạo audio im lặng (anullsrc)
        duration, has_audio_stream = get_file_info(path)
        if has_audio_stream:
            filter_complex += (
                f"[{i}:a]"
                f"aformat=sample_rates=44100:channel_layouts=stereo,"
                f"asetpts=PTS-STARTPTS"
                f"[a{i}];"
            )
        else:
            filter_complex += (
                f"anullsrc=r=44100:cl=stereo,atrim=duration={duration},"
                f"asetpts=PTS-STARTPTS[a{i}];"
            )

    current_v = "[v0]"
    current_a = "[a0]"
    accumulated_duration = 0

    for i in range(len(group) - 1):
        d = get_video_duration(os.path.join(selected_folder, group[i]))
        offset = accumulated_duration + d - TRANS_DURATION

        filter_complex += (
            f"{current_v}[v{i+1}]"
            f"xfade=transition={TRANSITION}:duration={TRANS_DURATION}:offset={offset}"
            f"[tmpv{i}];"
        )

        filter_complex += (
            f"{current_a}[a{i+1}]"
            f"acrossfade=d={TRANS_DURATION}"
            f"[tmpa{i}];"
        )

        current_v = f"[tmpv{i}]"
        current_a = f"[tmpa{i}]"
        accumulated_duration += (d - TRANS_DURATION)

    output_path = os.path.join(
        OUTPUT_FOLDER,
        f"{index+1}.mp4"
    )

    # ✅ TỐI ƯU CỰC ĐẠI TỐC ĐỘ GPU & CPU
    cmd = [
        "ffmpeg", "-y",
        "-threads", "0",
        *input_cmd,
        "-filter_complex", filter_complex,
        "-map", current_v,
        "-map", current_a,
        *encoder_flags,
        "-r", "60",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        "-c:a", "aac",
        "-b:a", "320k",
        output_path
    ]

    subprocess.run(cmd)

def run_merge_process():
    global selected_folder
    try:
        if not selected_folder:
            messagebox.showerror("Lỗi", "Vui lòng chọn thư mục")
            return

        num_per_output = int(entry_number.get())
        OUTPUT_FOLDER = os.path.join(selected_folder, "fashion_reel_output")
        os.makedirs(OUTPUT_FOLDER, exist_ok=True)

        videos = [f for f in os.listdir(selected_folder)
                  if f.lower().endswith((".mp4", ".mov", ".mkv", ".avi"))]

        if not videos:
            messagebox.showerror("Lỗi", "Không tìm thấy video")
            return

        videos.sort(key=lambda x: os.path.getmtime(os.path.join(selected_folder, x)))
        groups = [videos[i:i + num_per_output] for i in range(0, len(videos), num_per_output)]

        # ✅ TỐI ƯU SONG SONG: Xuất song song các file bằng ThreadPoolExecutor
        from concurrent.futures import ThreadPoolExecutor
        max_workers = min(2, len(groups))
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            list(executor.map(process_video_group, enumerate(groups)))

        messagebox.showinfo("Thành công", f"Đã xuất xong toàn bộ tại:\n{OUTPUT_FOLDER}")

    except Exception as e:
        messagebox.showerror("Lỗi", str(e))


# ===== GIAO DIỆN =====
root = tk.Tk()
root.title("Fashion Reel - 4K Ultra Sharp Pro")
root.geometry("480x400")

tk.Label(root, text="FASHION REEL 4K ULTRA SHARP",
         font=("Arial", 13, "bold"),
         fg="#2c3e50").pack(pady=20)

tk.Button(root,
          text="📂 Chọn thư mục video",
          command=choose_folder,
          width=22).pack()

folder_label = tk.Label(root,
                        text="Chưa chọn thư mục",
                        wraplength=420,
                        fg="grey")
folder_label.pack(pady=5)

tk.Label(root, text="Số clip mỗi video:").pack()
entry_number = tk.Entry(root, justify='center')
entry_number.insert(0, "3")
entry_number.pack(pady=5)

tk.Label(root,
         text="Style: 4K Ultra + Zoom 60fps + Siêu sắc nét",
         font=("Arial", 9, "italic"),
         fg="#e67e22").pack(pady=10)

tk.Button(root,
          text="▶ XUẤT VIDEO 4K",
          command=merge_videos_thread,
          bg="#c0392b",
          fg="white",
          height=2,
          width=26,
          font=("Arial", 10, "bold")).pack(pady=20)

root.mainloop()