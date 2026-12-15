# Video Merge Transition

Tool GUI (Tkinter) gộp nhiều clip ngắn thành video dọc 4K 60fps với hiệu ứng chuyển cảnh mượt (dissolve + crossfade audio) — kiểu fashion reel cho TikTok/Reels/Shorts.

## Yêu cầu

- Python 3.8+ (chỉ dùng thư viện chuẩn: `tkinter`, `subprocess`, `threading`, `concurrent.futures`)
- `ffmpeg` và `ffprobe` trong `PATH` ([tải tại đây](https://ffmpeg.org/download.html))

## Cách dùng

```bash
python video_merge_transition_pro.py
```

1. Bấm **Chọn thư mục video** — thư mục chứa các clip `.mp4 .mov .mkv .avi`.
2. Nhập **số clip mỗi video** (mặc định 3).
3. Bấm **XUẤT VIDEO 4K**. Kết quả nằm trong `<thư mục>/fashion_reel_output/`, đánh số `1.mp4`, `2.mp4`, ...

## Kỹ thuật

- **Đầu ra:** 2160×3840 (4K dọc), 60 fps, H.264, AAC 320k, `+faststart`.
- **Xử lý:** mỗi clip được scale/crop về 1080×1920, tăng nhẹ contrast/saturation, zoompan chậm (Ken Burns), rồi scale lên 4K.
- **Chuyển cảnh:** `xfade` (dissolve) 0.6s cho hình, `acrossfade` cho tiếng; clip không có audio được bù bằng `anullsrc`.
- **Tăng tốc:** encoder tự dò phần cứng theo thứ tự NVENC (NVIDIA) → QSV (Intel) → CPU `libx264 ultrafast`. Các nhóm clip xuất song song tối đa 2 luồng.
- **Cache:** thông tin ffprobe của mỗi file chỉ đọc một lần.
