# Báo cáo thiết kế Lab 02: Mini-DHT với RPC và Chord

**Học phần:** INT1405 Hệ thống Phân tán. **Chương:** Lecture 02. **Sinh viên:** Trần Cao Nguyên, N23DCCN041, D23CQCN01-N. **Giảng viên:** Lê Hà Thanh.

## 1. Kiến trúc

```
client.py      tra tên, nhắn tin, nhớ địa chỉ, tự tra lại khi gửi hỏng
   |  stub.route(...), stub.get(...), stub.deliver(...)
rpc.py         INTERFACE -> client stub <== TCP ==> server stub
   |
node.py        định tuyến | giữ vòng | bảng tên -> địa chỉ | hộp thư
   |
ring.py        toán trên vòng 2^16 ID (không có mạng)
```

**Ba tầng tên**, đúng như slide: tên dễ đọc (`NodeC`) -> ID phẳng không đổi (hash của tên) -> địa chỉ có thể đổi (IP và cổng). DHT giữ ánh xạ từ tên sang địa chỉ.

## 2. RPC stub

`INTERFACE` đóng vai trò của file IDL. Client stub và server stub cùng đọc từ đó, nên hai bên luôn khớp tên hàm, số tham số và kiểu. Lời gọi được đóng gói thành khung tin gồm 4 byte độ dài theo thứ tự byte mạng và JSON UTF-8, không phụ thuộc kiến trúc máy. Server stub kiểm tra kiểu trước khi gọi hàm thật.

## 3. Tra cứu O(log N)

Node n giữ finger table: dòng i trỏ tới successor của n + 2^i. Muốn tìm key, node chuyển tiếp tới finger xa nhất còn đứng trước key. Mỗi chặng rút ngắn ít nhất một nửa quãng đường còn lại.

| | Lặp (iterative) | Đệ quy (recursive) |
|---|---|---|
| Ai hỏi tiếp | Client | Node đang giữ yêu cầu |
| Tải trên node | Thấp | Cao hơn, phải giữ kết nối chờ |
| Khi gặp node chết | Client quay lại xin đường khác | Node tự chọn đường khác |

Số chặng trung bình của 400 lượt tra, đo bằng chính hàm định tuyến của node thật:

| N | log₂ N | Finger table | Đi tuần tự |
|---|---|---|---|
| 8 | 3 | 1,68 | 3,5 |
| 128 | 7 | 3,41 | 62,9 |
| 2048 | 11 | 5,29 | 1037,8 |

Kết quả gần bằng một nửa log₂ N, phù hợp với phân tích của Chord.

## 4. Chịu lỗi và đổi địa chỉ

- **Tự sửa vòng.** Mỗi 0,3 s, node kiểm tra successor, nhận successor mới nếu có node chen vào giữa, và cập nhật finger table.
- **Successor list dài 3.** Hai node liền kề cùng chết thì vòng vẫn nối được.
- **Record có 2 bản sao thêm** ở các successor kế tiếp. Node giữ record chết thì node sau nó trở thành chủ mới và đã có sẵn dữ liệu.
- **Đăng ký định kỳ.** Node đăng ký lại địa chỉ khoảng 1,5 s một lần, nên record tự chuyển sang chủ mới. Node chết hẳn thì record hết hạn sau 30 s.
- **Phiên bản.** Record mang thời điểm khởi động của node. Địa chỉ mới luôn thắng địa chỉ cũ.
- **Client nhớ địa chỉ** để khỏi tra lại mỗi lần. Gửi hỏng thì bỏ địa chỉ đã nhớ và tra lại. Tin nhắn ghi rõ tên người nhận, nên nếu cổng cũ đã thuộc về node khác thì node đó từ chối.

## 5. Tóm tắt kiểm chứng

- Successor và finger table của cả 6 node khớp với kết quả tính trực tiếp từ danh sách ID.
- 200 lượt tra ngẫu nhiên (100 lặp, 100 đệ quy) đều ra đúng node chủ.
- NodeC chuyển từ cổng 5203 sang 5213: client đang nhớ địa chỉ cũ vẫn gửi được tin.
- Node giữ record crash: tra tên vẫn thành công, vòng trở lại đúng với 5 node.

## 6. Hạn chế

- Không xác thực: node lạ có thể đăng ký tên của người khác.
- Mạng bị chia cắt có thể tạo hai vòng riêng, và chúng không tự nhập lại.
- ID 16 bit đủ cho bài lab nhưng có thể trùng. Chord thật dùng 160 bit.
- Phiên bản dựa vào đồng hồ máy, đồng hồ lùi có thể làm địa chỉ mới bị coi là cũ.
