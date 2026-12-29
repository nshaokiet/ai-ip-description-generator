# VIH IP Platform · SHTT Hub (V7.2.1)

Bản demo giao diện thống nhất offline cho **IP PLATFORM (VIH × VNU-HCM)** gồm hai phân hệ trên thanh điều hướng trên cùng:
- **Quản lý SHTT (V7.2.1):** Gồm đủ 5 phân hệ nghiệp vụ dùng chung dữ liệu (**Tổng quan · Tài sản trí tuệ · Đơn đăng ký · Đơn tồn đọng · Văn bằng**), 8 quy trình xử lý hồ sơ (`SC`, `GPHI`, `KDCN`, `NH`, `QTG`, `GCT`, `PCT`, `NN`), kiểm soát trình tự thời gian & đồng bộ đơn–văn bằng, đối chiếu 113 tập mã, bảng Xem nhanh + trang Hồ sơ chi tiết, xuất Excel (`.xlsx`) / CSV / in báo cáo PDF, nhập lô từ Excel và sao lưu/khôi phục JSON.
- **AI IP Generator (Mock Preview):** Kết nối trực tiếp danh mục hồ sơ Sáng chế / Giải pháp hữu ích từ Quản lý SHTT để xem thử cấu trúc 3 đầu ra mô phỏng (**Patent Draft · Annotated Draft · Analysis Report**) ở chế độ cục bộ (**Claims OFF · Provider NOT_RUN · USD 0**).

Mở trực tiếp [index.html](index.html) bằng Chrome hoặc Edge (chạy hoàn toàn offline, không tải CDN hay API ngoài).

> Lưu ý: Toàn bộ dữ liệu là **dữ liệu mẫu giả lập cục bộ** (`localStorage` + `IndexedDB`). Không nhập dữ liệu SHTT thật hoặc tài liệu mật. AI chưa kích hoạt.

## Phím tắt nhanh
- `N`: Mở nhanh biểu mẫu tạo hồ sơ mới theo phân hệ hiện tại.
- `Ctrl + K` / `⌘K`: Tìm kiếm nhanh hồ sơ toàn hệ thống.
- `Esc`: Đóng Notification Popover, ngăn Xem nhanh hoặc biểu mẫu.

## Lịch sử phiên bản chính trên nhánh này
- **V7.2.1 (hiện tại)** — Khi lọc Việc cần ưu tiên, chỉ danh sách việc và số đếm thay đổi. Các phần khác trên Tổng quan giữ nguyên vị trí.
- **V7.2:** Nâng cấp hoàn thiện từ V5 → V6 → V7.2: Tổng quan Command Center (4 thẻ KPI Bento, khối Hồ sơ đang nghẽn nền Navy, biểu đồ 7 giai đoạn tách đích bấm), Sidebar trắng tối giản kèm thẻ hồ sơ người dùng & huy hiệu tồn đọng hổ phách, Notification Popover nổi ngay dưới chuông (4 tab lọc, thẻ ưu tiên, chấm chưa đọc), hệ màu tương phản AA+, cột Chuyên viên / Người phụ trách 1 dòng đầy đủ trên desktop, đầy đủ 8 quy trình SHTT và liên kết AI IP Generator mô phỏng.
- **V5 (`7419554`):** Prototype khung giao diện V5 (giữ nguyên trong lịch sử Git).
- **V2 (`ab1eaaf`):** Prototype đơn tệp V2 (giữ nguyên trong lịch sử Git).
