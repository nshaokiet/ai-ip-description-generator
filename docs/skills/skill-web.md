# UX/UI website | Thiết kế và kiểm tra trải nghiệm người dùng

Dùng khi thiết kế trang, điều hướng, biểu mẫu, tìm kiếm, xem nhanh, hồ sơ chi tiết hoặc tương tác trên điện thoại. Mục tiêu là giúp người dùng hoàn thành công việc với ít bước, hiểu rõ kết quả và có thể sửa sai.

## Chọn nguồn tham khảo theo vấn đề

Mỗi hàng là một hướng nghiên cứu. Chọn một nguồn chính và tối đa vài nguồn bổ trợ phù hợp với mã hiện có. Các gợi ý áp dụng bên dưới dành cho dự án VIH.

| Kho mã nguồn | Xem gì | Áp dụng tại VIH |
|---|---|---|
| [USWDS](https://github.com/uswds/uswds) | Header, navigation, form controls, validation | Đặt nhãn rõ nghĩa, nhóm các trường liên quan và dẫn người dùng về ô lỗi đầu tiên. |
| [shadcn/ui](https://github.com/shadcn-ui/ui) | Sheet, Dialog, Command, Combobox | Xem nhanh bên phải, tìm tài sản hiện có và xác nhận thao tác quan trọng. |
| [Radix Primitives](https://github.com/radix-ui/primitives) | Dialog, Popover, Dropdown Menu | Kiểm tra thứ tự Tab, Escape, vị trí con trỏ và hành vi khi đóng lớp nổi. |
| [Adobe React Spectrum](https://github.com/adobe/react-spectrum) | React Aria, lựa chọn, nhập ngày, bàn phím | Cho phép tìm và chọn người phụ trách bằng phím, đọc được ngày tháng tiếng Việt. |
| [Primer React](https://github.com/primer/react) | ActionMenu, Button, FormControl | Giữ hành động chính dễ tìm, gom thao tác ít dùng và tách thao tác có nguy cơ mất dữ liệu. |
| [Tailwind CSS](https://github.com/tailwindlabs/tailwindcss) | Thang khoảng cách, kích thước chữ, bố cục thích ứng | Chuẩn hóa biến CSS dùng chung, giảm các giá trị rời rạc trong từng trang. |
| [Lucide](https://github.com/lucide-icons/lucide) | Bộ biểu tượng SVG | Thống nhất nét và kích thước icon. Giữ nhãn chữ cho hành động dễ nhầm. |
| [Storybook](https://github.com/storybookjs/storybook) | Trạng thái thành phần và thử tương tác riêng lẻ | Dựng mẫu có tên dài, thiếu dữ liệu, đang lưu, lưu lỗi và chỉ đọc. |

## Quy trình thực hiện

1. **Xác định tác vụ.** Viết một câu mô tả người dùng, điểm bắt đầu và kết quả. Ghi số lần bấm, số ô phải gõ và các bước dễ nhầm trước khi đổi.
2. **Vẽ luồng ngắn nhất.** Xác định trang đích, thao tác chính, cách quay lại và dữ liệu phải giữ. Dùng trang riêng khi cần đọc nhiều thông tin hoặc chỉnh sửa nhiều bước.
3. **Kiểm tra thành phần đã có.** Tái sử dụng logo, font, màu, nút và biểu mẫu VIH. Ghi lý do nếu cần thay mẫu tương tác. Kiểm tra giấy phép của phiên bản nguồn trước khi dùng mã hoặc tài sản.
4. **Dựng đủ trạng thái.** Bao gồm đang tải, có dữ liệu, chưa có dữ liệu, tìm không thấy, thiếu quyền, lỗi và thử lại. Khi dữ liệu chưa lưu, cảnh báo trước khi rời trang.
5. **Đo lại trên cùng kịch bản.** So sánh thao tác trước và sau. Tách thời gian phản hồi máy khỏi thời gian người dùng đọc và nhập.

## Quy ước giao diện

- Giữ một điểm vào chung. Tên mục chỉ nội dung, tên nút dùng động từ cụ thể như “Thêm đơn”, “Lưu và thêm tiếp”, “Mở hồ sơ”.
- Ưu tiên thang khoảng cách 4, 8, 12, 16, 24, 32 px khi phù hợp với giao diện hiện có. Chọn cỡ chữ theo nội dung thực tế. Thử dấu tiếng Việt, tên trường dài và chuỗi mã không có khoảng trắng.
- Giữ nhãn bên ngoài ô nhập. Đánh dấu trường bắt buộc theo bước hiện tại. Thông báo lỗi ở đúng trường, nói rõ cách sửa và giữ nguyên các giá trị hợp lệ.
- Khi mở bảng xem nhanh, chuyển tiêu điểm vào bảng. Khi đóng, trả tiêu điểm về dòng ban đầu. Đi từ bảng sang trang chi tiết rồi quay lại phải giữ bộ lọc, trang và vị trí cuộn.
- Khi màn hình hẹp, ưu tiên tên, trạng thái và hành động chính. Có thể chuyển thành thẻ hoặc cuộn trong vùng bảng. Kiểm tra cột ghim không che giá trị khác ở cả hai đầu vùng cuộn.
- Hỗ trợ bàn phím, tiêu điểm dễ thấy, nhãn cho nút chỉ có icon, phản hồi bằng chữ bên cạnh màu và tùy chọn giảm chuyển động. Tránh hiệu ứng trì hoãn thao tác.

## Kịch bản mẫu | Tạo hai đơn liên tiếp

Mở một tài sản có sẵn → Thêm đơn → nhập thông tin đơn thứ nhất → Lưu và thêm tiếp → kiểm tra biểu mẫu mới → lưu đơn thứ hai → quay lại hồ sơ.

| Điểm kiểm tra | Kết quả cần có |
|---|---|
| Tìm tài sản | Tìm được bằng mã hoặc tên, không phải gõ lại chủ sở hữu và tác giả. |
| Thiếu trường bắt buộc | Con trỏ tới ô lỗi, có hướng dẫn sửa và không mất nội dung đã nhập. |
| Lưu thành công | Thông báo đúng mã vừa tạo. Bấm lặp không tạo thêm bản ghi. |
| Thêm tiếp | Chỉ giữ ngữ cảnh tài sản được chọn rõ ràng. Không mang theo ngày, số đơn, hạn, ghi chú hoặc tệp cũ. |
| Quay lại | Hai đơn mở được độc lập, tìm kiếm và điều hướng hoạt động như trước. |

## Bằng chứng bàn giao

- Chụp cùng một tác vụ trước và sau ở laptop, máy tính bảng và điện thoại. Thử phóng 125% và 150%.
- Thử chuột, bàn phím và chạm mô phỏng. Ghi rõ thiết bị nào chưa thử thực tế.
- Báo số lần bấm, ô nhập lại, lỗi còn gặp và đường dẫn ảnh. Không nhận đã đạt toàn bộ tiêu chuẩn tiếp cận chỉ từ kiểm tra tự động.
- Với bản HTML offline, giữ tài nguyên cục bộ và kiểm tra khi tắt mạng. Các repo trên là nguồn tham khảo, không phải danh sách thư viện bắt buộc cài.
