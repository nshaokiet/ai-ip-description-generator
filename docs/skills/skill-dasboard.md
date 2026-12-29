# Dashboard | Thiết kế chỉ số và trực quan hóa dữ liệu

Dùng khi xây dựng trang Tổng quan, biểu đồ, phân tích theo kỳ, cảnh báo và báo cáo. Người quản lý cần biết quy mô danh mục, điểm nghẽn và việc cần ưu tiên trong 30 giây đầu. Mọi số liệu phải truy được về tập hồ sơ gốc.

## Kho mã nguồn nên tham khảo

| Kho mã nguồn | Nội dung nên xem | Cách áp dụng cho dashboard VIH |
|---|---|---|
| [Tabler](https://github.com/tabler/tabler) | Các trang tổng quan, thẻ thống kê và bảng tóm tắt | Xếp bốn số chính trên một hàng cân đối, giữ khoảng trống cho phân tích bên dưới. |
| [CoreUI Bootstrap Admin](https://github.com/coreui/coreui-free-bootstrap-admin-template) | Bố cục vùng thống kê và nội dung chi tiết | Thử tỷ lệ giữa khối cảnh báo và khối phân bố giai đoạn trên laptop. |
| [Ant Design Pro](https://github.com/ant-design/ant-design-pro) | Mẫu quản trị nghiệp vụ và trang phân tích | Tách chỉ số hiện tại, kết quả theo kỳ và danh sách cần theo dõi. |
| [Grafana](https://github.com/grafana/grafana) | Dashboard, panel, biến lọc và khoảng thời gian | Hiển thị phạm vi thời gian và đơn vị đang lọc, phân biệt thiếu dữ liệu với giá trị 0. |
| [Metabase](https://github.com/metabase/metabase) | Bộ lọc dashboard và thao tác đi từ số tổng tới chi tiết | Bấm nhóm chuyên viên để mở đúng danh sách mã hồ sơ của nhóm. |
| [Apache ECharts](https://github.com/apache/echarts) | Biểu đồ thanh xếp chồng, đường và sự kiện chọn dữ liệu | Hiện số đơn đúng hạn và nghẽn theo giai đoạn. Dùng khóa nhóm khi người xem bấm vào thanh. |
| [Recharts](https://github.com/recharts/recharts) | Biểu đồ ghép từ thành phần React, trục và nhãn | Tham khảo cách trình bày xu hướng theo tháng khi ứng dụng đã dùng React. |
| [TanStack Table](https://github.com/TanStack/table) | Lọc, nhóm, sắp xếp và phân trang dữ liệu | Đối chiếu tập mã sau khi mở biểu đồ với toàn bộ kết quả qua các trang. |

Các dự án lớn như Grafana và Metabase cung cấp ví dụ để nghiên cứu hành vi. Bản demo offline vẫn dùng dữ liệu cục bộ. Chỉ thêm phụ thuộc khi có nhu cầu cụ thể và đã kiểm tra giấy phép, kích thước cùng khả năng chạy offline.

## 1. Chốt định nghĩa trước khi vẽ

Mỗi chỉ số phải có tên, đối tượng đếm, khóa duy nhất, điều kiện, mốc thời gian, phạm vi quyền và danh sách đích. Áp quyền trước khi tính. Bảng dưới là ví dụ theo nghiệp vụ SHTT.

| Chỉ số | Quy tắc | Danh sách đích |
|---|---|---|
| Tài sản | Đếm mã tài sản duy nhất, kể cả tài sản chưa có đơn. | Tài sản trí tuệ |
| Đơn mở | Đếm mã đơn đang chờ hoặc cần xử lý. | Đơn đăng ký, lọc đơn mở |
| Hồ sơ nghẽn | Đếm một lần cho mỗi đơn mở thỏa ít nhất một điều kiện nghẽn. | Hồ sơ nghẽn theo bên giữ |
| Văn bằng còn hiệu lực | Đếm khóa văn bằng đủ căn cứ cấp và còn hiệu lực, gồm bằng lịch sử hợp lệ. | Văn bằng theo hiệu lực |
| Đơn tồn đọng | Đếm đơn có dấu tồn đọng, có thể đồng thời bị nghẽn. | Đơn tồn đọng |
| Việc sắp đến hạn | Đếm từng việc còn mở theo ngày. Một đơn có thể có nhiều việc. | Danh sách công việc kèm hạn và người phụ trách |

Không cộng số tài sản, số đơn và số bằng thành một tổng. Không cộng đơn nghẽn với đơn tồn đọng vì có thể giao nhau.

## 2. Sắp xếp theo câu hỏi quản lý

1. **Quy mô hiện tại.** Trên cùng ghi ngày chốt, bộ lọc và bốn số chính về tài sản, đơn mở, văn bằng hiệu lực và tồn đọng.
2. **Điểm nghẽn.** Hiện tổng đơn nghẽn và hai phía “Cần xử lý” và “Đang chờ cơ quan”. Bên cạnh là biểu đồ thanh ngang theo giai đoạn, ghi số trực tiếp. Thử tại 1366×768 và 1280×720, mức 100%, chưa cuộn và chưa rê chuột.
3. **Việc ưu tiên.** Tách quá hạn, hôm nay và 30 ngày tiếp theo. Sắp xếp theo hạn và nêu người phụ trách.
4. **Kết quả và báo cáo.** Đặt bên dưới các chỉ tiêu năm, so sánh tháng hoặc quý, cơ cấu theo đơn vị, chuyên viên và xuất dữ liệu. Ghi kỳ báo cáo trên chính tài liệu xuất.

## 3. Chọn biểu đồ theo dữ liệu

| Câu hỏi | Gợi ý | Điều cần tránh |
|---|---|---|
| Đơn ở giai đoạn nào? | Thanh ngang xếp chồng hai phần chưa nghẽn và nghẽn. Ghi tổng cuối thanh. | Xếp chồng tổng đơn với phần nghẽn, gây đếm hai lần. |
| Đơn vị nào có nhiều hồ sơ? | Thanh ngang xếp giảm dần, trục bắt đầu ở 0. | Cắt nhãn dài khiến các đơn vị trông giống nhau. |
| Số đơn nộp thay đổi thế nào? | Cột theo tháng hoặc đường theo chuỗi thời gian. Dùng ngày nộp. | Lấy ngày cập nhật gần nhất thay ngày nghiệp vụ. |
| Đã đạt chỉ tiêu chưa? | Thanh tiến độ kèm số thực hiện và mục tiêu được duyệt. | Tự đặt chỉ tiêu, chia cho 0 hoặc che phần vượt chỉ tiêu. |

Phân biệt “đã phân loại / tổng đơn tồn” và “đã xử lý xong trong năm / chỉ tiêu năm”. Thiếu chỉ tiêu thì hiện số tuyệt đối và trạng thái chưa có chỉ tiêu. Khi kỳ trước bằng 0, chỉ báo chênh lệch tuyệt đối. Dữ liệu thiếu hiển thị riêng với kỳ có số 0 thực sự.

## 4. Kiểm thử tính nhất quán

- Ánh xạ từng bước theo ý nghĩa và phiên bản quy trình. Mỗi đơn mở vào đúng một nhóm, có nhóm chưa rõ bước. Tổng nhóm bằng số đơn mở. Tổng phần nghẽn bằng tổng nghẽn theo bên giữ.
- Dùng mã chuyên viên, đơn vị và giai đoạn để lọc. Thử hai chuyên viên trùng tên. Bấm từng nhóm, kể cả nhóm 0. Giữ đúng bộ lọc, quyền, phạm vi và ngày chốt.
- Với từng điểm bấm, tính tập mã kỳ vọng độc lập từ dữ liệu gốc. Thu tập mã thực tế qua mọi trang. Ghi mã thiếu, mã thừa và các dòng trùng. Hai tập cùng số phần tử vẫn có thể chứa hồ sơ khác nhau.
- Thử bộ mẫu một tài sản có bốn đơn gồm hai đơn mở, một đã cấp và một đã dừng. Một trong hai đơn mở có hai hạn trễ. Kết quả cần thấy là một tài sản, hai đơn mở, một đơn nghẽn, hai việc trễ và một bằng nếu còn hiệu lực.
- Chuyển bên giữ của đơn nghẽn. Tổng nghẽn không đổi, hai nhóm đổi tương ứng. Kiểm tra sau tải lại và sau khi xuất báo cáo.
- Bàn giao ảnh vùng nhìn thực tế, bảng đối chiếu chỉ số và tập mã, kỳ dữ liệu, tình huống biên, các sai lệch còn mở. Không đưa hồ sơ thật vào ảnh minh họa công khai.
